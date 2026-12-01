from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
LIB_PATH = PROJECT_ROOT / "src" / "lib"
sys.path.insert(0, str(LIB_PATH))

from ir_engine import MedicalIREngine  # noqa: E402
from preprocessing import preprocess_english_text, preprocess_query_bilingual, preprocess_text  # noqa: E402


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"[PASS] {message}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Verifikasi korpus dan mesin IR MediTemu")
    parser.add_argument("--dataset", type=Path, default=PROJECT_ROOT / "src" / "data" / "medical_dataset.json")
    parser.add_argument("--manifest", type=Path, help="Lokasi corpus_manifest.json; default di folder dataset.")
    parser.add_argument("--allow-seed", action="store_true", help="Izinkan seed tanpa full summary (hanya untuk tes kode, bukan verifikasi final UAS).")
    args = parser.parse_args()

    documents = json.loads(args.dataset.read_text(encoding="utf-8"))
    engine = MedicalIREngine(args.dataset)

    check(engine.N >= 100, f"Jumlah dokumen minimal 100 (aktual: {engine.N})")
    check(len({item["doc_id"] for item in documents}) == len(documents), "Semua doc_id unik")
    check(len({item.get("source_url") for item in documents}) == len(documents), "Semua URL sumber unik")
    full_summary_count = sum(bool(item.get("source_full_summary", "").strip()) for item in documents)
    if args.allow_seed:
        check(full_summary_count <= engine.N, f"Dataset memuat {full_summary_count}/{engine.N} full summary (mode seed diperbolehkan)")
    else:
        check(full_summary_count == engine.N, f"Full summary sumber asli tersedia untuk seluruh dokumen ({full_summary_count}/{engine.N})")
        check(
            len({item.get("medlineplus_topic_id") for item in documents}) == len(documents)
            and all(item.get("medlineplus_topic_id") for item in documents),
            "Semua ID topik MedlinePlus tersedia dan unik",
        )
        check(
            all(item.get("source_language") == "English" for item in documents),
            "Semua full summary berasal dari topik MedlinePlus berbahasa Inggris",
        )
        xml_hashes = {item.get("source_xml_sha256") for item in documents}
        check(len(xml_hashes) == 1 and bool(next(iter(xml_hashes))), "Semua dokumen mencatat checksum XML yang sama")
        check(all(item.get("source_xml_file") and item.get("source_snapshot") for item in documents), "Nama file XML dan snapshot tersedia pada seluruh dokumen")
        manifest_path = args.manifest or (args.dataset.parent / "corpus_manifest.json")
        check(manifest_path.exists(), f"Manifest provenance tersedia ({manifest_path.name})")
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            check(manifest.get("document_count") == engine.N, "Jumlah dokumen pada manifest sesuai dataset")
            check(manifest.get("full_summaries_present") == full_summary_count, "Jumlah full summary pada manifest sesuai dataset")
    check("tinggi" in preprocess_text("demam tinggi"), "Stemmer tidak merusak kata 'tinggi'")
    check("tidak" in preprocess_text("tidak demam"), "Negasi 'tidak' dipertahankan")
    check("bukan" in preprocess_text("bukan demam"), "Negasi 'bukan' dipertahankan")
    check("asthma" in preprocess_english_text("Asthma is a chronic condition"), "Tokenisasi istilah sumber Bahasa Inggris aktif")
    check("breathing" in preprocess_query_bilingual("difficulty breathing"), "Query Bahasa Inggris diproses tanpa stemmer Indonesia")

    bool_double_not = engine.search_boolean("NOT NOT demam")
    bool_demam = engine.search_boolean("demam")
    ids_double_not = {doc["doc_id"] for doc in bool_double_not["matches"]}
    ids_demam = {doc["doc_id"] for doc in bool_demam["matches"]}
    check(ids_double_not == ids_demam, "NOT NOT A setara dengan A")

    nested = engine.search_boolean("demam AND (batuk OR pilek)")
    check(nested["count"] > 0, "Parser Boolean mendukung tanda kurung dan precedence")

    invalid_queries = ["demam AND", "demam OR OR batuk", "(demam OR batuk", "demam )"]
    for query in invalid_queries:
        try:
            engine.search_boolean(query)
        except ValueError:
            print(f"[PASS] Ekspresi Boolean tidak valid ditolak: {query}")
        else:
            raise AssertionError(f"Ekspresi Boolean seharusnya ditolak: {query}")

    vsm = engine.search_vsm("batuk dahak lama keringat malam berat turun", top_k=10)
    bm25 = engine.search_bm25("batuk dahak lama keringat malam berat turun", top_k=10)
    check(bool(vsm), "VSM menghasilkan hasil untuk query uji")
    check(bool(bm25), "BM25 menghasilkan hasil untuk query uji")
    if full_summary_count:
        english_results = engine.search_vsm("asthma", top_k=10)
        check(bool(english_results), "Pencarian dari judul/full summary Bahasa Inggris menghasilkan hasil")
        # Pastikan term dari badan full summary masuk ke vocabulary, bukan hanya judul.
        summary_only_term_found = any(
            term in engine.df
            for doc in documents
            for term in preprocess_english_text(doc.get("source_full_summary_text", ""))
            if term not in preprocess_english_text(doc.get("source_title", ""))
        )
        check(summary_only_term_found, "Term dari isi full summary (di luar judul) ikut masuk indeks")
    check(all(item["rank"] == index for index, item in enumerate(vsm, start=1)), "Peringkat VSM berurutan")
    check(all(item["rank"] == index for index, item in enumerate(bm25, start=1)), "Peringkat BM25 berurutan")

    manual = engine.get_manual_calculation_steps("batuk dahak lama keringat malam berat turun", "MED-016")
    check(manual is not None, "Perhitungan manual X-Ray menemukan dokumen MED-016")
    assert manual is not None
    check(0 <= manual["final_cosine_similarity"] <= 1, "Cosine similarity berada pada rentang 0 sampai 1")

    evaluation = engine.run_system_evaluation()
    check(evaluation["total_queries_tested"] >= 10, "Evaluasi menjalankan minimal 10 query")
    check(len(evaluation["query_results"]) == evaluation["total_queries_tested"], "Detail evaluasi tersedia untuk setiap query")
    for key in (
        "mean_precision_at_5", "mean_precision_at_10", "mean_recall_at_10",
        "mean_average_precision_MAP", "mean_reciprocal_rank_MRR",
        "bm25_mean_precision_at_10", "bm25_mean_average_precision_MAP",
        "boolean_mean_precision_set", "boolean_mean_recall_set",
    ):
        check(0 <= float(evaluation[key]) <= 1, f"Metrik {key} berada pada rentang 0 sampai 1")

    print("\nSemua pemeriksaan inti selesai.")
    print(f"Korpus: {engine.N} dokumen | Term unik: {len(engine.df)}")
    print(
        "VSM MAP@10={:.4f} | MRR={:.4f} | BM25 MAP@10={:.4f} | BM25 MRR={:.4f}".format(
            evaluation["mean_average_precision_MAP"],
            evaluation["mean_reciprocal_rank_MRR"],
            evaluation["bm25_mean_average_precision_MAP"],
            evaluation["bm25_mean_reciprocal_rank_MRR"],
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
