import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from src.ocr_pipeline import _is_pdf, _omr_answers, _option_token, _parse_answers, _pdf_pages, _protocol


class OCRPipelineTests(unittest.TestCase):
    def test_reads_atlas_protocol_and_answers(self):
        text = "[PROTOCOLO: ATLAS-TJPB-E12-X9] QUESTAO 01: B QUESTAO 2 - D"
        self.assertEqual(_protocol(text, ""), "ATLAS-TJPB-E12-X9")
        self.assertEqual(_parse_answers(text), {"01": "B", "02": "D"})

    def test_unknown_scan_does_not_claim_high_confidence(self):
        self.assertEqual(_parse_answers("imagem sem marcas"), {})

    def test_detects_pdf_by_name_or_signature(self):
        self.assertTrue(_is_pdf(b"%PDF-1.7", "prova.bin"))
        self.assertTrue(_is_pdf(b"arquivo", "prova.pdf"))
        self.assertFalse(_is_pdf(b"arquivo", "prova.png"))

    def test_protocol_accepts_generated_placeholder(self):
        self.assertEqual(_protocol("ATLAS-TJPB-________________", ""), "ATLAS-TJPB-________________")

    @patch("src.ocr_pipeline.subprocess.run")
    def test_pdf_pages_uses_pdftoppm(self, run):
        with tempfile.TemporaryDirectory() as temp:
            paths = [Path(temp)/f"page-{n}.pgm" for n in (2, 10)]
            for page in paths:
                page.touch()
            self.assertEqual(_pdf_pages(b"%PDF-fake", Path(temp)), paths)
        self.assertIn("-scale-to", run.call_args.args[0])
        self.assertEqual(run.call_args.args[0][0], "pdftoppm")

    @patch("src.ocr_pipeline._mark_score", side_effect=[0.22, 0.08, 0.04, 0.03, 0.03])
    def test_omr_accepts_clear_mark_and_rejects_weak_marks(self, score):
        tsv = """level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext
5\t1\t1\t1\t1\t1\t10\t10\t20\t20\t90\t12.
5\t1\t1\t1\t1\t2\t10\t30\t20\t20\t90\tA)
5\t1\t1\t1\t1\t3\t40\t30\t20\t20\t90\tB)
5\t1\t1\t1\t1\t4\t70\t30\t20\t20\t90\tC)
5\t1\t1\t1\t1\t5\t100\t30\t20\t20\t90\tD)
5\t1\t1\t1\t1\t6\t130\t30\t20\t20\t90\tE)
"""
        answers, ambiguous = _omr_answers(b"P5\n1 1\n255\n\xff", tsv)
        self.assertEqual(answers, {"12": "A"})
        self.assertEqual(ambiguous, [])

    @patch("src.ocr_pipeline._mark_score", side_effect=[0.05, 0.05, 0.04, 0.04, 0.04])
    def test_omr_keeps_tied_marks_out_of_answers(self, score):
        tsv = """level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext
5\t1\t1\t1\t1\t1\t10\t10\t20\t20\t90\t12.
5\t1\t1\t1\t1\t2\t10\t30\t20\t20\t90\tA)
5\t1\t1\t1\t1\t3\t40\t30\t20\t20\t90\tB)
5\t1\t1\t1\t1\t4\t70\t30\t20\t20\t90\tC)
5\t1\t1\t1\t1\t5\t100\t30\t20\t20\t90\tD)
5\t1\t1\t1\t1\t6\t130\t30\t20\t20\t90\tE)
"""
        answers, ambiguous = _omr_answers(b"P5\n1 1\n255\n\xff", tsv)
        self.assertEqual(answers, {})
        self.assertEqual(ambiguous, ["12"])

    def test_omr_accepts_common_ocr_variants(self):
        self.assertEqual(_option_token("A)5"), "A")
        self.assertEqual(_option_token("c]"), "C")
        self.assertEqual(_option_token("D."), "D")
        self.assertEqual(_option_token("texto"), "")


if __name__ == "__main__":
    unittest.main()
