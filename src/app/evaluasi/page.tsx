import type { Metadata } from "next";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Evaluasi 10 Query, MAP & MRR | MediTemu",
  description:
    "Evaluasi VSM TF-IDF, BM25, dan Boolean Retrieval terhadap 10 kueri uji pada korpus 135 dokumen medis."
};

interface EvaluationRow {
  qid: string;
  query: string;
  intent: string;
  ground_truth_ids: string[];
  ground_truth_count: number;
  vsm_p5: number;
  vsm_p10: number;
  vsm_r10: number;
  vsm_f1_10: number;
  vsm_ap: number;
  vsm_rr: number;
  bm25_p5: number;
  bm25_p10: number;
  bm25_r10: number;
  bm25_f1_10: number;
  bm25_ap: number;
  bm25_rr: number;
  boolean_precision: number;
  boolean_recall: number;
  boolean_f1: number;
  boolean_match_count: number;
  boolean_relevant_count: number;
  relevant_found: string[];
  non_relevant_found: string[];
  top_retrieved: string[];
}

interface EvaluationData {
  total_documents: number;
  total_queries_tested: number;
  query_results: EvaluationRow[];
  mean_precision_at_5: number;
  mean_precision_at_10: number;
  mean_recall_at_10: number;
  mean_f1_at_10: number;
  mean_average_precision_MAP: number;
  mean_reciprocal_rank_MRR: number;
  bm25_mean_precision_at_5: number;
  bm25_mean_precision_at_10: number;
  bm25_mean_recall_at_10: number;
  bm25_mean_f1_at_10: number;
  bm25_mean_average_precision_MAP: number;
  bm25_mean_reciprocal_rank_MRR: number;
  boolean_mean_precision_set: number;
  boolean_mean_recall_set: number;
  boolean_mean_f1_set: number;
  evaluation_note: string;
}

const cardClass =
  "mb-5 rounded-[18px] border border-border bg-surface p-5 shadow-[var(--shadow-soft-sm)]";
const kpiCardClass =
  "rounded-xl border border-border bg-surface p-4 shadow-[var(--shadow-soft-sm)]";

function MetricCard({ label, value }: { label: string; value: string }) {
  return (
    <div className={kpiCardClass}>
      <div className="mb-1.5 text-[13px] font-semibold text-muted-foreground">{label}</div>
      <div className="font-heading text-[26px] font-bold text-primary">{value}</div>
    </div>
  );
}

export default async function EvaluasiPage() {
  const apiBase = process.env.PYTHON_API_URL ?? "http://127.0.0.1:8000";
  let evalData: EvaluationData | null = null;
  let errorMessage: string | null = null;

  try {
    const response = await fetch(`${apiBase}/api/evaluate`, { cache: "no-store" });
    if (!response.ok) {
      throw new Error(`Python API mengembalikan HTTP ${response.status}.`);
    }
    evalData = (await response.json()) as EvaluationData;
  } catch (error) {
    errorMessage = error instanceof Error ? error.message : "Tidak dapat mengambil data evaluasi.";
  }

  if (!evalData) {
    return (
      <section className={cardClass}>
        <h1 className="m-0 mb-2 font-heading text-[22px] font-bold text-ink-strong">
          Evaluasi Information Retrieval MediTemu
        </h1>
        <p className="m-0 text-sm leading-relaxed text-warning-ink" role="alert">
          Data evaluasi Python belum tersedia. Pastikan backend dijalankan dengan perintah
          <code className="mx-1 rounded bg-surface-subtle px-1.5 py-0.5">python src/lib/meditemu_ir.py --serve</code>
          dan dapat diakses melalui {apiBase}. Detail: {errorMessage}
        </p>
      </section>
    );
  }

  const chartMax = 0.5;
  const chartHeight = 140;

  return (
    <div>
      <section className={cardClass}>
        <h1 className="m-0 mb-1.5 font-heading text-[22px] font-bold text-ink-strong">
          Evaluasi Kualitas Information Retrieval (10 Query Uji)
        </h1>
        <p className="m-0 text-[14.5px] text-muted-foreground">
          Hasil dihitung oleh <strong>Python IR Engine</strong> terhadap {evalData.total_documents} dokumen.
          VSM dan BM25 dievaluasi sebagai model berperingkat, sedangkan Boolean dievaluasi sebagai himpunan dokumen.
        </p>
      </section>

      <section className={cardClass}>
        <h2 className="m-0 mb-2 font-heading text-[17px] font-bold text-ink-strong">
          Kriteria Penilaian Relevansi (Relevance Judgment)
        </h2>
        <p className="m-0 text-sm leading-relaxed text-foreground">
          Setiap kueri memiliki daftar <em>ground truth</em> berupa ID dokumen yang dinilai relevan.
          Dokumen dianggap relevan apabila sesuai dengan maksud kueri dan memiliki irisan gejala yang
          mendukung skenario pengujian. Penilaian ini merupakan relevansi informasi untuk tugas IR,
          bukan diagnosis medis. Daftar relevansi yang terbatas dapat memengaruhi nilai Recall, AP, dan MRR.
        </p>
      </section>

      <section className="mb-5 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3" aria-label="Metrik VSM">
        <MetricCard label="VSM Mean Precision@5" value={evalData.mean_precision_at_5.toFixed(3)} />
        <MetricCard label="VSM Mean Precision@10" value={evalData.mean_precision_at_10.toFixed(3)} />
        <MetricCard label="VSM Mean Recall@10" value={evalData.mean_recall_at_10.toFixed(3)} />
        <MetricCard label="VSM Mean F1@10" value={evalData.mean_f1_at_10.toFixed(3)} />
        <MetricCard label="VSM MAP@10" value={evalData.mean_average_precision_MAP.toFixed(3)} />
        <MetricCard label="VSM MRR@10" value={evalData.mean_reciprocal_rank_MRR.toFixed(3)} />
      </section>

      <section className={cardClass}>
        <h2 className="m-0 mb-3 font-heading text-lg font-bold text-ink-strong">
          Perbandingan VSM TF-IDF dan BM25
        </h2>
        <div className="mb-5 overflow-x-auto rounded-xl border border-border bg-surface p-4">
          <svg viewBox="0 0 700 240" width="100%" className="max-h-[260px] min-w-[540px]" role="img" aria-label="Grafik Precision at 10 VSM dan BM25">
            <rect x="45" y="10" width="14" height="14" fill="var(--color-secondary)" rx="2" />
            <text x="65" y="21" fontSize="12" fontWeight="600" fill="var(--color-ink-strong)">VSM TF-IDF</text>
            <rect x="180" y="10" width="14" height="14" fill="var(--color-chart-slate)" rx="2" />
            <text x="200" y="21" fontSize="12" fontWeight="600" fill="var(--color-ink-strong)">BM25</text>
            <line x1="45" y1="50" x2="680" y2="50" stroke="var(--color-chart-grid)" strokeDasharray="4" />
            <text x="8" y="54" fontSize="11" fill="var(--color-muted-foreground)">0.50</text>
            <line x1="45" y1="120" x2="680" y2="120" stroke="var(--color-chart-grid)" strokeDasharray="4" />
            <text x="8" y="124" fontSize="11" fill="var(--color-muted-foreground)">0.25</text>
            <line x1="45" y1="190" x2="680" y2="190" stroke="var(--color-chart-axis)" />
            <text x="8" y="194" fontSize="11" fill="var(--color-muted-foreground)">0.00</text>
            {evalData.query_results.map((row, index) => {
              const x = 58 + index * 62;
              const vsmHeight = Math.min(chartHeight, (row.vsm_p10 / chartMax) * chartHeight);
              const bm25Height = Math.min(chartHeight, (row.bm25_p10 / chartMax) * chartHeight);
              return (
                <g key={row.qid}>
                  <rect x={x} y={190 - vsmHeight} width="22" height={vsmHeight} fill="var(--color-secondary)" rx="3" />
                  <rect x={x + 24} y={190 - bm25Height} width="22" height={bm25Height} fill="var(--color-chart-slate)" rx="3" />
                  <text x={x + 23} y="212" fontSize="11.5" fontWeight="700" textAnchor="middle" fill="var(--color-ink-strong)">{row.qid}</text>
                </g>
              );
            })}
          </svg>
        </div>

        <div className="mb-5 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <MetricCard label="BM25 Mean Precision@10" value={evalData.bm25_mean_precision_at_10.toFixed(3)} />
          <MetricCard label="BM25 MAP@10" value={evalData.bm25_mean_average_precision_MAP.toFixed(3)} />
          <MetricCard label="BM25 MRR@10" value={evalData.bm25_mean_reciprocal_rank_MRR.toFixed(3)} />
        </div>

        <h3 className="m-0 mb-3 font-heading text-base font-bold text-ink-strong">
          Rincian Hasil Pengujian dan Ground Truth
        </h3>
        <div className="table-scroll mb-[18px]">
          <table className="data-table">
            <thead>
              <tr>
                <th>ID</th><th>Query</th><th>Ground Truth</th>
                <th>VSM P@5</th><th>VSM P@10</th><th>VSM R@10</th>
                <th>VSM AP@10 / MRR</th><th>BM25 P@10</th><th>BM25 AP@10 / MRR</th>
                <th>Boolean P/R (set)</th>
              </tr>
            </thead>
            <tbody>
              {evalData.query_results.map((row) => (
                <tr key={row.qid}>
                  <td><strong>{row.qid}</strong></td>
                  <td>{row.query}</td>
                  <td><code className="mono-code">{row.ground_truth_ids.join(", ")}</code></td>
                  <td>{row.vsm_p5.toFixed(2)}</td>
                  <td><strong>{row.vsm_p10.toFixed(2)}</strong></td>
                  <td>{row.vsm_r10.toFixed(2)}</td>
                  <td>{row.vsm_ap.toFixed(2)} / {row.vsm_rr.toFixed(2)}</td>
                  <td>{row.bm25_p10.toFixed(2)}</td>
                  <td>{row.bm25_ap.toFixed(2)} / {row.bm25_rr.toFixed(2)}</td>
                  <td>{row.boolean_precision.toFixed(2)} / {row.boolean_recall.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="rounded-xl border border-border-brand bg-primary-soft px-5 py-4 text-sm leading-relaxed text-foreground">
          <strong>Interpretasi dan batasan:</strong>
          <ul className="mt-2 mb-0 list-disc pl-5">
            <li>
              Precision@k, Recall@10, AP@10, dan MRR digunakan untuk membandingkan model yang menghasilkan peringkat,
              yaitu VSM dan BM25. Skor BM25 bukan cosine similarity sehingga skalanya tidak dapat dibandingkan langsung dengan skor VSM.
            </li>
            <li>
              Boolean Retrieval tidak memiliki ranking. Karena itu, metrik Boolean yang ditampilkan adalah precision dan recall
              terhadap seluruh himpunan hasil OR, bukan Precision@10. Urutan doc_id hanya untuk tampilan.
            </li>
            <li>
              Hasil Boolean OR dapat memiliki recall tinggi tetapi precision rendah karena satu dokumen cukup cocok pada salah satu istilah.
              Operator AND dan NOT dapat digunakan saat pengguna membutuhkan batasan himpunan yang lebih spesifik.
            </li>
            <li>
              Relevance judgment saat ini menggunakan sejumlah dokumen relevan yang ditetapkan untuk setiap kueri. Nilai Recall dan MAP
              dapat berubah apabila penilaian relevansi diperluas atau ditinjau ulang oleh penilai independen.
            </li>
          </ul>
          <p className="mt-3 mb-0">{evalData.evaluation_note}</p>
        </div>
      </section>
    </div>
  );
}
