from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from ir_engine import MedicalIREngine, get_medical_ir_engine
from preprocessing import inspect_preprocessing_steps, preprocess_text


class MediTemuHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def run_http_server(
    engine: MedicalIREngine,
    host: str = "127.0.0.1",
    port: int = 8000,
) -> None:
    class MediTemuHandler(BaseHTTPRequestHandler):
        def _send_json(self, status: int, payload: Any) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self) -> None:
            self._send_json(200, {"ok": True})

        def do_GET(self) -> None:
            try:
                parsed = urlparse(self.path)
                params = parse_qs(parsed.query, keep_blank_values=True)

                if parsed.path in ("/health", "/api/health"):
                    self._send_json(200, {
                        "status": "ok",
                        "engine": "python",
                        "documents": engine.N,
                        "documents_with_full_source_summary": sum(
                            bool(document.get("source_full_summary", "").strip())
                            for document in engine.documents
                        ),
                        "unique_terms": len(engine.df),
                    })
                    return

                if parsed.path == "/api/search":
                    query = params.get("q", [""])[0].strip()
                    method = params.get("method", ["vsm"])[0].lower()
                    if method not in ("vsm", "boolean", "bm25"):
                        self._send_json(400, {"error": "Metode harus vsm, boolean, atau bm25."})
                        return

                    try:
                        top_k = int(params.get("topk", ["10"])[0] or "10")
                    except ValueError:
                        self._send_json(400, {"error": "Parameter topk harus berupa bilangan bulat."})
                        return
                    top_k = max(1, min(top_k, 100))
                    category = params.get("category", ["Semua Kategori"])[0]
                    doc_id = params.get("doc_id", [""])[0]

                    if not query:
                        self._send_json(200, {
                            "engine": "python", "method": method,
                            "results": [], "boolean": None, "xray": None, "xray_top3": [],
                        })
                        return

                    if method == "boolean":
                        boolean_result = engine.search_boolean(query, category)
                        self._send_json(200, {
                            "engine": "python", "method": "boolean",
                            "boolean": boolean_result, "results": [],
                        })
                        return

                    results = (
                        engine.search_bm25(query, top_k, category)
                        if method == "bm25"
                        else engine.search_vsm(query, top_k, category)
                    )
                    target_doc_id = doc_id or (results[0]["doc_id"] if results else "")
                    xray = (
                        engine.get_manual_calculation_steps(query, target_doc_id)
                        if target_doc_id else None
                    )
                    top3_ids = [item["doc_id"] for item in engine.search_vsm(query, 3, category)]
                    xray_top3 = [
                        engine.get_manual_calculation_steps(query, item_id)
                        for item_id in top3_ids
                    ]
                    self._send_json(200, {
                        "engine": "python", "method": method,
                        "results": results, "xray": xray,
                        "xray_top3": [item for item in xray_top3 if item is not None],
                    })
                    return

                if parsed.path == "/api/manual":
                    query = params.get("q", [""])[0]
                    doc_id = params.get("doc_id", ["MED-001"])[0]
                    breakdown = engine.get_manual_calculation_steps(query, doc_id)
                    if breakdown is None:
                        self._send_json(404, {"error": f"Dokumen tidak ditemukan: {doc_id}"})
                    else:
                        self._send_json(200, breakdown)
                    return

                if parsed.path == "/api/preprocess":
                    source_text = params.get("text", [""])[0]
                    self._send_json(200, inspect_preprocessing_steps(source_text))
                    return

                if parsed.path == "/api/evaluate":
                    self._send_json(200, engine.run_system_evaluation())
                    return

                self._send_json(404, {"error": "Endpoint tidak ditemukan."})

            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
            except Exception as exc:  # server tetap hidup dan mengembalikan JSON
                self._send_json(500, {"error": f"Kesalahan internal backend: {exc}"})

        def log_message(self, format: str, *args: Any) -> None:
            # Logging ringkas; hilangkan log request default agar terminal lebih bersih.
            return

    server = MediTemuHTTPServer((host, port), MediTemuHandler)
    print(f"MediTemu Python IR Backend aktif: http://{host}:{port}")
    print(f"Korpus: {engine.N} dokumen | {len(engine.df)} term unik")
    print("Tekan Ctrl+C untuk menghentikan backend.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBackend MediTemu dihentikan.")
    finally:
        server.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(description="MediTemu Python Information Retrieval Engine")
    parser.add_argument("--query", "-q", default="demam batuk", help="Kueri gejala medis")
    parser.add_argument("--method", "-m", choices=["vsm", "boolean", "bm25"], default="vsm")
    parser.add_argument("--topk", "-k", type=int, default=5)
    parser.add_argument("--eval", action="store_true", help="Jalankan evaluasi 10 query")
    parser.add_argument("--serve", action="store_true", help="Jalankan HTTP API")
    parser.add_argument("--host", default="127.0.0.1", help="Alamat bind backend")
    parser.add_argument("--port", type=int, default=8000, help="Port HTTP API")
    args = parser.parse_args()

    engine = get_medical_ir_engine()
    print(f"Korpus dimuat: {engine.N} dokumen | {len(engine.df)} term unik\n")

    if args.serve:
        run_http_server(engine, host=args.host, port=args.port)
        return

    if args.eval:
        evaluation = engine.run_system_evaluation()
        for key, value in evaluation.items():
            if key != "query_results":
                print(f"{key}: {value}")
        return

    if args.method == "boolean":
        result = engine.search_boolean(args.query)
        print(f"Query Boolean : {result['query']}")
        print(f"Postfix       : {' '.join(result['postfix_expression'])}")
        print(f"Total cocok   : {result['count']} dokumen")
        for item in result["matches"][:max(1, args.topk)]:
            print(f"- {item['doc_id']} | {item['disease_name']} | {item['source_url']}")
        return

    results = (
        engine.search_bm25(args.query, args.topk)
        if args.method == "bm25"
        else engine.search_vsm(args.query, args.topk)
    )
    print(f"Query         : {args.query}")
    print(f"Metode        : {args.method.upper()}")
    print(f"Token bersih  : {preprocess_text(args.query)}")
    for item in results:
        print(f"#{item['rank']:02d} {item['doc_id']} | score={item['score']:.6f} | {item['disease_name']}")


if __name__ == "__main__":
    main()
