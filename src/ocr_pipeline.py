"""Leitura preliminar de cadernos digitalizados do Atlas Contábil."""
from __future__ import annotations

import io
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any


from PIL import Image
from src.booklet import read_booklet
from src.answer_card import read_card


def _protocol(text: str, fallback: str) -> str:
    match = re.search(r"(?:PROTOCOLO\s*:\s*)?(ATLAS-TJPB-[A-Z0-9_-]+|PREP-(?:MV-)?[A-H]\d{2}-V\d+-T\d+-[A-F0-9]+)", text, re.I)
    return match.group(1).upper() if match else fallback


def _is_pdf(data: bytes, filename: str) -> bool:
    return filename.lower().endswith(".pdf") or data[:5] == b"%PDF-"


MAX_PAGES = 20


def _pdf_pages(data: bytes, root: Path):
    """Renderização com limite de páginas e de pixels, independente do DPI do scanner."""
    source = root / "scan.pdf"
    source.write_bytes(data)
    subprocess.run(
        ["pdftoppm", "-gray", "-scale-to", "2000", "-l", str(MAX_PAGES + 1),
         str(source), str(root / "page")],
        capture_output=True, timeout=65, check=True,
    )
    pages = sorted(root.glob("page-*.pgm"), key=lambda p: int(p.stem.split("-")[-1]))
    if len(pages) > MAX_PAGES:
        raise ValueError("Envie um PDF com até 20 páginas.")
    if not pages:
        raise ValueError("O PDF não contém páginas legíveis.")
    return pages


def _tesseract_tsv(data: bytes) -> str:
    proc = subprocess.run(["tesseract", "stdin", "stdout", "-l", "por", "tsv"], input=data,
                          capture_output=True, timeout=25, check=True)
    return proc.stdout.decode("utf-8", errors="replace")


def _mark_score(image, left: int, top: int, width: int, height: int) -> float:
    """Mede tinta ao redor da letra, onde normalmente aparece um círculo manual."""
    try:
        margin = max(5, round(min(width, height) * 0.45))
        x0, y0 = max(0, left - margin), max(0, top - margin)
        x1, y1 = min(image.width, left + width + margin), min(image.height, top + height + margin)
        outer = image.crop((x0, y0, x1, y1))
        inner = image.crop((max(0, left - 2), max(0, top - 2),
                            min(image.width, left + width + 2), min(image.height, top + height + 2)))
        outer_dark = sum(outer.histogram()[:200])
        inner_dark = sum(inner.histogram()[:200])
        ring_area = max(1, outer.width * outer.height - inner.width * inner.height)
        return (outer_dark - inner_dark) / ring_area
    except (ValueError, OSError):
        return 0.0


def _option_token(word: str) -> str:
    token = word.strip().upper().lstrip("([{<")
    match = re.match(r"^([ABCDE])([\).\]:,;]*(?:\d)?)?$", token)
    return match.group(1) if match else ""


def _omr_answers(data: bytes, tsv: str, threshold: float = 0.015, margin: float = 0.012) -> tuple[dict[str, str], list[str]]:
    """Reconhece apenas uma alternativa claramente marcada por questão."""
    import csv
    from io import StringIO

    candidates: dict[str, list[tuple[str, float]]] = {}
    current_question = ""
    with Image.open(io.BytesIO(data)) as page:
        image = page.convert("L")
    rows = csv.DictReader(StringIO(tsv), delimiter="\t")
    for row in rows:
        word = (row.get("text") or "").strip().upper()
        if not word:
            continue
        number = re.match(r"^(\d{1,3})(?:[.)\]:-]*)?$", word)
        try:
            word_number = int(row.get("word_num") or "99")
        except ValueError:
            word_number = 99
        if number and word_number == 1 and 1 <= int(number[1]) <= 60 and word.endswith((".", ")")):
            current_question = number.group(1).zfill(2)
            continue
        option = _option_token(word)
        if not option or not current_question:
            continue
        try:
            score = _mark_score(image, int(row["left"]), int(row["top"]), int(row["width"]), int(row["height"]))
        except (KeyError, ValueError):
            continue
        candidates.setdefault(current_question, []).append((option, score))

    answers: dict[str, str] = {}
    ambiguous: list[str] = []
    for question, options in candidates.items():
        if len(options) != 5 or {letter for letter, _ in options} != set("ABCDE"):
            ambiguous.append(question)
            continue
        options.sort(key=lambda item: item[1], reverse=True)
        best = options[0]
        second = options[1][1] if len(options) > 1 else 0.0
        baseline = sorted(score for _, score in options)[len(options) // 2]
        is_outlier = best[1] >= threshold and best[1] >= baseline + margin
        if is_outlier and best[1] - second >= margin:
            answers[question] = best[0]
        elif best[1] >= threshold and best[1] - second < margin:
            ambiguous.append(question)
    return answers, ambiguous


def _parse_answers(text: str) -> dict[str, str]:
    answers: dict[str, str] = {}
    for match in re.finditer(r"(?:\[?QUEST(?:ÃO|AO)?\s*:?\s*(\d{1,3})\]?\s*[:=-]?\s*)([ABCDE])\b", text, re.I):
        answers[match.group(1).zfill(2)] = match.group(2).upper()
    return answers


def _specialized_service(data: bytes, filename: str, protocol: str) -> dict[str, Any] | None:
    url = os.environ.get("OCR_SERVICE_URL")
    if not url:
        return None
    boundary = "----AtlasContabilOCR"
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"scan\"; filename=\"{filename}\"\r\n"
            "Content-Type: application/octet-stream\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "X-OCR-Protocol": protocol,
    })
    with urllib.request.urlopen(request, timeout=180) as response:
        result = json.loads(response.read().decode("utf-8"))
    result.setdefault("source", "ocr_especializado")
    result.setdefault("review_required", False)
    return result


def process_scan(data: bytes, filename: str, expected_protocol: str = "") -> dict[str, Any]:
    if not data:
        raise ValueError("Arquivo de scan vazio")
    with tempfile.TemporaryDirectory(prefix="atlas-ocr-") as directory:
        return _scan(data, filename, expected_protocol, Path(directory))


def _scan(data, filename, expected_protocol, root):
    started = time.perf_counter()
    elapsed = dict(rasterization=0., ocr=0., omr=0.)
    errors = []
    pages = []
    answers = {}
    ambiguous = set()
    protocol = ""
    pdf = _is_pdf(data, filename)

    def measure(stage, fn, *args):
        before = time.perf_counter()
        try:
            return fn(*args)
        finally:
            elapsed[stage] += (time.perf_counter() - before) * 1000

    def merge(items, doubts):
        ambiguous.update(doubts)
        for key, option in items.items():
            if key in answers and option != answers[key]:
                ambiguous.add(key)
            elif key not in ambiguous:
                answers[key] = option
        for key in ambiguous:
            answers.pop(key, None)

    try:
        remote = _specialized_service(data, filename, expected_protocol)
        if remote and remote.get("answers"):
            return remote
    except Exception:
        errors.append("serviço externo")

    # A numeração por posição só vale no caderno completo. Em leituras
    # parciais o texto precisa fornecer o número de cada questão.
    groups = []
    cards = []
    def inspect_page(content):
        with Image.open(io.BytesIO(content)) as image:
            if image.width * image.height > 25_000_000:
                raise ValueError("A imagem é muito grande. Reduza a resolução antes de enviar.")
            card = read_card(image)
            if card is not None:
                cards.append(card)
                return []
            return read_booklet(image)

    try:
        files = measure("rasterization", _pdf_pages, data, root) if pdf else [None]
        for page in files:
            marks = measure("omr", inspect_page, page.read_bytes() if page else data)
            pages.append({"page": len(pages) + 1, "blocks": len(marks)})
            groups.extend(marks)
    except subprocess.TimeoutExpired:
        errors.append("tempo de conversão do PDF esgotado")
    except (OSError, subprocess.SubprocessError, Image.DecompressionBombError):
        errors.append("conversão do PDF" if pdf else "abertura da imagem")

    complete = len(groups) == 60 and all(p["blocks"] for p in pages) and not any(
        e != "serviço externo" for e in errors)
    if len(cards) > 1:
        raise ValueError("Envie somente um cartão de respostas por vez.")
    if cards:
        merge(*cards[0])
    elif complete:
        for number, mark in enumerate(groups, 1):
            key = f"{number:02d}"
            if mark == "?":
                ambiguous.add(key)
            elif mark:
                answers[key] = mark
    elif not errors or errors == ["serviço externo"]:
        try:
            for page in files:
                content = page.read_bytes() if page else data
                if time.perf_counter() - started > 95:
                    raise TimeoutError()
                tsv = measure("ocr", _tesseract_tsv, content)
                words = " ".join(line.split("\t")[-1] for line in tsv.splitlines())
                protocol = _protocol(words, protocol)
                items, doubts = measure("omr", _omr_answers, content, tsv)
                merge(items, doubts)
        except (TimeoutError, subprocess.TimeoutExpired):
            errors.append("tempo de leitura esgotado")
        except (OSError, subprocess.SubprocessError):
            errors.append("leitura de texto indisponível")

    missing = sorted({f"{n:02d}" for n in range(1, 61)} - answers.keys() - ambiguous)
    if cards:
        message = "Cartão V4 localizado. Digite o protocolo e confira as 60 marcações antes de calcular a nota objetiva."
    elif errors and not answers:
        message = "Falha no processamento (" + ", ".join(errors) + "). Tente novamente ou preencha as respostas abaixo."
    elif not answers and not ambiguous:
        message = "Nenhuma marcação identificada. Confira se o caderno está completo e na ordem ou preencha as respostas abaixo."
    elif complete:
        message = "Confira a ordem das páginas e as respostas indicadas antes de calcular o resultado."
    else:
        message = "Leitura parcial. Confira a numeração e complete as respostas."
    elapsed["total"] = (time.perf_counter() - started) * 1000
    return {"status": "review_required", "source": "card-v4" if cards else "booklet" if complete else "tesseract_fallback",
            "protocol": protocol, "answers": answers, "ambiguous_answers": sorted(ambiguous),
            "missing_answers": missing, "pages": pages, "errors": errors,
            "coverage": len(answers) / 60, "review_required": True,
            "timings_ms": {k: round(v, 1) for k, v in elapsed.items()}, "message": message}
