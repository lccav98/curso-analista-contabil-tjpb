import collections
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import edition4 as v4
from src import exam_print as paper
from src.adaptive_course import AdaptiveCourse, load_questions
from src.ocr_pipeline import process_scan
from src.web_app import preview, review_options


class Edition4Tests(unittest.TestCase):
    def test_five_full_forms_then_new_order(self):
        ids, stems, titles = set(), set(), set()
        bank = {q.id: q for group in v4.content()[0].values() for q in group}
        for n in range(5):
            code, qs, case = exam = v4.assemble("A123B456CD", n)
            self.assertEqual(v4.replay(code), exam)
            self.assertEqual(collections.Counter(q.skill for q in qs), v4.QUOTAS)
            self.assertEqual(collections.Counter(q.answer for q in qs), dict.fromkeys("ABCDE", 12))
            self.assertIsNone(re.search(r"(.)\1\1", "".join(q.answer for q in qs)))
            self.assertEqual([q.skill for q in qs], [k for k,n in v4.QUOTAS.items() for _ in range(n)])
            for q in qs:
                self.assertEqual(q.options[q.answer], bank[q.id].options["A"])
                self.assertEqual(set(q.options.values()), set(bank[q.id].options.values()))
                ids.add(q.id)
                stems.add(v4.normalized(q.prompt))
            titles.add(case["title"])
            self.assertEqual(len(case["parts"]), 4)
            for key in (True, False):
                sheets = paper.pages(*exam, key=key)
                doc = paper.pdf_bytes(sheets)
                self.assertTrue(doc.startswith(b"%PDF-1.4"))
                if not key:
                    self.assertEqual(sum(op == "circle" for op,*_ in sheets[-1].ops), 300)
                    self.assertEqual(sum(op == "text" and x == 36 and t[0].isdigit()
                                         for op,x,y,c,t in sheets[-2].ops), 30)
                    self.assertNotIn(case["parts"][0][1], paper.webpage(*exam).decode())
                for p in sheets:
                    for op, x, y, c, args in p.ops:
                        self.assertTrue(0 < y < 820)
            with self.assertRaises(ValueError):
                v4.replay(code[:-1]+("A" if code[-1] != "A" else "B"))
        self.assertEqual((len(ids), len(stems), len(titles)), (300, 300, 5))

    def test_discursive_shortcut_and_printable_file(self):
        from src.web_app import Handler
        from unittest.mock import Mock
        from io import BytesIO

        handler = object.__new__(Handler)
        handler.headers = {"Cookie": "atlas_v4=12345ABCDE:2"}
        handler.wfile = BytesIO()
        handler.send_response = Mock()
        handler.send_header = Mock()
        handler.end_headers = Mock()
        code, qs, case = v4.assemble("12345ABCDE", 1)
        handler._print_v4("/discursiva", {})
        handler.send_header.assert_any_call("Location", f"/prova?protocolo={code}#caso")
        handler._print_v4("/discursiva.pdf", {"protocolo": [code]})
        self.assertEqual(handler.wfile.getvalue(), paper.pdf_bytes(paper.pages(code, qs, case)[-3:-1]))
        page = paper.webpage(code, qs, case).decode()
        self.assertIn(f'href="/discursiva.pdf?protocolo={code}"', page)
        self.assertIn('id="caso"', page)

    def test_protocol_result(self):
        code, qs, case = v4.assemble("A123B456CD", 19)
        data = dict(review_options(), version="v4", protocol=code, confirmed=True,
                    marks="".join(q.answer for q in qs))
        self.assertEqual(preview(data)["score"], 60)
        data["marks"] = "-" + data["marks"][1:]
        result = preview(data)
        self.assertEqual(result["score"], 59)
        self.assertEqual(result["mistakes"][0]["explanation"], qs[0].explanation)

    def test_mixed_database_preserves_previous_attempts(self):
        with tempfile.TemporaryDirectory() as folder:
            course = AdaptiveCourse(Path(folder)/"course.db")
            student = course.add_student("Teste", "teste@example.invalid")
            course.import_questions(load_questions("data/questions.json"))
            old = course.create_exam(student, 4)
            course.ensure_active_bank()
            course.ensure_active_bank()
            course.answer_exam_item(old["id"], 1, "A")
            exams = [course.create_exam(student, 60) for _ in range(5)]
            self.assertEqual(len({q["id"] for e in exams for q in e["questions"]}), 300)
            self.assertEqual(len({e["essay"]["prompt"] for e in exams}), 5)
            self.assertTrue(all(q["id"].startswith("v4-") for e in exams for q in e["questions"]))
            self.assertTrue(course.next_question(student, "balanco_patrimonial").id.startswith("v4-"))

    @unittest.skipUnless(shutil.which("pdftoppm"), "requer Poppler")
    @patch("src.ocr_pipeline._specialized_service", return_value=None)
    def test_card(self, _):
        code, qs, _case = v4.assemble("A123B456CD", 0)
        marks = [q.answer for q in qs]
        marks[0], marks[21] = "", "AC"
        data = paper.pdf_bytes([paper.card(code, marks)])
        result = process_scan(data, "cartao.pdf")
        self.assertEqual(result["source"], "card-v4")
        self.assertEqual(result["ambiguous_answers"], ["22"])
        self.assertEqual(result["missing_answers"], ["01"])
        self.assertEqual(result["answers"], {f"{i:02}":x for i,x in enumerate(marks,1) if len(x)==1})
