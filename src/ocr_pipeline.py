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
import urllib.request
from typing import Any


def _embedded_text(data: bytes) -> str:
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as image:
            return str(image.info.get("prep_ocr_texto", ""))
    except Exception:
        return ""


def _protocol(text: str, fallback: str) -> str:
    match = re.search(r"(?:PROTOCOLO\s*:\s*)?(ATLAS-TJPB-[A-Z0-9-]+|PREP-(?:MV-)?[A-H]\d{2}-V\d+-T\d+-[A-F0-9]+)", text, re.I)
    return match.group(1).upper() if match else fallback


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
                "service_error": service_error}

    try:
        proc = subprocess.run(["tesseract", "stdin", "stdout", "-l", "por"], input=data,
                              capture_output=True, timeout=120, check=False)
        text = proc.stdout.decode("utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError) as exc:
        text = ""
        service_error = service_error or str(exc)
    answers = _parse_answers(text)
    protocol = _protocol(text, expected_protocol)
    confidence = 0.35 if answers else 0.0
    return {"status": "review_required", "source": "tesseract_fallback", "protocol": protocol,
            "answers": answers, "raw_text": text, "confidence": confidence,
            "review_required": True, "service_error": service_error,
            "message": "Leitura preliminar concluída; confirme itens sem marcação ou com baixa confiança."}
