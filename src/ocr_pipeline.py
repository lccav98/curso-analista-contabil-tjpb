"""Contrato de OCR para a folha padronizada do Atlas Contábil.

O fluxo prioriza o OCR especializado configurado em OCR_SERVICE_URL. A camada
embutida em PNG é útil para testes e para provas geradas pelo pipeline legado;
em produção, o serviço especializado deve validar protocolo, páginas e campos.
"""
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


def _embedded_text(data: bytes) -> str:
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as image:
            return str(image.info.get("prep_ocr_texto", ""))
    except Exception:
        return ""


def _protocol(text: str, fallback: str) -> str:
    match = re.search(r"(?:PROTOCOLO\s*:\s*)?(ATLAS-TJPB-[A-Z0-9_-]+|PREP-(?:MV-)?[A-H]\d{2}-V\d+-T\d+-[A-F0-9]+)", text, re.I)
    return match.group(1).upper() if match else fallback


def _is_pdf(data: bytes, filename: str) -> bool:
    return filename.lower().endswith(".pdf") or data[:5] == b"%PDF-"


def _pdf_pages(data: bytes) -> list[bytes]:
    """Converte um PDF escaneado em PNGs para o Tesseract."""
    with tempfile.TemporaryDirectory(prefix="atlas-ocr-") as directory:
        root = Path(directory)
        source = root / "scan.pdf"
        prefix = root / "page"
        source.write_bytes(data)
        subprocess.run(
            ["pdftoppm", "-png", "-r", "180", str(source), str(prefix)],
            capture_output=True, timeout=180, check=True,
        )
        pages = sorted(root.glob("page-*.png"))
        if not pages:
            raise ValueError("Não foi possível rasterizar o PDF")
        return [page.read_bytes() for page in pages]


def _tesseract(data: bytes) -> str:
    proc = subprocess.run(["tesseract", "stdin", "stdout", "-l", "por"], input=data,
                          capture_output=True, timeout=120, check=False)
    return proc.stdout.decode("utf-8", errors="replace")


def _tesseract_tsv(data: bytes) -> str:
    proc = subprocess.run(["tesseract", "stdin", "stdout", "-l", "por", "tsv"], input=data,
                          capture_output=True, timeout=120, check=False)
    return proc.stdout.decode("utf-8", errors="replace")


def _mark_score(data: bytes, left: int, top: int, width: int, height: int) -> float:
    """Mede tinta ao redor da letra, onde normalmente aparece um círculo manual."""
    try:
        from PIL import Image
        image = Image.open(io.BytesIO(data)).convert("L")
        margin = max(5, round(min(width, height) * 0.45))
        x0, y0 = max(0, left - margin), max(0, top - margin)
        x1, y1 = min(image.width, left + width + margin), min(image.height, top + height + margin)
        outer = image.crop((x0, y0, x1, y1))
        inner = image.crop((max(0, left - 2), max(0, top - 2),
                            min(image.width, left + width + 2), min(image.height, top + height + 2)))
        outer_dark = sum(pixel < 200 for pixel in outer.getdata())
        inner_dark = sum(pixel < 200 for pixel in inner.getdata())
        ring_area = max(1, outer.width * outer.height - inner.width * inner.height)
        return (outer_dark - inner_dark) / ring_area
    except Exception:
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
        if number and word_number <= 2:
            current_question = number.group(1).zfill(2)
            continue
        option = _option_token(word)
        if not option or not current_question:
            continue
        try:
            score = _mark_score(data, int(row["left"]), int(row["top"]), int(row["width"]), int(row["height"]))
        except (KeyError, ValueError):
            continue
        candidates.setdefault(current_question, []).append((option, score))

    answers: dict[str, str] = {}
    ambiguous: list[str] = []
    for question, options in candidates.items():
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
    started = time.perf_counter()
    service_error = None
    try:
        remote = _specialized_service(data, filename, expected_protocol)
        if remote is not None:
            return remote
    except Exception as exc:  # fallback auditável; não perde o envio
        service_error = str(exc)

    embedded = _embedded_text(data)
    if embedded:
        protocol = _protocol(embedded, expected_protocol)
        return {"status": "recognized", "source": "embedded_protocol", "protocol": protocol,
                "answers": _parse_answers(embedded), "raw_text": embedded,
                "confidence": 1.0, "review_required": False,
                "service_error": service_error,
                "timings_ms": {"total": round((time.perf_counter() - started) * 1000, 1)}}

    omr_answers: dict[str, str] = {}
    ambiguous_answers: list[str] = []
    rasterization_ms = ocr_ms = omr_ms = 0.0
    raster_started = time.perf_counter()
    try:
        pages = _pdf_pages(data) if _is_pdf(data, filename) else [data]
        rasterization_ms = round((time.perf_counter() - raster_started) * 1000, 1)
        texts = []
        ocr_started = time.perf_counter()
        for page in pages:
            texts.append(_tesseract(page))
        ocr_ms = round((time.perf_counter() - ocr_started) * 1000, 1)
        omr_started = time.perf_counter()
        for page in pages:
            page_tsv = _tesseract_tsv(page)
            page_answers, page_ambiguous = _omr_answers(page, page_tsv)
            omr_answers.update(page_answers)
            ambiguous_answers.extend(page_ambiguous)
        omr_ms = round((time.perf_counter() - omr_started) * 1000, 1)
        text = "\n".join(texts)
    except (OSError, subprocess.SubprocessError) as exc:
        text = ""
        service_error = service_error or str(exc)
    except ValueError as exc:
        text = ""
        service_error = service_error or str(exc)
    answers = _parse_answers(text)
    answers.update(omr_answers)
    protocol = _protocol(text, expected_protocol)
    confidence = 0.35 if answers else 0.0
    source = "tesseract_fallback_pdf" if _is_pdf(data, filename) else "tesseract_fallback"
    message = "Leitura preliminar concluída; confirme itens sem marcação ou com baixa confiança."
    if not answers and not ambiguous_answers:
        message = "Não foi possível localizar marcações. Envie a folha inteira, sem cortes, em PDF ou imagem nítida."
    return {"status": "review_required", "source": source, "protocol": protocol,
            "answers": answers, "raw_text": text, "confidence": confidence,
            "ambiguous_answers": sorted(set(ambiguous_answers)),
            "review_required": True, "service_error": service_error,
            "timings_ms": {"rasterization": rasterization_ms, "ocr": ocr_ms, "omr": omr_ms,
                           "total": round((time.perf_counter() - started) * 1000, 1)},
            "message": message}

