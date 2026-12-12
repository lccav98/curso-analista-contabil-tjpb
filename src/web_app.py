"""Interface HTTP mínima para execução no Railway."""
from __future__ import annotations

import json
import os
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from src.adaptive_course import AdaptiveCourse, load_questions


COURSE = AdaptiveCourse(os.environ.get("DB_PATH", "data/course.db"))
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
APP_DIR = STATIC_DIR.parent


class Handler(BaseHTTPRequestHandler):
    def _json(self, payload: dict, status: int = 200) -> None:
        data = json.dumps(payload, ensure_ascii=False, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _authorized(self) -> bool:
        expected = os.environ.get("APP_API_KEY")
        return not expected or self.headers.get("X-API-Key") == expected

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/health":
            return self._json({"status": "ok", "service": "curso-adaptativo-tjpb"})
        if path == "/" or path == "/index.html":
            return self._static("index.html", "text/html; charset=utf-8")
        if path.startswith("/static/"):
            return self._static(path.removeprefix("/static/"), self._content_type(path))
        if path == "/apostila":
            return self._markdown_page("APOSTILA-INTENSIVA.md", "Apostila Intensiva — Analista Contador TJPB")
        if path == "/metodo":
            return self._markdown_page("docs/SISTEMA-ADAPTATIVO.md", "Sistema Adaptativo")
        if not self._authorized():
            return self._json({"error": "unauthorized"}, 401)
        if path == "/api/mastery":
            query = parse_qs(urlparse(self.path).query)
            return self._json(COURSE.mastery(int(query["student"][0]), query["skill"][0]))
        if path == "/api/next":
            query = parse_qs(urlparse(self.path).query)
            q = COURSE.next_question(int(query["student"][0]), query["skill"][0])
            return self._json({"question": q}, 200) if q else self._json({"question": None}, 404)
        if path == "/":
            body = b"<h1>Curso Adaptativo TJPB</h1><p>API ativa. Consulte /health.</p>"
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body); return
        self._json({"error": "not_found"}, 404)

    def _content_type(self, path: str) -> str:
        return {".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8"}.get(Path(path).suffix, "application/octet-stream")

    def _static(self, filename: str, content_type: str) -> None:
        target = (STATIC_DIR / filename).resolve()
        if STATIC_DIR not in target.parents or not target.is_file():
            return self._json({"error": "not_found"}, 404)
        data = target.read_bytes()
        self.send_response(200); self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def _app_file(self, filename: str, content_type: str) -> None:
        target = (APP_DIR / filename).resolve()
        if APP_DIR not in target.parents or not target.is_file():
            return self._json({"error": "not_found"}, 404)
        data = target.read_bytes()
        self.send_response(200); self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def _markdown_page(self, filename: str, title: str) -> None:
        target = (APP_DIR / filename).resolve()
        if APP_DIR not in target.parents or not target.is_file():
            return self._json({"error": "not_found"}, 404)
        content = html.escape(target.read_text(encoding="utf-8"))
        body = f"<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'><title>{html.escape(title)}</title><link rel='stylesheet' href='/static/styles.css'><style>.reading-page{{max-width:860px;padding-top:55px;padding-bottom:90px}}.reading-page pre{{white-space:pre-wrap;font:14px/1.75 var(--sans);color:#3e3a35;background:#fff;padding:40px;margin-top:40px;box-shadow:0 14px 40px rgba(36,31,25,.06);overflow:auto}}</style></head><body><main class='reading-page section-shell'><a class='text-link' href='/'>← Voltar ao início</a><pre>{content}</pre></main></body></html>".encode()
        self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def do_POST(self) -> None:
        if not self._authorized():
            return self._json({"error": "unauthorized"}, 401)
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length) or b"{}")
        try:
            if self.path == "/api/student":
                return self._json({"student_id": COURSE.add_student(payload["name"], payload["email"])}, 201)
            if self.path == "/api/seed":
                count = COURSE.import_questions(load_questions(payload.get("file", "data/questions.json")))
                return self._json({"imported": count})
            if self.path == "/api/answer":
                return self._json(COURSE.answer(int(payload["student_id"]), payload["question_id"], payload["selected"]))
            if self.path == "/api/email-preview":
                questions = COURSE.generate_exam(int(payload["student_id"]), int(payload.get("count", 10)))
                return self._json({"message": COURSE.send_exam_email(int(payload["student_id"]), questions, send=False)})
        except (KeyError, ValueError, json.JSONDecodeError) as exc:
            return self._json({"error": str(exc)}, 400)
        self._json({"error": "not_found"}, 404)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
