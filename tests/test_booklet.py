import io
import subprocess
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

from src.booklet import read_booklet
from src.ocr_pipeline import process_scan
from src.web_app import _editions, preview, review_options, printed_exam
from collections import Counter


def fixture():
    # Cinco rótulos intactos, círculos e risco no texto da alternativa descartada.
    image = Image.new("L", (1400, 2000), 255)
    draw = ImageDraw.Draw(image)
    for number, marks in enumerate(("C", "AE", "", "D")):
        for i, letter in enumerate("ABCDE"):
            y = 100 + 300 * number + 42 * i
            draw.text((45, y), letter + ") texto", fill=0, anchor="lm", font_size=21, stroke_width=1)
            if letter in marks:
                draw.ellipse((33, y-18, 72, y+19), outline=175 if number==3 else 0, width=4)
            if i == 1:
                draw.line((76, y, 114, y), fill=0, width=3)
    return image


class BookletTests(unittest.TestCase):
    def test_protocol_replays_question_and_option_order(self):
        bank = _editions()["original"]
        expected = {q.id: q.options[q.answer] for q in bank}
        expected["cp-02"] = "Arrecadação"
        previous = None
        for i in range(100):
            with patch("src.web_app.secrets.token_hex", return_value=f"{i:010x}"):
                code, qs = printed_exam(bank)
            self.assertEqual(printed_exam(bank, code.lower()), (code, qs))
            self.assertEqual(len(set(q.id for q in qs)), 60)
            self.assertEqual(Counter(q.skill for q in qs[:20]),
                             {"portugues": 10, "raciocinio_logico": 5, "informatica_lgpd": 5})
            self.assertEqual({q.id:q.options[q.answer] for q in qs}, expected)
            self.assertTrue(all(list(q.options) == list("ABCDE") for q in qs))
            key = "".join(q.answer for q in qs)
            self.assertEqual(Counter(key), Counter("ABCDE"*12))
            self.assertNotRegex(key, r"(.)\1\1")
            if previous:
                self.assertNotEqual([q.id for q in previous], [q.id for q in qs])
                self.assertNotEqual("".join(q.answer for q in previous), key)
            previous = qs

    def test_preview_requires_correct_protocol(self):
        code, qs = printed_exam(_editions()["original"])
        payload = dict(review_options(), version="v2", confirmed=True,
                       marks="".join(q.answer for q in qs))
        for invalid in ("", code[:-1], code[:-1] + ("0" if code[-1] != "0" else "1")):
            with self.assertRaises(ValueError):
                preview(dict(payload, protocol=invalid))
        result = preview(dict(payload, protocol=code))
        self.assertEqual((result["score"], result["total"]), (60, 60))

    def test_pixels(self):
        self.assertEqual(read_booklet(fixture()), ["C", "?", "", "?"])

    @patch.dict("os.environ", {"OCR_SERVICE_URL": ""})
    @patch("src.ocr_pipeline.subprocess.run", side_effect=subprocess.TimeoutExpired("pdftoppm", 65))
    def test_timeout_is_not_a_blank_scan(self, run):
        r = process_scan(b"%PDF-bad", "scan.pdf")
        self.assertIn("conversão", r["message"])
        self.assertTrue(r["errors"])
        self.assertNotIn("score", r)

    @patch.dict("os.environ", {"OCR_SERVICE_URL": ""})
    @patch("src.ocr_pipeline._tesseract_tsv", return_value="")
    def test_partial_is_not_numbered_by_guess(self, tsv):
        stream = io.BytesIO()
        fixture().save(stream, format="PNG")
        r = process_scan(stream.getvalue(), "scan.png")
        self.assertEqual(r["answers"], {})
        self.assertEqual(len(r["missing_answers"]), 60)

    def test_confirmed_version(self):
        editions = _editions()
        self.assertNotEqual(editions["original"][0].answer, editions["balanced"][0].answer)
        for name, qs in editions.items():
            request = dict(review_options(), version=name, marks="".join(q.answer for q in qs))
            with self.assertRaises(ValueError):
                preview(request)
            result = preview(dict(request, confirmed=True))
            self.assertEqual(result["score"], result["total"])
            self.assertEqual(result["excluded"], [47])
            with self.assertRaises(ValueError):
                preview(dict(request, confirmed=True, marks="A"*59))
            with self.assertRaises(ValueError):
                preview(dict(request, confirmed=True, ticket="invalid"))
