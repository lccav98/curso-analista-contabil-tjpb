import unittest

from src.ocr_pipeline import _parse_answers, _protocol


class OCRPipelineTests(unittest.TestCase):
    def test_reads_atlas_protocol_and_answers(self):
        text = "[PROTOCOLO: ATLAS-TJPB-E12-X9] QUESTAO 01: B QUESTAO 2 - D"
        self.assertEqual(_protocol(text, ""), "ATLAS-TJPB-E12-X9")
        self.assertEqual(_parse_answers(text), {"01": "B", "02": "D"})

    def test_unknown_scan_does_not_claim_high_confidence(self):
        self.assertEqual(_parse_answers("imagem sem marcas"), {})


if __name__ == "__main__":
    unittest.main()
