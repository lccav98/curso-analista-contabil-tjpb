import io
import re
import unittest
from collections import Counter
from unittest.mock import Mock

from src.exam_bank import replay_exam
from src.web_app import Handler


class PrintedCaseTests(unittest.TestCase):
    def test_case_has_own_30_lines_after_unchanged_objective_section(self):
        handler = object.__new__(Handler)
        handler.headers = {"Cookie": "atlas_series=ABCDEF1234:1"}
        handler.wfile = io.BytesIO()
        handler.send_response = Mock()
        handler.send_header = Mock()
        handler.end_headers = Mock()

        handler._print_page()

        handler.send_response.assert_called_once_with(200)
        body = handler.wfile.getvalue().decode()
        objective, case = body.split("<section class='case-page'")
        self.assertEqual(objective.count("class='question'"), 60)
        self.assertEqual(objective.count("class='answer-row'"), 60)
        self.assertEqual(re.findall(r"<li><b>([A-E])\)</b>", objective), list("ABCDE") * 60)
        protocol = re.search(r"ATLAS-TJPB-V3-[A-F0-9]+-\d+-[A-F0-9]+", objective)[0]
        _, exam = replay_exam(protocol)
        self.assertEqual(Counter(q.answer for q in exam), dict.fromkeys("ABCDE", 12))
        self.assertIn(protocol, case)
        self.assertIn("40 pontos · até 30 linhas", case)
        self.assertEqual(re.findall(r"class='case-line'><span>(\d+)", case),
                         [f"{n:02d}" for n in range(1, 31)])
        self.assertNotIn("R$ 112.000", case)
