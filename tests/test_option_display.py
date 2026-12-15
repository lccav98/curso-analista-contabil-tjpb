import io
import re
import tempfile
import unittest
from email import policy
from email.parser import Parser
from pathlib import Path
from unittest.mock import Mock, patch

from src.adaptive_course import AdaptiveCourse, load_questions
from src.web_app import Handler


LETTERS = list("ABCDE")
BANK = Path(__file__).resolve().parents[1] / "data" / "questions.json"


class OptionDisplayTests(unittest.TestCase):
    def test_print_displays_all_options_in_letter_order(self):
        questions = load_questions(BANK)
        self.assertTrue(any(question.answer != "A" for question in questions))
        handler = object.__new__(Handler)
        handler.wfile = io.BytesIO()
        handler.send_response = Mock()
        handler.send_header = Mock()
        handler.end_headers = Mock()

        handler._print_page()

        handler.send_response.assert_called_once_with(200)
        page = handler.wfile.getvalue().decode()
        articles = re.findall(r"<article class='question'>(.*?)</article>", page)
        self.assertEqual(len(articles), len(questions))
        for question, article in zip(questions, articles):
            with self.subTest(question=question.id):
                self.assertEqual(re.findall(r"<li><b>([A-E])\)</b>", article), LETTERS)

    def test_email_preview_sorts_options_without_changing_answer_or_sending(self):
        questions = load_questions(BANK)
        original = next(question for question in questions if question.answer == "C")
        with tempfile.TemporaryDirectory() as temp:
            course = AdaptiveCourse(Path(temp) / "course.db")
            student = course.add_student("Aluno Teste", "aluno@example.invalid")
            course.import_questions([original])
            question, = course.generate_exam(student, 1)
            with patch("src.adaptive_course.smtplib.SMTP") as smtp:
                raw = course.send_exam_email(student, [question], send=False)
                smtp.assert_not_called()

        message = Parser(policy=policy.default).parsestr(raw)
        options = re.findall(r"^   ([A-E])\) (.*)$", message.get_content(), re.MULTILINE)
        self.assertEqual(options, [(letter, original.options[letter]) for letter in LETTERS])
        self.assertEqual(question.answer, "C")
        self.assertEqual(question.options, original.options)
