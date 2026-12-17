import unittest
from unittest.mock import patch

from src.ocr_pipeline import _is_pdf, _parse_answers, _pdf_pages, _protocol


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

    @patch("src.ocr_pipeline.Path.glob")
    @patch("src.ocr_pipeline.subprocess.run")
    def test_pdf_pages_uses_pdftoppm(self, run, glob):
        class FakePage:
            def read_bytes(self):
                return b"png"

        glob.return_value = [FakePage()]
        self.assertEqual(_pdf_pages(b"%PDF-fake"), [b"png"])
        self.assertEqual(run.call_args.args[0][0], "pdftoppm")


if __name__ == "__main__":
    unittest.main()

