"""Motor adaptativo local para o curso de Analista Contábil TJPB.

Implementa uma progressão inspirada no Kumon: habilidade -> dificuldade -> domínio,
com repetição espaçada e nova questão do mesmo fundamento, nunca a mesma questão.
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
            seen = {r["question_id"] for r in db.execute(
                "SELECT question_id FROM attempts WHERE student_id = ?", (student_id,))}
            seen.update(exclude_ids or set())
            max_difficulty = 1 if state["attempts"] == 0 else min(5, 1 + int(state["accuracy"] * 4))
            if state["mastered"]:
                max_difficulty = min(5, max_difficulty + 1)
            exclusion = " AND id NOT IN ({} )".format(",".join("?" for _ in seen)) if seen else ""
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
        return {"correct": bool(correct), "skill": row["skill"], "explanation": row["explanation"],
                "next_question": self.next_question(student_id, row["skill"])}

    def generate_exam(self, student_id: int, count: int = 10) -> list[Question]:
        with closing(self.connect()) as db:
            skills = [r["skill"] for r in db.execute("SELECT DISTINCT skill FROM questions").fetchall()]
        result: list[Question] = []
        for skill in skills:
            if len(result) >= count:
                break
            q = self.next_question(student_id, skill, {item.id for item in result})
            if q:
                result.append(q)
        while len(result) < count:
            for skill in skills:
                q = self.next_question(student_id, skill, {item.id for item in result})
                if q:
                    result.append(q)
                if len(result) >= count:
                    break
            else:
                break
        return result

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


def load_questions(path: str | Path) -> list[Question]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [Question(**item) for item in data]


def main() -> None:
    parser = argparse.ArgumentParser(description="Curso adaptativo TJPB")
    parser.add_argument("--db", default="data/course.db")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("student"); p.add_argument("name"); p.add_argument("email")
    p = sub.add_parser("seed"); p.add_argument("--file", default="data/questions.json")
    p = sub.add_parser("next"); p.add_argument("student", type=int); p.add_argument("skill")
    p = sub.add_parser("answer"); p.add_argument("student", type=int); p.add_argument("question"); p.add_argument("selected")
    p = sub.add_parser("exam"); p.add_argument("student", type=int); p.add_argument("--count", type=int, default=10)
    p = sub.add_parser("email"); p.add_argument("student", type=int); p.add_argument("--count", type=int, default=10); p.add_argument("--send", action="store_true")
    args = parser.parse_args(); course = AdaptiveCourse(args.db)
    if args.command == "student": print(course.add_student(args.name, args.email))
    elif args.command == "seed": print(course.import_questions(load_questions(args.file)))
    elif args.command == "next": print(course.next_question(args.student, args.skill))
    elif args.command == "answer": print(course.answer(args.student, args.question, args.selected))
    elif args.command == "exam": print(course.generate_exam(args.student, args.count))
    elif args.command == "email": print(course.send_exam_email(args.student, course.generate_exam(args.student, args.count), send=args.send))


if __name__ == "__main__":
    main()
