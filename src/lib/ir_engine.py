from __future__ import annotations

import json
import math
from html import unescape
from html.parser import HTMLParser
from collections import Counter
from pathlib import Path
from typing import Any

from ir_types import (
    BooleanSearchResponse,
    EvalQueryResult,
    ManualCalculationBreakdown,
    ManualTermDetail,
    MedicalDocument,
    SearchResult,
    SystemEvaluationSummary,
)
from preprocessing import preprocess_english_text, preprocess_query_bilingual, preprocess_text



class _HTMLTextExtractor(HTMLParser):
    """Mengubah fragmen HTML MedlinePlus menjadi teks biasa untuk indexing."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def get_text(self) -> str:
        return " ".join(" ".join(self.parts).split())


def strip_html_to_text(value: str) -> str:
    parser = _HTMLTextExtractor()
    parser.feed(unescape(value or ""))
    parser.close()
    return parser.get_text()


RED_FLAG_TERMS: tuple[str, ...] = (
    "nyeri dada", "sesak berat", "sulit bernapas", "tidak sadar", "hilang kesadaran",
    "pingsan", "muntah darah", "stroke", "lumpuh separuh", "kejang", "bibir biru",
    "keracunan", "meningitis", "kaku kuduk", "koma",
)

EVALUATION_QUERIES: tuple[tuple[str, str, list[str], str], ...] = (
    ("Q01", "demam tinggi sakit kepala bintik merah", ["MED-001", "MED-004", "MED-007"], "Penyakit tropis dengan ruam dan demam tinggi"),
    ("Q02", "batuk kering sesak napas demam hilang penciuman", ["MED-006", "MED-018", "MED-016"], "Infeksi pernapasan akut dengan anosmia"),
    ("Q03", "nyeri dada sebelah kiri sesak napas keringat dingin", ["MED-026", "MED-027", "MED-028"], "Sindrom koroner akut / kegawatdaruratan jantung"),
    ("Q04", "sakit perut kanan bawah mual muntah demam", ["MED-038", "MED-039"], "Kegawatdaruratan perut kuadran kanan bawah"),
    ("Q05", "sering haus sering kencing berat badan turun", ["MED-081", "MED-082"], "Trias gejala klasik hiperglikemia diabetes"),
    ("Q06", "gatal bentol kemerahan setelah makan makanan laut", ["MED-071", "MED-072", "MED-078"], "Reaksi alergi makanan akut kulit dan sistemik"),
    ("Q07", "nyeri sendi bengkak kemerahan jempol kaki", ["MED-061", "MED-062"], "Radang sendi monoartikular akut podagra"),
    ("Q08", "mata kuning kulit kuning perut buncit lemas", ["MED-042", "MED-043", "MED-044"], "Disfungsi hepar / penyakit kuning dan asites"),
    ("Q09", "pusing berputar sensasi melayang mual muntah", ["MED-051", "MED-052"], "Gangguan sistem vestibular keseimbangan"),
    ("Q10", "batuk dahak lama keringat malam berat turun", ["MED-016", "MED-018", "MED-020"], "Penyakit paru kronis curiga tuberkulosis"),
)


class MedicalIREngine:
    """Mesin IR berbasis indeks inverted, VSM TF-IDF, Boolean, dan BM25."""

    def __init__(self, dataset_path: Path | None = None) -> None:
        if dataset_path is None:
            dataset_path = Path(__file__).resolve().parent.parent / "data" / "medical_dataset.json"
        self.documents: list[MedicalDocument] = json.loads(dataset_path.read_text(encoding="utf-8"))
        if not self.documents:
            raise ValueError("Dataset medis kosong.")

        self.N = len(self.documents)
        self.k1 = 1.5
        self.b = 0.75
        self.doc_map: dict[str, MedicalDocument] = {}
        self.inverted_index: dict[str, set[str]] = {}
        self.english_vocabulary: set[str] = set()
        self.doc_tokens: dict[str, list[str]] = {}
        self.doc_tf: dict[str, dict[str, int]] = {}
        self.doc_len: dict[str, int] = {}
        self.df: dict[str, int] = {}
        self.idf: dict[str, float] = {}
        self.bm25_idf: dict[str, float] = {}
        self.doc_vectors: dict[str, dict[str, float]] = {}
        self.doc_norms: dict[str, float] = {}

        total_token_length = 0
        for document in self.documents:
            doc_id = document["doc_id"]
            if doc_id in self.doc_map:
                raise ValueError(f"doc_id duplikat ditemukan: {doc_id}")
            self.doc_map[doc_id] = document

            # Kanal Bahasa Indonesia: metadata dan ringkasan kurasi yang dibuat
            # terpisah oleh tim proyek. Nama penyakit dan gejala diberi boost 2x.
            indonesian_text = " ".join((
                document.get("disease_name", ""), document.get("disease_name", ""),
                document.get("symptoms", ""), document.get("symptoms", ""),
                document.get("category", ""), document.get("description", ""),
            ))
            indonesian_tokens = preprocess_text(indonesian_text)

            # Kanal Bahasa Inggris: judul, sinonim, MeSH, dan full summary asli
            # MedlinePlus. Tidak memakai stemmer Bahasa Indonesia.
            english_text = " ".join((
                document.get("source_title", ""),
                " ".join(document.get("source_also_called", []) or []),
                " ".join(document.get("source_mesh_terms", []) or []),
                document.get("source_meta_description", ""),
                document.get("source_full_summary_text", "") or strip_html_to_text(document.get("source_full_summary", "")),
            ))
            english_tokens = preprocess_english_text(english_text)
            self.english_vocabulary.update(english_tokens)
            tokens = indonesian_tokens + english_tokens
            self.doc_tokens[doc_id] = tokens
            self.doc_len[doc_id] = len(tokens)
            total_token_length += len(tokens)
            term_frequency = Counter(tokens)
            self.doc_tf[doc_id] = dict(term_frequency)

            for term in term_frequency:
                self.inverted_index.setdefault(term, set()).add(doc_id)
                self.df[term] = self.df.get(term, 0) + 1

        self.avg_doc_len = total_token_length / self.N if self.N else 0.0

        for term, document_frequency in self.df.items():
            # IDF untuk VSM: log10(N / df) + 1, selalu positif.
            self.idf[term] = math.log10(self.N / document_frequency) + 1.0
            # IDF BM25 Robertson-Sparck Jones dalam bentuk positif.
            self.bm25_idf[term] = math.log(
                1.0 + (self.N - document_frequency + 0.5) / (document_frequency + 0.5)
            )

        for doc_id, term_frequency in self.doc_tf.items():
            vector = {
                term: frequency * self.idf[term]
                for term, frequency in term_frequency.items()
            }
            self.doc_vectors[doc_id] = vector
            self.doc_norms[doc_id] = math.sqrt(sum(weight * weight for weight in vector.values()))

    def get_categories(self) -> list[str]:
        return sorted({document["category"] for document in self.documents})

    def _preprocess_query(self, query: str) -> list[str]:
        return preprocess_query_bilingual(query, self.english_vocabulary)

    @staticmethod
    def check_emergency_red_flags(query: str) -> bool:
        normalized = " ".join(preprocess_text(query))
        return any(term in normalized for term in RED_FLAG_TERMS)

    # ------------------------------------------------------------------
    # BOOLEAN RETRIEVAL: operator precedence NOT > AND > OR.
    # Adjacent terms diberi AND implisit, mis. "demam tinggi" = demam AND tinggi.
    # ------------------------------------------------------------------
    def parse_boolean_query_to_postfix(self, query: str) -> list[str]:
        raw_tokens = preprocess_text(query, preserve_boolean=True)
        if not raw_tokens:
            return []

        operators = {"AND", "OR", "NOT"}
        expanded: list[str] = []
        previous_kind: str | None = None

        for token in raw_tokens:
            upper = token.upper()
            if upper in operators:
                kind = "operator"
            elif token == "(":
                kind = "open"
            elif token == ")":
                kind = "close"
            else:
                kind = "operand"

            # Sisipkan AND di antara dua operand, operand dan kurung buka,
            # kurung tutup dan operand, atau operand dan unary NOT.
            if kind in ("operand", "open") and previous_kind in ("operand", "close"):
                expanded.append("AND")
            elif upper == "NOT" and previous_kind in ("operand", "close"):
                expanded.append("AND")

            expanded.append(upper if upper in operators else token)
            previous_kind = kind

        output: list[str] = []
        operator_stack: list[str] = []
        precedence = {"NOT": 3, "AND": 2, "OR": 1}
        expect_operand = True

        for token in expanded:
            upper = token.upper()
            if upper not in operators and token not in ("(", ")"):
                if not expect_operand:
                    raise ValueError(f"Operator hilang sebelum istilah '{token}'.")
                output.append(token)
                expect_operand = False
                continue

            if token == "(":
                if not expect_operand:
                    raise ValueError("Operator hilang sebelum tanda kurung buka.")
                operator_stack.append(token)
                expect_operand = True
                continue

            if token == ")":
                if expect_operand:
                    raise ValueError("Tanda kurung tutup tidak memiliki operand yang lengkap.")
                while operator_stack and operator_stack[-1] != "(":
                    output.append(operator_stack.pop())
                if not operator_stack:
                    raise ValueError("Tanda kurung tutup tidak memiliki pasangan.")
                operator_stack.pop()
                expect_operand = False
                continue

            if upper == "NOT":
                if not expect_operand:
                    raise ValueError("NOT hanya boleh muncul sebelum operand atau tanda kurung.")
                # NOT bersifat right-associative: NOT NOT A = A.
                operator_stack.append("NOT")
                continue

            if upper in ("AND", "OR"):
                if expect_operand:
                    raise ValueError(f"Operator {upper} membutuhkan operand di sebelah kiri.")
                while (
                    operator_stack
                    and operator_stack[-1] != "("
                    and precedence[operator_stack[-1]] >= precedence[upper]
                ):
                    output.append(operator_stack.pop())
                operator_stack.append(upper)
                expect_operand = True
                continue

        if expect_operand:
            raise ValueError("Kueri Boolean berakhir dengan operator atau operand yang belum lengkap.")

        while operator_stack:
            operator = operator_stack.pop()
            if operator == "(":
                raise ValueError("Tanda kurung buka belum ditutup.")
            output.append(operator)

        # Validasi aritas postfix untuk mencegah stack underflow saat evaluasi.
        depth = 0
        for token in output:
            if token == "NOT":
                if depth < 1:
                    raise ValueError("Operator NOT tidak memiliki operand.")
            elif token in ("AND", "OR"):
                if depth < 2:
                    raise ValueError(f"Operator {token} membutuhkan dua operand.")
                depth -= 1
            else:
                depth += 1
        if depth != 1:
            raise ValueError("Ekspresi Boolean tidak valid.")
        return output

    def search_boolean(
        self, query: str, category_filter: str | None = None
    ) -> BooleanSearchResponse:
        postfix = self.parse_boolean_query_to_postfix(query)
        if not postfix:
            return {
                "query": query,
                "postfix_expression": [],
                "matches": [],
                "count": 0,
                "limitation_note": "Kueri kosong atau semua token tereliminasi saat preprocessing.",
            }

        all_doc_ids = set(self.doc_map)
        stack: list[set[str]] = []
        for token in postfix:
            if token == "NOT":
                if not stack:
                    raise ValueError("Ekspresi Boolean tidak valid: operand NOT tidak ditemukan.")
                stack.append(all_doc_ids - stack.pop())
            elif token in ("AND", "OR"):
                if len(stack) < 2:
                    raise ValueError(f"Ekspresi Boolean tidak valid: operand {token} tidak lengkap.")
                right = stack.pop()
                left = stack.pop()
                stack.append(left & right if token == "AND" else left | right)
            else:
                stack.append(set(self.inverted_index.get(token, set())))

        if len(stack) != 1:
            raise ValueError("Ekspresi Boolean tidak menghasilkan satu himpunan dokumen.")

        result_ids = sorted(stack.pop())
        if category_filter and category_filter != "Semua Kategori":
            result_ids = [
                doc_id for doc_id in result_ids
                if self.doc_map[doc_id]["category"] == category_filter
            ]
        matches = [self.doc_map[doc_id] for doc_id in result_ids]
        return {
            "query": query,
            "postfix_expression": postfix,
            "matches": matches,
            "count": len(matches),
            "limitation_note": (
                "Boolean Retrieval menghasilkan himpunan dokumen tanpa skor peringkat. "
                "Urutan daftar berdasarkan doc_id hanya untuk tampilan, bukan urutan relevansi."
            ),
        }

    # ------------------------------------------------------------------
    # VECTOR SPACE MODEL (TF-IDF + COSINE SIMILARITY)
    # ------------------------------------------------------------------
    def search_vsm(
        self, query: str, top_k: int = 10, category_filter: str | None = None
    ) -> list[SearchResult]:
        query_tokens = self._preprocess_query(query)
        if not query_tokens:
            return []

        query_tf = Counter(query_tokens)
        query_vector = {
            term: frequency * self.idf.get(term, 0.0)
            for term, frequency in query_tf.items()
            if self.idf.get(term, 0.0) > 0
        }
        query_norm = math.sqrt(sum(weight * weight for weight in query_vector.values()))
        if query_norm == 0:
            return []

        scored: list[dict[str, Any]] = []
        for document in self.documents:
            if category_filter and category_filter != "Semua Kategori" and document["category"] != category_filter:
                continue
            doc_id = document["doc_id"]
            doc_vector = self.doc_vectors[doc_id]
            doc_norm = self.doc_norms[doc_id]
            if doc_norm == 0:
                continue

            overlap_terms = sorted(term for term in query_vector if term in doc_vector)
            dot_product = sum(query_vector[term] * doc_vector[term] for term in overlap_terms)
            if dot_product <= 0:
                continue

            raw_score = dot_product / (query_norm * doc_norm)
            scored.append({
                **document,
                "_raw_score": raw_score,
                "score": round(raw_score, 6),
                "score_percentage": round(raw_score * 100, 2),
                "overlap_terms": overlap_terms,
                "overlap_count": len(overlap_terms),
                "tie_breaker_used": False,
            })

        # PENTING: sorting menggunakan skor presisi penuh, bukan skor yang dibulatkan.
        scored.sort(key=lambda item: (
            -item["_raw_score"], -item["overlap_count"], item["doc_id"]
        ))
        for index in range(len(scored) - 1):
            if math.isclose(scored[index]["_raw_score"], scored[index + 1]["_raw_score"], rel_tol=1e-12, abs_tol=1e-15):
                scored[index]["tie_breaker_used"] = True
                scored[index + 1]["tie_breaker_used"] = True

        results: list[SearchResult] = []
        for rank, item in enumerate(scored[:max(1, min(int(top_k), 100))], start=1):
            clean_item = {key: value for key, value in item.items() if key != "_raw_score"}
            clean_item["rank"] = rank
            results.append(clean_item)  # type: ignore[arg-type]
        return results

    # ------------------------------------------------------------------
    # BM25: IDF BM25 terpisah dari IDF VSM.
    # ------------------------------------------------------------------
    def search_bm25(
        self, query: str, top_k: int = 10, category_filter: str | None = None
    ) -> list[SearchResult]:
        query_tokens = set(self._preprocess_query(query))
        if not query_tokens or self.avg_doc_len <= 0:
            return []

        scored: list[dict[str, Any]] = []
        for document in self.documents:
            if category_filter and category_filter != "Semua Kategori" and document["category"] != category_filter:
                continue
            doc_id = document["doc_id"]
            doc_length = self.doc_len[doc_id]
            term_frequency = self.doc_tf[doc_id]
            score = 0.0
            overlap_terms: list[str] = []

            for term in sorted(query_tokens):
                frequency = term_frequency.get(term, 0)
                if frequency <= 0:
                    continue
                idf_value = self.bm25_idf.get(term, 0.0)
                denominator = frequency + self.k1 * (
                    1.0 - self.b + self.b * (doc_length / self.avg_doc_len)
                )
                score += idf_value * (
                    frequency * (self.k1 + 1.0) / denominator
                )
                overlap_terms.append(term)

            if score > 0:
                # Skor BM25 bukan cosine similarity. Kolom percentage hanya indikator
                # visual monotonik, bukan probabilitas atau persentase relevansi.
                visual_score = (score / (score + 1.0)) * 100.0
                scored.append({
                    **document,
                    "_raw_score": score,
                    "score": round(score, 6),
                    "score_percentage": round(visual_score, 2),
                    "overlap_terms": overlap_terms,
                    "overlap_count": len(overlap_terms),
                    "tie_breaker_used": False,
                })

        scored.sort(key=lambda item: (
            -item["_raw_score"], -item["overlap_count"], item["doc_id"]
        ))
        for index in range(len(scored) - 1):
            if math.isclose(scored[index]["_raw_score"], scored[index + 1]["_raw_score"], rel_tol=1e-12, abs_tol=1e-15):
                scored[index]["tie_breaker_used"] = True
                scored[index + 1]["tie_breaker_used"] = True

        results: list[SearchResult] = []
        for rank, item in enumerate(scored[:max(1, min(int(top_k), 100))], start=1):
            clean_item = {key: value for key, value in item.items() if key != "_raw_score"}
            clean_item["rank"] = rank
            results.append(clean_item)  # type: ignore[arg-type]
        return results

    # ------------------------------------------------------------------
    # X-RAY VSM: rincian TF, DF, IDF, bobot, dot product dan cosine.
    # ------------------------------------------------------------------
    def get_manual_calculation_steps(
        self, query: str, doc_id: str
    ) -> ManualCalculationBreakdown | None:
        document = self.doc_map.get(doc_id)
        if document is None:
            return None

        query_tf = Counter(self._preprocess_query(query))
        document_tf = self.doc_tf[doc_id]
        terms_detail: list[ManualTermDetail] = []
        dot_product = 0.0
        query_sum_squared = 0.0

        for term in sorted(query_tf):
            tf_query = query_tf[term]
            tf_document = document_tf.get(term, 0)
            df_value = self.df.get(term, 0)
            idf_value = self.idf.get(term, 0.0)
            query_weight = tf_query * idf_value
            document_weight = tf_document * idf_value
            product = query_weight * document_weight
            dot_product += product
            query_sum_squared += query_weight * query_weight
            terms_detail.append({
                "term": term,
                "tf_query": tf_query,
                "tf_doc": tf_document,
                "df": df_value,
                "idf": round(idf_value, 6),
                "w_query": round(query_weight, 6),
                "w_doc": round(document_weight, 6),
                "product_wq_wd": round(product, 6),
            })

        query_norm = math.sqrt(query_sum_squared)
        document_norm = self.doc_norms[doc_id]
        denominator = query_norm * document_norm
        cosine = dot_product / denominator if denominator > 0 else 0.0

        return {
            "query_original": query,
            "query_preprocessed": list(query_tf.elements()),
            "doc_id": doc_id,
            "disease_name": document["disease_name"],
            "total_documents_N": self.N,
            "terms_detail": terms_detail,
            "dot_product_sum": round(dot_product, 6),
            "query_norm": round(query_norm, 6),
            "doc_norm": round(document_norm, 6),
            "denominator": round(denominator, 6),
            "final_cosine_similarity": round(cosine, 6),
            "final_percentage": round(cosine * 100, 2),
        }

    @staticmethod
    def _rank_metrics(results: list[SearchResult], relevant_ids: set[str]) -> dict[str, float]:
        ids = [item["doc_id"] for item in results]
        hits5 = sum(1 for doc_id in ids[:5] if doc_id in relevant_ids)
        hits10 = sum(1 for doc_id in ids[:10] if doc_id in relevant_ids)
        precision5 = hits5 / 5.0
        precision10 = hits10 / 10.0
        recall10 = hits10 / len(relevant_ids) if relevant_ids else 0.0
        f1_10 = (
            2 * precision10 * recall10 / (precision10 + recall10)
            if precision10 + recall10 > 0 else 0.0
        )

        precision_sum = 0.0
        relevant_seen = 0
        reciprocal_rank = 0.0
        for rank, doc_id in enumerate(ids[:10], start=1):
            if doc_id in relevant_ids:
                relevant_seen += 1
                precision_sum += relevant_seen / rank
                if reciprocal_rank == 0.0:
                    reciprocal_rank = 1.0 / rank
        # AP@10: jumlah precision pada posisi relevan dibagi jumlah qrels.
        average_precision = precision_sum / len(relevant_ids) if relevant_ids else 0.0
        return {
            "p5": precision5,
            "p10": precision10,
            "r10": recall10,
            "f1_10": f1_10,
            "ap": average_precision,
            "rr": reciprocal_rank,
        }

    def run_system_evaluation(self) -> SystemEvaluationSummary:
        query_results: list[EvalQueryResult] = []
        metric_sums: dict[str, float] = {
            "vsm_p5": 0.0, "vsm_p10": 0.0, "vsm_r10": 0.0, "vsm_f1_10": 0.0,
            "vsm_ap": 0.0, "vsm_rr": 0.0,
            "bm25_p5": 0.0, "bm25_p10": 0.0, "bm25_r10": 0.0, "bm25_f1_10": 0.0,
            "bm25_ap": 0.0, "bm25_rr": 0.0,
            "boolean_precision": 0.0, "boolean_recall": 0.0, "boolean_f1": 0.0,
        }

        for qid, query, ground_truth_list, intent in EVALUATION_QUERIES:
            relevant_ids = set(ground_truth_list)
            vsm_results = self.search_vsm(query, top_k=10)
            bm25_results = self.search_bm25(query, top_k=10)
            vsm_metrics = self._rank_metrics(vsm_results, relevant_ids)
            bm25_metrics = self._rank_metrics(bm25_results, relevant_ids)

            # Boolean OR dievaluasi sebagai retrieval set, bukan ranking.
            boolean_terms = list(dict.fromkeys(self._preprocess_query(query)))
            boolean_result = self.search_boolean(" OR ".join(boolean_terms)) if boolean_terms else {
                "matches": [], "count": 0, "postfix_expression": [],
                "query": query, "limitation_note": "Tidak ada token Boolean.",
            }
            boolean_ids = {document["doc_id"] for document in boolean_result["matches"]}
            boolean_relevant = len(boolean_ids & relevant_ids)
            boolean_precision = boolean_relevant / len(boolean_ids) if boolean_ids else 0.0
            boolean_recall = boolean_relevant / len(relevant_ids) if relevant_ids else 0.0
            boolean_f1 = (
                2 * boolean_precision * boolean_recall / (boolean_precision + boolean_recall)
                if boolean_precision + boolean_recall > 0 else 0.0
            )

            current = {
                **{f"vsm_{key}": value for key, value in vsm_metrics.items()},
                **{f"bm25_{key}": value for key, value in bm25_metrics.items()},
                "boolean_precision": boolean_precision,
                "boolean_recall": boolean_recall,
                "boolean_f1": boolean_f1,
            }
            for key, value in current.items():
                metric_sums[key] += value

            relevant_found = [
                f"#{item['rank']} {item['doc_id']} ({item['disease_name']})"
                for item in vsm_results if item["doc_id"] in relevant_ids
            ]
            non_relevant_found = [
                f"#{item['rank']} {item['doc_id']} ({item['disease_name']})"
                for item in vsm_results[:5] if item["doc_id"] not in relevant_ids
            ]

            query_results.append({
                "qid": qid,
                "query": query,
                "intent": intent,
                "ground_truth_ids": ground_truth_list,
                "ground_truth_count": len(relevant_ids),
                "vsm_p5": round(vsm_metrics["p5"], 4),
                "vsm_p10": round(vsm_metrics["p10"], 4),
                "vsm_r10": round(vsm_metrics["r10"], 4),
                "vsm_f1_10": round(vsm_metrics["f1_10"], 4),
                "vsm_ap": round(vsm_metrics["ap"], 4),
                "vsm_rr": round(vsm_metrics["rr"], 4),
                "bm25_p5": round(bm25_metrics["p5"], 4),
                "bm25_p10": round(bm25_metrics["p10"], 4),
                "bm25_r10": round(bm25_metrics["r10"], 4),
                "bm25_f1_10": round(bm25_metrics["f1_10"], 4),
                "bm25_ap": round(bm25_metrics["ap"], 4),
                "bm25_rr": round(bm25_metrics["rr"], 4),
                "boolean_precision": round(boolean_precision, 4),
                "boolean_recall": round(boolean_recall, 4),
                "boolean_f1": round(boolean_f1, 4),
                "boolean_match_count": boolean_result["count"],
                "boolean_relevant_count": boolean_relevant,
                "relevant_found": relevant_found,
                "non_relevant_found": non_relevant_found,
                "top_retrieved": [
                    f"{item['doc_id']} ({item['disease_name']})" for item in vsm_results[:3]
                ],
            })

        count = len(EVALUATION_QUERIES)
        means = {key: value / count for key, value in metric_sums.items()}
        return {
            "total_documents": self.N,
            "query_results": query_results,
            "mean_precision_at_5": round(means["vsm_p5"], 4),
            "mean_precision_at_10": round(means["vsm_p10"], 4),
            "mean_recall_at_10": round(means["vsm_r10"], 4),
            "mean_f1_at_10": round(means["vsm_f1_10"], 4),
            "mean_average_precision_MAP": round(means["vsm_ap"], 4),
            "mean_reciprocal_rank_MRR": round(means["vsm_rr"], 4),
            "bm25_mean_precision_at_5": round(means["bm25_p5"], 4),
            "bm25_mean_precision_at_10": round(means["bm25_p10"], 4),
            "bm25_mean_recall_at_10": round(means["bm25_r10"], 4),
            "bm25_mean_f1_at_10": round(means["bm25_f1_10"], 4),
            "bm25_mean_average_precision_MAP": round(means["bm25_ap"], 4),
            "bm25_mean_reciprocal_rank_MRR": round(means["bm25_rr"], 4),
            "boolean_mean_precision_set": round(means["boolean_precision"], 4),
            "boolean_mean_recall_set": round(means["boolean_recall"], 4),
            "boolean_mean_f1_set": round(means["boolean_f1"], 4),
            "total_queries_tested": count,
            "evaluation_note": (
                "Precision@k, Recall@10, AP@10, dan MRR dihitung untuk model berperingkat "
                "(VSM/BM25). Boolean dinilai sebagai himpunan tanpa ranking menggunakan "
                "precision/recall set terhadap seluruh hasil OR. Qrels adalah penilaian "
                "terbatas, sehingga metrik dipengaruhi kelengkapan dokumen relevan yang dinilai."
            ),
        }


_engine_instance: MedicalIREngine | None = None


def get_medical_ir_engine() -> MedicalIREngine:
    global _engine_instance
    if _engine_instance is None:
        _engine_instance = MedicalIREngine()
    return _engine_instance
