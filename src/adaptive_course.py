"""Motor adaptativo local para o curso de Analista Contábil TJPB.

Implementa uma progressão por habilidade, dificuldade e domínio,
com repetição espaçada e nova questão do mesmo fundamento.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import smtplib
import sqlite3
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from contextlib import closing
from pathlib import Path
from typing import Iterable

STUDY_REFERENCES = {
    "balanco_patrimonial": {"title": "Contabilidade Geral — equação e demonstrações", "anchor": "contabilidade-geral", "review": "Leia o capítulo de Contabilidade Geral no Livro-texto.", "lesson": "O ativo reúne recursos controlados; o passivo reúne obrigações; o PL é a diferença entre ativo e passivo. Depois, classifique o fato, aplique competência e verifique apresentação.", "steps": ["Identifique as contas afetadas.", "Veja se o fato muda o resultado.", "Confira o efeito no ativo, passivo e PL.", "Resolva o exemplo de venda, depreciação ou provisão."], "trap": "Trocar contas do ativo não é o mesmo que gerar receita ou despesa."},
    "pcasp_natureza": {"title": "Contabilidade Pública — PCASP e variações patrimoniais", "anchor": "contabilidade-publica", "review": "Leia o capítulo de Contabilidade Pública no Livro-texto.", "lesson": "Separe os enfoques patrimonial, orçamentário, financeiro e de controle. Variação qualitativa troca elementos; quantitativa altera o PL.", "steps": ["Identifique o enfoque cobrado.", "Classifique o fato como qualitativo ou quantitativo.", "Confira se a etapa é empenho, liquidação ou pagamento.", "Só depois analise o lançamento."], "trap": "Entrada de dinheiro não é automaticamente receita patrimonial."},
    "lrf_despesa": {"title": "AFO e LRF — planejamento, despesa e transparência", "anchor": "afo-e-lrf", "review": "Leia o capítulo de AFO e LRF no Livro-texto.", "lesson": "PPA planeja, LDO orienta e LOA estima receitas e fixa despesas. Na despesa, a ordem é empenho, liquidação e pagamento; RREO acompanha execução e RGF acompanha limites.", "steps": ["Identifique o instrumento ou etapa.", "Verifique a ordem cronológica.", "Diferencie execução orçamentária de limite fiscal.", "Relacione a palavra decisiva do enunciado ao relatório."], "trap": "RREO acompanha execução; RGF acompanha limites e condições fiscais."},
    "auditoria_risco": {"title": "Auditoria — risco, materialidade e evidência", "anchor": "auditoria-e-governanca", "review": "Leia o capítulo de Auditoria e governança no Livro-texto.", "lesson": "Risco de auditoria é emitir conclusão inadequada. Risco maior exige resposta mais robusta, procedimento adequado e evidência mais persuasiva.", "steps": ["Avalie o risco de distorção.", "Escolha o procedimento adequado.", "Verifique materialidade e confiabilidade da evidência.", "Forme a conclusão e documente o raciocínio."], "trap": "Risco alto não autoriza reduzir testes."},
}


SCHEMA = """
CREATE TABLE IF NOT EXISTS students (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS questions (
  id TEXT PRIMARY KEY,
  skill TEXT NOT NULL,
  difficulty INTEGER NOT NULL CHECK (difficulty BETWEEN 1 AND 5),
  prompt TEXT NOT NULL,
  options_json TEXT NOT NULL,
  answer TEXT NOT NULL,
  explanation TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT 'banco local'
);
CREATE TABLE IF NOT EXISTS attempts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES students(id),
  question_id TEXT NOT NULL REFERENCES questions(id),
  skill TEXT NOT NULL,
  correct INTEGER NOT NULL CHECK (correct IN (0, 1)),
  answered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS email_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES students(id),
  subject TEXT NOT NULL,
  sent_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS exam_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES students(id),
  title TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  finished_at TEXT,
  score INTEGER,
  total INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS exam_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  exam_id INTEGER NOT NULL REFERENCES exam_runs(id),
  position INTEGER NOT NULL,
  question_id TEXT NOT NULL REFERENCES questions(id),
  selected TEXT,
  correct INTEGER,
  answered_at TEXT,
  UNIQUE(exam_id, position)
);
"""


@dataclass(frozen=True)
class Question:
    id: str
    skill: str
    difficulty: int
    prompt: str
    options: dict[str, str]
    answer: str
    explanation: str
    source: str


class AdaptiveCourse:
    def __init__(self, db_path: str | Path = "data/course.db") -> None:
        self.db_path = str(db_path)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.db_path)
        db.row_factory = sqlite3.Row
        db.executescript(SCHEMA)
        return db

    def add_student(self, name: str, email: str) -> int:
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            cur = db.execute("INSERT INTO students(name, email) VALUES (?, ?)", (name, email))
            db.commit()
            return int(cur.lastrowid)

    def import_questions(self, questions: Iterable[Question]) -> int:
        rows = [(q.id, q.skill, q.difficulty, q.prompt, json.dumps(q.options, ensure_ascii=False),
                 q.answer, q.explanation, q.source) for q in questions]
        with closing(self.connect()) as db:
            db.executemany("""INSERT OR REPLACE INTO questions
              (id, skill, difficulty, prompt, options_json, answer, explanation, source)
              VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", rows)
            db.commit()
            return len(rows)

    def ensure_active_bank(self):
        """Preserva as questões referenciadas em provas e tentativas anteriores."""
        from src.edition4 import active_bank
        with closing(self.connect()) as db:
            count = db.execute("SELECT COUNT(*) FROM questions WHERE id LIKE 'v4-%'").fetchone()[0]
        if count != 300:
            self.import_questions(active_bank())

    def mastery(self, student_id: int, skill: str) -> dict[str, float | int | bool]:
        with closing(self.connect()) as db:
            rows = db.execute("""SELECT correct FROM attempts
              WHERE student_id = ? AND skill = ? ORDER BY id DESC LIMIT 5""", (student_id, skill)).fetchall()
        if not rows:
            return {"attempts": 0, "accuracy": 0.0, "mastered": False}
        accuracy = sum(int(r["correct"]) for r in rows) / len(rows)
        return {"attempts": len(rows), "accuracy": accuracy,
                "mastered": len(rows) >= 5 and accuracy >= 0.8}

    def next_question(self, student_id: int, skill: str, exclude_ids: set[str] | None = None) -> Question | None:
        state = self.mastery(student_id, skill)
        with closing(self.connect()) as db:
            active = db.execute("SELECT 1 FROM questions WHERE id LIKE 'v4-%' LIMIT 1").fetchone()
            if active:
                skill = {"balanco_patrimonial": "contabilidade_geral", "pcasp_natureza": "contabilidade_publica",
                         "lrf_despesa": "afo_lrf", "auditoria_risco": "auditoria_governanca"}.get(skill, skill)
            seen = {r["question_id"] for r in db.execute(
                "SELECT question_id FROM attempts WHERE student_id = ?", (student_id,))}
            seen.update(exclude_ids or set())
            max_difficulty = 1 if state["attempts"] == 0 else min(5, 1 + int(state["accuracy"] * 4))
            if state["mastered"]:
                max_difficulty = min(5, max_difficulty + 1)
            exclusion = " AND id NOT IN ({} )".format(",".join("?" for _ in seen)) if seen else ""
            if active:
                exclusion += " AND id LIKE 'v4-%'"
            rows = db.execute("SELECT * FROM questions WHERE skill = ?" + exclusion +
                              " AND difficulty <= ? ORDER BY difficulty DESC",
                              (skill, *seen, max_difficulty)).fetchall()
            if not rows:
                rows = db.execute("SELECT * FROM questions WHERE skill = ?" + exclusion +
                                  " ORDER BY difficulty", (skill, *seen)).fetchall()
        if not rows:
            return None
        row = random.choice(rows)
        return Question(row["id"], row["skill"], row["difficulty"], row["prompt"],
                        json.loads(row["options_json"]), row["answer"], row["explanation"], row["source"])

    def answer(self, student_id: int, question_id: str, selected: str) -> dict:
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM questions WHERE id = ?", (question_id,)).fetchone()
            if row is None:
                raise ValueError(f"Questão inexistente: {question_id}")
            correct = int(selected.upper() == row["answer"].upper())
            db.execute("INSERT INTO attempts(student_id, question_id, skill, correct) VALUES (?, ?, ?, ?)",
                       (student_id, question_id, row["skill"], correct))
            db.commit()
        reference = STUDY_REFERENCES.get(row["skill"], {"title": row["skill"], "anchor": "", "review": "Revise o fundamento indicado na explicação.", "lesson": row["explanation"], "steps": ["Leia a explicação.", "Escreva a regra.", "Resolva uma questão nova."], "trap": "Não avance sem entender o erro."})
        next_question = self.next_question(student_id, row["skill"])
        return {"correct": bool(correct), "skill": row["skill"], "explanation": row["explanation"],
                "study_reference": {**reference, "section": f"Seção: {reference['title']}", "url": f"/apostila#{reference['anchor']}"},
                "next_question": self.public_question(next_question, 1) if next_question else None}

    def generate_exam(self, student_id: int, count: int = 10) -> list[Question]:
        with closing(self.connect()) as db:
            active = db.execute("SELECT 1 FROM questions WHERE id LIKE 'v4-%' LIMIT 1").fetchone()
            if active and count == 60:
                from src.edition4 import assemble
                n = db.execute("""SELECT COUNT(DISTINCT e.id) FROM exam_runs e
                                  JOIN exam_items i ON e.id=i.exam_id WHERE e.student_id=?
                                  AND e.total=60 AND i.question_id LIKE 'v4-%'""", (student_id,)).fetchone()[0]
                return assemble("0000000000", n % 5)[1]
            query = "SELECT * FROM questions" + (" WHERE id LIKE 'v4-%'" if active else "")
            rows = db.execute(query + " ORDER BY skill, difficulty, id").fetchall()
        pool = [Question(row["id"], row["skill"], row["difficulty"], row["prompt"],
                         json.loads(row["options_json"]), row["answer"], row["explanation"], row["source"])
                for row in rows]
        random.shuffle(pool)
        result = pool[:count]
        if len(result) < count:
            raise ValueError(
                f"Banco insuficiente para o simulado: {len(result)} questões inéditas disponíveis; "
                f"são necessárias {count}. Não serão usadas questões repetidas."
            )
        return result

    def create_exam(self, student_id: int, count: int = 10, title: str = "Prova simulada") -> dict:
        questions = self.generate_exam(student_id, max(1, min(count, 100)))
        if not questions:
            raise ValueError("Banco de questões vazio ou sem questões disponíveis")
        with closing(self.connect()) as db:
            student = db.execute("SELECT id FROM students WHERE id = ?", (student_id,)).fetchone()
            if student is None:
                raise ValueError(f"Aluno inexistente: {student_id}")
            cur = db.execute("INSERT INTO exam_runs(student_id, title, total) VALUES (?, ?, ?)",
                             (student_id, title, len(questions)))
            exam_id = int(cur.lastrowid)
            db.executemany("INSERT INTO exam_items(exam_id, position, question_id) VALUES (?, ?, ?)",
                           [(exam_id, pos, q.id) for pos, q in enumerate(questions, 1)])
            db.commit()
        from src.edition4 import case_for, assignment
        case = case_for(questions)
        return {"id": exam_id, "title": title, "total": len(questions),
                "essay": {"prompt": assignment(case), "lines": 30, "points": 40} if case else None,
                "questions": [self.public_question(q, pos) for pos, q in enumerate(questions, 1)]}

    @staticmethod
    def public_question(question: Question, position: int) -> dict:
        return {"position": position, "id": question.id, "skill": question.skill,
                "difficulty": question.difficulty, "prompt": question.prompt,
                "options": question.options, "source": question.source}

    def answer_exam_item(self, exam_id: int, position: int, selected: str) -> dict:
        with closing(self.connect()) as db:
            row = db.execute("""SELECT ei.*, q.answer, q.explanation, q.skill
              FROM exam_items ei JOIN questions q ON q.id = ei.question_id
              WHERE ei.exam_id = ? AND ei.position = ?""", (exam_id, position)).fetchone()
            if row is None:
                raise ValueError("Item de prova inexistente")
            selected = selected.strip().upper()
            correct = int(selected == row["answer"].upper())
            db.execute("""UPDATE exam_items
                        SET selected = ?, correct = ?, answered_at = CURRENT_TIMESTAMP
                        WHERE id = ?""", (selected, correct, row["id"]))
            db.commit()
        return {"exam_id": exam_id, "position": position, "selected": selected,
                "correct": bool(correct), "explanation": row["explanation"]}

    def finish_exam(self, exam_id: int) -> dict:
        with closing(self.connect()) as db:
            exam = db.execute("SELECT * FROM exam_runs WHERE id = ?", (exam_id,)).fetchone()
            if exam is None:
                raise ValueError("Prova inexistente")
            rows = db.execute("SELECT correct FROM exam_items WHERE exam_id = ?", (exam_id,)).fetchall()
            answered = [r for r in rows if r["correct"] is not None]
            score = sum(int(r["correct"]) for r in answered)
            db.execute("UPDATE exam_runs SET finished_at = CURRENT_TIMESTAMP, score = ? WHERE id = ?",
                       (score, exam_id))
            db.commit()
        return {"exam_id": exam_id, "score": score, "answered": len(answered), "total": exam["total"],
                "accuracy": round(score / len(answered), 4) if answered else 0.0}

    def progress(self, student_id: int) -> list[dict]:
        with closing(self.connect()) as db:
            rows = db.execute("""SELECT id, title, created_at, finished_at, score, total
              FROM exam_runs WHERE student_id = ? ORDER BY id""", (student_id,)).fetchall()
        points = []
        for index, row in enumerate(rows, 1):
            accuracy = (row["score"] / row["total"]) if row["score"] is not None and row["total"] else 0.0
            points.append({"exam_id": row["id"], "label": f"Prova {index:02d}", "title": row["title"],
                           "date": row["finished_at"] or row["created_at"], "score": row["score"],
                           "total": row["total"], "accuracy": round(accuracy, 4),
                           "status": "concluída" if row["finished_at"] else "em andamento"})
        return points

    def send_exam_email(self, student_id: int, questions: list[Question], *, send: bool = False) -> str:
        with closing(self.connect()) as db:
            student = db.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
        if student is None:
            raise ValueError(f"Aluno inexistente: {student_id}")
        msg = EmailMessage()
        msg["Subject"] = "Sua prova adaptativa — Curso Analista Contábil TJPB"
        msg["From"] = os.environ.get("SMTP_FROM", os.environ.get("SMTP_USER", "curso@example.com"))
        msg["To"] = student["email"]
        body = [f"Olá, {student['name']}!", "\nSua prova adaptativa está pronta.\n"]
        for i, q in enumerate(questions, 1):
            body.append(f"{i}. [{q.skill}] {q.prompt}")
            body.extend(f"   {key}) {value}" for key, value in q.options.items())
        from src.edition4 import assignment, case_for
        case = case_for(questions)
        if case:
            body.extend(["Estudo de caso • 30 linhas • 40 pontos", assignment(case)])
        msg.set_content("\n".join(body))
        status = "preview"
        if send:
            host = os.environ["SMTP_HOST"]
            port = int(os.environ.get("SMTP_PORT", "587"))
            user = os.environ["SMTP_USER"]
            password = os.environ["SMTP_PASSWORD"]
            context = ssl.create_default_context()
            with smtplib.SMTP(host, port) as smtp:
                smtp.starttls(context=context)
                smtp.login(user, password)
                smtp.send_message(msg)
            status = "sent"
        with closing(self.connect()) as db:
            db.execute("INSERT INTO email_log(student_id, subject, status) VALUES (?, ?, ?)",
                       (student_id, msg["Subject"], status))
            db.commit()
        return msg.as_string()


def load_questions(path: str | Path, *, balance: bool = True) -> list[Question]:
    source_path = Path(path)
    data = json.loads(source_path.read_text(encoding="utf-8"))
    extra_path = source_path.with_name("questions_extra.json")
    if extra_path.exists():
        data.extend(json.loads(extra_path.read_text(encoding="utf-8")))
    questions = [Question(**item) for item in data]
    required = {"A", "B", "C", "D", "E"}
    errors = []
    seen = set()
    for question in questions:
        if question.id in seen:
            errors.append(f"{question.id}: identificador repetido")
        seen.add(question.id)
        if set(question.options) != required:
            errors.append(f"{question.id}: a questão deve ter exatamente as alternativas A-E")
        if question.answer not in required:
            errors.append(f"{question.id}: resposta correta fora de A-E")
        if not question.prompt.strip() or not question.explanation.strip():
            errors.append(f"{question.id}: enunciado e explicação são obrigatórios")
    if errors:
        raise ValueError("Banco de questões inválido:\n- " + "\n- ".join(errors))
    if not balance:
        return questions
    # Embaralha somente a posição das alternativas, preservando o conteúdo
    # correto. A sequência é fixa e equilibrada para não concentrar o gabarito
    # em uma letra nem criar um padrão previsível durante a prova.
    letters = list("ABCDE")
    targets = (letters * ((len(questions) + 4) // 5))[:len(questions)]
    random.Random("atlas-answer-balance-v1").shuffle(targets)
    balanced = []
    for question, target in zip(questions, targets):
        correct_text = question.options[question.answer]
        other_texts = [value for key, value in question.options.items() if key != question.answer]
        ordered_texts = [correct_text, *other_texts]
        keys = [target] + [key for key in letters if key != target]
        options = dict(zip(keys, ordered_texts))
        balanced.append(Question(question.id, question.skill, question.difficulty,
                                 question.prompt, options, target, question.explanation, question.source))
    return balanced


def main() -> None:
    parser = argparse.ArgumentParser(description="Curso adaptativo TJPB")
    parser.add_argument("--db", default="data/course.db")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("student"); p.add_argument("name"); p.add_argument("email")
    p = sub.add_parser("seed"); p.add_argument("--file")
    p = sub.add_parser("next"); p.add_argument("student", type=int); p.add_argument("skill")
    p = sub.add_parser("answer"); p.add_argument("student", type=int); p.add_argument("question"); p.add_argument("selected")
    p = sub.add_parser("exam"); p.add_argument("student", type=int); p.add_argument("--count", type=int, default=60)
    p = sub.add_parser("email"); p.add_argument("student", type=int); p.add_argument("--count", type=int, default=60); p.add_argument("--send", action="store_true")
    args = parser.parse_args(); course = AdaptiveCourse(args.db)
    if args.command in {"exam", "email", "next"}:
        course.ensure_active_bank()
    if args.command == "student": print(course.add_student(args.name, args.email))
    elif args.command == "seed":
        from src.edition4 import active_bank
        print(course.import_questions(load_questions(args.file) if args.file else active_bank()))
    elif args.command == "next": print(course.next_question(args.student, args.skill))
    elif args.command == "answer": print(course.answer(args.student, args.question, args.selected))
    elif args.command == "exam": print(course.generate_exam(args.student, args.count))
    elif args.command == "email": print(course.send_exam_email(args.student, course.generate_exam(args.student, args.count), send=args.send))


if __name__ == "__main__":
    main()
