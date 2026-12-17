"""Montagem reproduzível de cadernos V3 com rotação por matéria."""
from __future__ import annotations

import hashlib
import json
import random
import re
import secrets
from dataclasses import replace
from pathlib import Path

from src.adaptive_course import Question

BANK_PATH = Path(__file__).resolve().parent.parent / "data" / "questions_v3.json"
QUOTAS = {
    "portugues": 10,
    "raciocinio_logico": 5,
    "informatica_lgpd": 5,
    "contabilidade_geral": 12,
    "contabilidade_publica": 12,
    "afo_lrf": 6,
    "auditoria_governanca": 5,
    "economia": 2,
    "matematica_financeira_estatistica": 3,
}


def load_bank() -> list[Question]:
    questions = [Question(**row) for row in json.loads(BANK_PATH.read_text(encoding="utf-8"))]
    if len({q.id for q in questions}) != len(questions):
        raise ValueError("Há identificadores repetidos no banco.")
    for q in questions:
        if set(q.options) != set("ABCDE") or q.answer not in q.options or len(set(q.options.values())) != 5:
            raise ValueError(f"Alternativas inválidas em {q.id}.")
    for skill, count in QUOTAS.items():
        if sum(q.skill == skill for q in questions) < count:
            raise ValueError(f"Banco insuficiente para {skill}.")
    return questions


def make_exam(seed: str, round_number: int) -> tuple[str, list[Question]]:
    if not re.fullmatch(r"[A-F0-9]{10}", seed) or not 0 <= round_number <= 999999:
        raise ValueError("Série de cadernos inválida.")
    bank = load_bank()
    rng = random.Random(f"atlas-v3-{seed}-{round_number}")
    chosen = []
    for skill, count in QUOTAS.items():
        pool = sorted((q for q in bank if q.skill == skill), key=lambda q: q.id)
        random.Random(f"atlas-v3-pool-{seed}-{skill}").shuffle(pool)
        start = round_number * count
        chosen.extend(pool[(start + i) % len(pool)] for i in range(count))
    rng.shuffle(chosen)
    targets = list("ABCDE" * 12)
    for _ in range(200):
        rng.shuffle(targets)
        if not re.search(r"(.)\1\1", "".join(targets)):
            break
    else:
        targets = list("ABCDE" * 12)
    result = []
    for q, target in zip(chosen, targets):
        others = [v for k, v in q.options.items() if k != q.answer]
        rng.shuffle(others)
        options = {k: q.options[q.answer] if k == target else others.pop() for k in "ABCDE"}
        result.append(replace(q, options=options, answer=target))
    content = json.dumps([(q.id, q.prompt, q.options, q.answer) for q in result], sort_keys=True)
    check = hashlib.sha256(content.encode()).hexdigest()[:8].upper()
    return f"ATLAS-TJPB-V3-{seed}-{round_number:06d}-{check}", result


def replay_exam(protocol: str) -> tuple[str, list[Question]]:
    match = re.fullmatch(r"ATLAS-TJPB-V3-([A-F0-9]{10})-([0-9]{6})-([A-F0-9]{8})",
                         protocol.strip().upper())
    if not match:
        raise ValueError("Confira o protocolo V3 impresso na prova.")
    code, questions = make_exam(match[1], int(match[2]))
    if code != match[0]:
        raise ValueError("O protocolo não confere com o banco desta versão.")
    return code, questions


def next_series(cookie: str) -> tuple[str, int, str]:
    match = re.fullmatch(r"([A-F0-9]{10}):([0-9]{1,6})", cookie)
    if match and int(match[2]) < 999999:
        seed, number = match[1], int(match[2])
    else:
        seed, number = secrets.token_hex(5).upper(), 0
    return seed, number, f"{seed}:{number + 1}"
