"""Simulados autorais V4. Arquivos de edições publicadas são imutáveis."""
from __future__ import annotations

import hashlib
import json
import random
import re
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

from src.adaptive_course import Question
from src.exam_bank import QUOTAS

ROOT = Path(__file__).resolve().parents[1] / "data" / "v4"
FILES = ("pt", "rlti", "cg", "cp", "afo", "quant")
LETTERS = "ABCDE"
LABELS = ("Língua Portuguesa", "Raciocínio Lógico e Matemático",
          "Informática e Proteção de Dados", "Contabilidade Geral",
          "Contabilidade Pública", "Administração Financeira e Orçamentária",
          "Controle, Auditoria e Governança", "Economia", "Matemática Financeira e Estatística")
SUBJECTS = dict(zip(QUOTAS, LABELS))
SOURCE = "Atlas Contábil • Simulado autoral V4"


def normalized(prompt):
    return " ".join(re.sub(r"\d+(?:[.,]\d+)?", "#", prompt.casefold()).split())


def permute(q, rng, target):
    others = [v for letter, v in q.options.items() if letter != q.answer]
    rng.shuffle(others)
    choices = {k: q.options[q.answer] if k == target else others.pop() for k in LETTERS}
    return replace(q, options=choices, answer=target)


@lru_cache(maxsize=1)
def content():
    groups = {name: [] for name in QUOTAS}
    seen = set()
    for code in FILES:
        for number, line in enumerate((ROOT / (code + ".txt")).read_text("utf-8-sig").splitlines(), 1):
            fields = [v.strip() for v in line.split("|")]
            ref = f"v4-{code}-{number:03}"
            if len(fields) != 9 or not all(fields):
                raise ValueError(f"{ref}: campos incompletos")
            skill, level, prompt, *options, explanation = fields
            if skill not in groups or not 1 <= int(level) <= 5 or normalized(prompt) in seen:
                raise ValueError(f"{ref}: matéria, nível ou repetição")
            if len({o.casefold().rstrip('.') for o in options}) != 5:
                raise ValueError(f"{ref}: alternativas repetidas")
            seen.add(normalized(prompt))
            groups[skill].append(Question(ref, skill, int(level), prompt,
                                          dict(zip(LETTERS, options)), "A", explanation, SOURCE))
    if any(len(groups[k]) != 5 * n for k, n in QUOTAS.items()):
        raise ValueError("Quantidade de questões por disciplina inválida.")
    cases = json.loads((ROOT / "cases.json").read_text("utf-8"))
    if len(cases) != 5 or any(len(c["parts"]) != 4 for c in cases):
        raise ValueError("Verifique os estudos de caso.")
    return groups, cases


def letters(rng):
    # Uma permutação equilibrada, sem uma sequência cíclica previsível.
    result = list(LETTERS * 12)
    while True:
        rng.shuffle(result)
        if not re.search(r"(.)\1\1", "".join(result)):
            return result


def assemble(seed, number):
    if not re.fullmatch("[A-F0-9]{10}", seed) or not 0 <= number <= 999999:
        raise ValueError("Série inválida.")
    groups, cases = content()
    order = list(range(5))
    random.Random("atlas-forms-" + seed).shuffle(order)
    form = order[number % 5]
    rng = random.Random(f"atlas-v4-{seed}-{number}")
    selected = []
    for skill, count in QUOTAS.items():
        block = groups[skill][form * count:(form + 1) * count]
        rng.shuffle(block)
        selected.extend(block)
    exam = [permute(q, rng, target) for q, target in zip(selected, letters(rng))]
    case = cases[form]
    raw = json.dumps([seed, number, [vars(q) for q in exam], case], sort_keys=True)
    check = hashlib.sha256(raw.encode()).hexdigest()[:8].upper()
    return f"ATLAS-TJPB-V4-{seed}-{number:06}-{check}", exam, case


def replay(protocol):
    code = str(protocol).strip().upper()
    match = re.fullmatch(r"ATLAS-TJPB-V4-([A-F0-9]{10})-([0-9]{6})-([A-F0-9]{8})", code)
    if not match:
        raise ValueError("Digite o protocolo V4 completo do caderno.")
    result = assemble(match[1], int(match[2]))
    if code != result[0]:
        raise ValueError("O protocolo V4 não confere. Confira os caracteres no cartão.")
    return result


def active_bank():
    # IDs e alternativas estáveis para tentativas armazenadas no SQLite.
    return [q for n in range(5) for q in assemble("0000000000", n)[1]]


def case_for(questions):
    if len(questions) != 60 or not questions[0].id.startswith("v4-"):
        return None
    for i in range(5):
        _, items, case = assemble("0000000000", i)
        if {q.id for q in questions} == {q.id for q in items}:
            return case
    return None


def assignment(case):
    return "\n".join([case["title"], case["scenario"]] +
                     [f"{letter}) {pair[0]}" for letter, pair in zip("abcd", case["parts"])])
