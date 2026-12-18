"""Interface HTTP mínima para execução no Railway."""
from __future__ import annotations

import json
import os
import html
import hmac
import secrets
import threading
import re
import tempfile
import time
import hashlib
import random
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from src.adaptive_course import AdaptiveCourse, load_questions
from src.ocr_pipeline import process_scan
from src.exam_bank import make_exam, next_series, replay_exam
from src import edition4, exam_print


COURSE = AdaptiveCourse(os.environ.get("DB_PATH", "data/course.db"))
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
APP_DIR = STATIC_DIR.parent
MAX_REQUEST_BYTES = 12 * 1024 * 1024
RATE_WINDOW_SECONDS = 60
RATE_LIMIT = 120
_REQUESTS: dict[str, list[float]] = {}
_SCAN_SLOT = threading.BoundedSemaphore(1)
_REVIEW_SECRET = secrets.token_bytes(32)


def _editions():
    bank = APP_DIR / "data" / "questions.json"
    return {name: load_questions(bank, balance=balance)[:60]
            for name, balance in (("original", False), ("balanced", True))}


def printed_exam(bank, code=None):
    """Reproduz o caderno V2. O sufixo detecta erro de digitação ou de versão."""
    if code is None:
        seed = secrets.token_hex(5).upper()
    else:
        match = re.fullmatch(r"(?:ATLAS-TJPB-)?V2-([A-F0-9]{10})-([A-F0-9]{8})",
                             str(code).strip().upper())
        if not match:
            raise ValueError("Digite o protocolo V2 que aparece na prova.")
        seed = match[1]
    rng = random.Random("atlas-v2-" + seed)
    skills = ("portugues", "raciocinio_logico", "informatica_lgpd")
    ordered = []
    for skill, size in zip(skills, (10, 5, 5)):
        ordered.extend(rng.sample([q for q in bank if q.skill == skill], size))
    ordered.extend(rng.sample([q for q in bank if q.skill not in skills], 40))
    targets = list("ABCDE"*12)
    for _ in range(200):
        rng.shuffle(targets)
        if not re.search(r"(.)\1\1", "".join(targets)):
            break
    else:
        targets = rng.sample(list("ABCDE"), 5)*12
    result = []
    for q, target in zip(ordered, targets):
        if q.id == "cp-02" and q.options[q.answer] == "Recolhimento":
            q = replace(q, prompt="Um contribuinte pagou um tributo ao banco arrecadador em dezembro. "
                        "O banco transferiu os recursos ao Tesouro em janeiro do ano seguinte. "
                        "Para fins orçamentários, a receita pertence ao exercício em que ocorreu qual etapa?",
                        options=dict(zip("ABCDE", ("Arrecadação", "Recolhimento", "Previsão",
                                                   "Lançamento", "Inscrição em dívida ativa"))),
                        answer="A", explanation="A arrecadação ocorreu em dezembro, quando o contribuinte pagou. "
                        "O recolhimento em janeiro não muda o exercício da receita (Lei 4.320/1964, art. 35, I).")
        others = [v for k, v in q.options.items() if k != q.answer]
        rng.shuffle(others)
        options = {k: q.options[q.answer] if k == target else others.pop() for k in "ABCDE"}
        result.append(replace(q, options=options, answer=target))
    content = json.dumps([(q.id, q.prompt, q.options, q.answer) for q in result], sort_keys=True)
    check = hashlib.sha256(content.encode()).hexdigest()[:8].upper()
    if code is not None and match[2] != check:
        raise ValueError("O protocolo não confere com este caderno. Verifique os caracteres antes de calcular.")
    return f"ATLAS-TJPB-V2-{seed}-{check}", result


def _ticket(expires, editions):
    # Vincula a conferência ao banco usado na leitura, mesmo em caso de atualização.
    return hmac.new(_REVIEW_SECRET, f"{expires}|{editions!r}".encode(), "sha256").hexdigest()


def review_options():
    editions = _editions()
    expires = int(time.time()) + 3600
    return {"expires": expires, "ticket": _ticket(expires, editions),
            "versions": {name: f"1A = {qs[0].options['A']} · 59A = {qs[58].options['A']}"
                         for name, qs in editions.items() if len(qs) == 60}}


def preview(payload):
    if not isinstance(payload, dict) or payload.get("confirmed") is not True:
        raise ValueError("Confirme a versão do caderno e as respostas.")
    editions = _editions()
    expires = int(payload.get("expires", 0))
    if expires < time.time() or not hmac.compare_digest(
            _ticket(expires, editions), str(payload.get("ticket", ""))):
        raise ValueError("A conferência expirou. Envie o arquivo novamente.")
    questions = editions.get(payload.get("version"), [])
    if payload.get("version") == "v2":
        _, questions = printed_exam(editions["original"], payload.get("protocol") or "")
    elif payload.get("version") == "v3":
        _, questions = replay_exam(payload.get("protocol") or "")
    elif payload.get("version") == "v4":
        _, questions, _ = edition4.replay(payload.get("protocol"))
    marks = payload.get("marks")
    if len(questions) != 60 or not isinstance(marks, str) or not re.fullmatch("[A-E-]{60}", marks):
        raise ValueError("Confira o modelo e informe as 60 respostas, inclusive as em branco.")
    # No caderno antigo faltou a opção "arrecadação" (Lei 4.320, art. 35, I).
    excluded = [i for i, q in enumerate(questions, 1)
                if q.id == "cp-02" and q.options[q.answer] == "Recolhimento"]
    mistakes = [{"number": i, "answer": q.answer, "explanation": q.explanation}
                for i, (q, mark) in enumerate(zip(questions, marks), 1)
                if i not in excluded and mark != q.answer]
    total = 60 - len(excluded)
    return {"score": total - len(mistakes), "total": total, "excluded": excluded,
            "mistakes": mistakes, "preview": True}


def _case_html(protocol: str) -> str:
    lines = "".join(f"<div class='case-line'><span>{n:02d}</span></div>" for n in range(1, 31))
    return f"""<section class='case-page' aria-labelledby='case-title'>
      <h2 id='case-title'>Estudo de caso — Contabilidade</h2>
      <p class='case-meta'><b>40 pontos · até 30 linhas</b> · Protocolo: {html.escape(protocol)}</p>
      <p>Uma empresa prestadora de serviços inicia o mês com R$ 100.000 em Caixa e R$ 30.000 em obrigações com fornecedores, sem outros ativos ou passivos. Durante o mês:</p>
      <ol>
        <li>paga R$ 12.000 das obrigações já registradas;</li>
        <li>recebe R$ 40.000 de empréstimo bancário, com vencimento em até 12 meses;</li>
        <li>compra à vista, por R$ 25.000, um equipamento no último dia do mês, disponível para uso apenas no mês seguinte;</li>
        <li>recebe R$ 9.000 por serviços prestados no próprio mês, ainda não registrados.</li>
      </ol>
      <p>Desconsidere juros, tributos, custos e outros fatos. Explique os efeitos contábeis dos quatro fatos, distinguindo movimentação de Caixa de reconhecimento no resultado. Apure os saldos finais de Caixa, Ativo, Passivo e Patrimônio Líquido, além do resultado do mês, e demonstre a equação patrimonial final.</p>
      <p class='case-meta'>Corrija esta parte separadamente. Não inclua esta página no arquivo de leitura da prova objetiva.</p>
      <div class='case-lines' aria-label='Folha de resposta com 30 linhas'>{lines}</div>
    </section>"""


class Handler(BaseHTTPRequestHandler):
    def _json(self, payload: dict, status: int = 200) -> None:
        data = json.dumps(payload, ensure_ascii=False, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self._security_headers()
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _authorized(self) -> bool:
        expected = os.environ.get("APP_API_KEY", "").strip()
        supplied = self.headers.get("X-API-Key", "")
        if not expected:
            # Fail closed in production: an omitted Railway variable must not
            # turn all student, OCR and email endpoints into public endpoints.
            return os.environ.get("ALLOW_UNAUTHENTICATED_API", "") == "1" and os.environ.get("APP_ENV", "").lower() in {"development", "test"}
        return bool(supplied) and hmac.compare_digest(supplied, expected)

    def _security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")

    def _rate_limited(self) -> bool:
        address = self.client_address[0] if self.client_address else "unknown"
        now = time.monotonic()
        recent = [stamp for stamp in _REQUESTS.get(address, []) if now - stamp < RATE_WINDOW_SECONDS]
        if len(recent) >= RATE_LIMIT:
            _REQUESTS[address] = recent
            return True
        recent.append(now)
        _REQUESTS[address] = recent
        return False

    def _request_size(self) -> int:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("Content-Length inválido") from exc
        if length < 0 or length > MAX_REQUEST_BYTES:
            raise ValueError("Requisição excede o limite permitido")
        return length

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/health":
            return self._json({"status": "ok", "service": "curso-adaptativo-tjpb"})
        if path == "/" or path == "/index.html":
            return self._static("index.html", "text/html; charset=utf-8")
        if path.startswith("/static/"):
            return self._static(path.removeprefix("/static/"), self._content_type(path))
        if path == "/apostila":
            return self._static("livro-texto.html", "text/html; charset=utf-8")
        if path == "/metodo":
            return self._markdown_page("docs/SISTEMA-ADAPTATIVO.md", "Sistema Adaptativo")
        if path in {"/prova", "/prova.pdf", "/discursiva", "/discursiva.pdf", "/espelho.pdf", "/api/conferencia"}:
            if self._rate_limited():
                return self._json({"error": "Aguarde um minuto e tente novamente."}, 429)
            if path == "/api/conferencia":
                return self._json(review_options())
            try:
                query = parse_qs(urlparse(self.path).query, keep_blank_values=True)
                previous = query.get("protocolo", [""])[0].strip().upper()
                if path == "/prova" and previous.startswith("ATLAS-TJPB-V3-"):
                    return self._print_page(previous)
                return self._print_v4(path, query)
            except ValueError as exc:
                return self._json({"error": str(exc)}, 400)
        if not self._authorized():
            return self._json({"error": "unauthorized"}, 401)
        if self._rate_limited():
            return self._json({"error": "too_many_requests"}, 429)
        if path == "/api/mastery":
            query = parse_qs(urlparse(self.path).query)
            return self._json(COURSE.mastery(int(query["student"][0]), query["skill"][0]))
        if path == "/api/next":
            query = parse_qs(urlparse(self.path).query)
            q = COURSE.next_question(int(query["student"][0]), query["skill"][0])
            return self._json({"question": q}, 200) if q else self._json({"question": None}, 404)
        if path == "/api/progress":
            query = parse_qs(urlparse(self.path).query)
            return self._json({"student_id": int(query["student"][0]),
                               "exams": COURSE.progress(int(query["student"][0]))})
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
        self.send_response(200); self.send_header("Content-Type", content_type); self._security_headers()
        self.send_header("Cache-Control", "no-store" if filename.endswith(".html") else "public, max-age=300")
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
        content = self._render_markdown(target.read_text(encoding="utf-8"))
        body = f"<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'><title>{html.escape(title)}</title><link rel='stylesheet' href='/static/styles.css'><style>.reading-page{{max-width:860px;padding-top:55px;padding-bottom:90px}}.reading-page article{{background:#fff;padding:40px;margin-top:40px;box-shadow:0 14px 40px rgba(36,31,25,.06);color:#3e3a35;line-height:1.7}}.reading-page h1,.reading-page h2,.reading-page h3{{color:#151515;line-height:1.15}}.reading-page h1{{font-size:34px}}.reading-page h2{{font-size:25px;margin-top:36px}}.reading-page pre{{white-space:pre-wrap;background:#f5f3ef;padding:18px;overflow:auto;font:13px/1.55 var(--mono)}}.reading-page code{{font-family:var(--mono);background:#f5f3ef;padding:2px 5px}}.reading-page .formula{{font-family:inherit;color:#151515;font-weight:600;white-space:nowrap}}.reading-page li{{margin:7px 0}}</style></head><body><main class='reading-page section-shell'><a class='text-link' href='/'>← Voltar ao início</a><article>{content}</article></main></body></html>".encode()
        self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self._security_headers()
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    @staticmethod
    def _inline_markdown(text: str) -> str:
        escaped = html.escape(text)
        escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
        escaped = re.sub(r"`([^`]+)`", r"<span class='formula'>\1</span>", escaped)
        return escaped

    @staticmethod
    def _render_markdown(source: str) -> str:
        output = []
        paragraph = []
        in_code = False
        code_lines = []
        def flush_paragraph():
            if paragraph:
                output.append("<p>" + Handler._inline_markdown(" ".join(paragraph)) + "</p>")
                paragraph.clear()
        for line in source.splitlines():
            if line.strip().startswith("```"):
                flush_paragraph()
                if in_code:
                    output.append("<pre><code>" + html.escape("\n".join(code_lines)) + "</code></pre>")
                    code_lines.clear()
                in_code = not in_code
                continue
            if in_code:
                code_lines.append(line)
                continue
            stripped = line.strip()
            if not stripped:
                flush_paragraph(); continue
            heading = re.match(r"^(#{1,3})\s+(.*)$", stripped)
            if heading:
                flush_paragraph(); level = len(heading.group(1)); text = heading.group(2); anchor = ""
                anchor_match = re.search(r"\s*\{#([a-zA-Z0-9_-]+)\}$", text)
                if anchor_match:
                    anchor = f" id='{anchor_match.group(1)}'"; text = text[:anchor_match.start()]
                output.append(f"<h{level}{anchor}>" + html.escape(text) + f"</h{level}>"); continue
            item = re.match(r"^[-*]\s+(.*)$", stripped)
            if item:
                flush_paragraph(); output.append("<li>" + Handler._inline_markdown(item.group(1)) + "</li>"); continue
            paragraph.append(stripped)
        if paragraph:
            output.append("<p>" + Handler._inline_markdown(" ".join(paragraph)) + "</p>")
            paragraph.clear()
        if in_code:
            output.append("<pre><code>" + html.escape("\n".join(code_lines)) + "</code></pre>")
        return "\n".join(output)

    def _print_page(self, previous=None) -> None:
        """Compatibilidade com as provas V3 emitidas antes da mudança de banco."""
        match = re.search(r"(?:^|;\s*)atlas_series=([A-F0-9:]+)(?:;|$)", self.headers.get("Cookie", ""))
        seed, number, next_cookie = next_series(match[1] if match else "")
        protocol, questions = replay_exam(previous) if previous else make_exam(seed, number)
        question_html = []
        for number, question in enumerate(questions, 1):
            options = "".join(f"<li><b>{html.escape(key)})</b> {html.escape(value)}</li>" for key, value in sorted(question.options.items()))
            question_html.append(f"<article class='question'><h3>{number}. {html.escape(question.prompt)}</h3><ul>{options}</ul></article>")
        answer_rows = "".join(
            "<div class='answer-row'><b>{:02d}</b>{}</div>".format(
                i, "".join(f"<span class='answer-cell'><i></i>{key}</span>" for key in "ABCDE")
            ) for i in range(1, len(questions) + 1)
        )
        body = """<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Prova impressa — Atlas Contábil</title><style>
        body{font:16px Arial,sans-serif;color:#111;max-width:900px;margin:0 auto;padding:28px}.toolbar{background:#f3f0eb;padding:16px;margin-bottom:24px}button{padding:10px 16px;font-weight:bold}h1{font-size:24px}.meta{border:1px solid #111;padding:14px;display:grid;grid-template-columns:2fr 1fr;gap:10px}.question{break-inside:avoid;border-bottom:1px solid #ddd;padding:12px 0}.question h3{font-size:16px;line-height:1.45;margin:0 0 8px}.question ul{list-style:none;padding:0;margin:0}.question li{padding:4px 0;line-height:1.4}.answer-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin-top:16px}.answer-row{display:grid;grid-template-columns:34px repeat(5,1fr);gap:4px;align-items:center;border:1px solid #111;padding:7px 5px;min-height:28px;font-size:12px}.answer-row b{text-align:center}.answer-cell{text-align:center;white-space:nowrap}.answer-cell i{display:inline-block;width:14px;height:14px;border:1.5px solid #111;border-radius:50%;vertical-align:-3px;margin-right:2px}.page-break{break-before:page}@media print{.toolbar{display:none}body{padding:0}.question{font-size:12px}.question h3{font-size:13px}}
        .case-page{break-before:page;font-size:13px;line-height:1.3}.case-page h2{margin:0 0 .4em}.case-page p,.case-page ol{margin:.48em 0}.case-page ol{padding-left:1.8em}.case-meta{font-size:11px}.case-lines{margin-top:.65em;border-top:1px solid #888}.case-line{height:5.8mm;border-bottom:1px solid #888;display:flex;align-items:center;break-inside:avoid}.case-line span{color:#444;font-size:10px;width:10mm;text-align:center}
        @media print{body:has(#include-case:not(:checked)) .case-page{display:none}}
        </style></head><body><div class='toolbar'><button onclick='window.print()'>Imprimir caderno</button><p>Planeje uma sessão de 5 horas: 60 questões objetivas e 1 estudo de caso. Na leitura digital, envie apenas as páginas da parte objetiva.</p><p><label><input id="include-case" type="checkbox" checked> Incluir o estudo de caso na impressão</label></p></div><h1>Atlas Contábil — Prova presencial simulada</h1><div class='meta'><span>Nome: __________________________________</span><span>Data: ____/____/______</span><span>Protocolo: __PROTOCOL__</span><span>Tempo: __________________</span></div><p><b>Instruções:</b> marque uma única alternativa. O gabarito não aparece nesta impressão.</p><h2>Questões</h2>""" + "".join(question_html) + """<div class='page-break'></div><h2>Folha de respostas</h2><div class='answer-grid'>""" + answer_rows + """</div><h2>Registro do candidato</h2><p>Tempo de início: __________ &nbsp;&nbsp; Tempo de término: __________</p><p>Observações:</p><p>________________________________________________________________________________</p>""" + _case_html(protocol) + """</body></html>"""
        body = body.replace("__PROTOCOL__", protocol)
        body = body.replace("<h2>Folha de respostas</h2>",
                            f"<h2>Folha de respostas</h2><p>Protocolo: {protocol}</p>")
        body = body.replace("O gabarito não aparece nesta impressão.",
                            "Guarde o protocolo V3. Ele identifica a ordem das questões e das alternativas.")
        data = body.encode()
        self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Cache-Control", "no-store"); self._security_headers()
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto", "").split(",")[0].strip() == "https" else ""
        if not previous:
            self.send_header("Set-Cookie", f"atlas_series={next_cookie}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Lax{secure}")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def _print_v4(self, path, query):
        cookie = None
        match = re.search(r"(?:^|;\s*)atlas_v4=([A-F0-9]{10}):([0-9]{1,6})(?:;|$)", self.headers.get("Cookie", ""))
        if "protocolo" in query or path in {"/espelho.pdf", "/discursiva.pdf"}:
            exam = edition4.replay(query.get("protocolo", [""])[0])
            if not match and path != "/espelho.pdf":
                _, _, _, seed, number, _ = exam[0].split("-")
                cookie = f"{seed}:{int(number)+1}"
        elif path == "/discursiva" and match and int(match[2]) > 0:
            exam = edition4.assemble(match[1], int(match[2])-1)
        else:
            seed, number, cookie = next_series(f"{match[1]}:{match[2]}" if match else "")
            exam = edition4.assemble(seed, number)
        if path == "/discursiva":
            self.send_response(303)
            self._security_headers()
            self.send_header("Cache-Control", "no-store")
            self.send_header("Location", f"/prova?protocolo={exam[0]}#caso")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if path == "/prova":
            data = exam_print.webpage(*exam)
            mime = "text/html; charset=utf-8"
        else:
            sheets = exam_print.pages(*exam, key=path == "/espelho.pdf")
            if path == "/discursiva.pdf":
                sheets = sheets[-3:-1]
            data = exam_print.pdf_bytes(sheets)
            mime = "application/pdf"
        self.send_response(200)
        self._security_headers()
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        if mime == "application/pdf":
            self.send_header("Content-Disposition", f'attachment; filename="{path[1:-4]}-{exam[0]}.pdf"')
        if cookie:
            secure = "; Secure" if self.headers.get("X-Forwarded-Proto", "").split(",")[0].strip() == "https" else ""
            self.send_header("Set-Cookie", f"atlas_v4={cookie}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Lax{secure}")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _scan_upload(self, body: bytes) -> tuple[str, bytes]:
        content_type = self.headers.get("Content-Type", "")
        marker = "boundary="
        if marker not in content_type:
            raise ValueError("Content-Type multipart/form-data ausente")
        boundary = ("--" + content_type.split(marker, 1)[1].strip().strip('"')).encode()
        for part in body.split(boundary):
            if b'name="scan"' not in part:
                continue
            header, separator, content = part.partition(b"\r\n\r\n")
            if not separator:
                continue
            filename = "scan.bin"
            match = re.search(rb'filename="([^"]+)"', header)
            if match:
                filename = match.group(1).decode("utf-8", errors="replace")
            return filename, content.removesuffix(b"\r\n")
        raise ValueError("Envie o arquivo no campo scan")

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        # O upload é iniciado pelo navegador público. Ele permanece protegido
        # por limite de tamanho, rate limit e validação do pipeline; as demais
        # operações continuam exigindo a chave da API.
        if path not in {"/api/ocr", "/api/ocr/preview"} and not self._authorized():
            return self._json({"error": "unauthorized"}, 401)
        if self._rate_limited():
            return self._json({"error": "too_many_requests"}, 429)
        try:
            if path == "/api/ocr":
                length = self._request_size()
                if length == 0:
                    raise ValueError("Envie um arquivo de prova")
                filename, scan = self._scan_upload(self.rfile.read(length))
                if not _SCAN_SLOT.acquire(blocking=False):
                    return self._json({"error": "Há outra prova em leitura. Tente novamente em instantes."}, 503)
                try:
                    result = process_scan(scan, filename, self.headers.get("X-OCR-Protocol", ""))
                finally:
                    _SCAN_SLOT.release()
                result["review"] = review_options()
                return self._json(result)
            length = self._request_size()
            if path == "/api/ocr/preview" and length > 2048:
                return self._json({"error": "Conferência inválida."}, 413)
            payload = json.loads(self.rfile.read(length) or b"{}")
            if path == "/api/ocr/preview":
                return self._json(preview(payload))
            if path == "/api/student":
                return self._json({"student_id": COURSE.add_student(payload["name"], payload["email"])}, 201)
            if path == "/api/seed":
                if payload.get("file", "data/v4") not in {"data/questions.json", "data/questions_v3.json", "data/v4"}:
                    raise ValueError("Banco de questões não autorizado")
                count = COURSE.import_questions(edition4.active_bank())
                return self._json({"imported": count})
            if path == "/api/answer":
                return self._json(COURSE.answer(int(payload["student_id"]), payload["question_id"], payload["selected"]))
            if path == "/api/email-preview":
                questions = COURSE.generate_exam(int(payload["student_id"]), int(payload.get("count", 60)))
                return self._json({"message": COURSE.send_exam_email(int(payload["student_id"]), questions, send=False)})
            if path == "/api/exam":
                return self._json(COURSE.create_exam(int(payload["student_id"]), int(payload.get("count", 60)), payload.get("title", "Simulado completo")), 201)
            if path == "/api/exam/answer":
                return self._json(COURSE.answer_exam_item(int(payload["exam_id"]), int(payload["position"]), payload["selected"]))
            if path == "/api/exam/finish":
                return self._json(COURSE.finish_exam(int(payload["exam_id"])))
        except (KeyError, ValueError, json.JSONDecodeError, TypeError) as exc:
            return self._json({"error": str(exc)}, 400)
        self._json({"error": "not_found"}, 404)


if __name__ == "__main__":
    COURSE.ensure_active_bank()
    port = int(os.environ.get("PORT", "8080"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
