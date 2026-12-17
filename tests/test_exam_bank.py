import collections
import unittest

from src.exam_bank import QUOTAS, load_bank, make_exam, next_series, replay_exam
from src.web_app import preview, review_options


class ExamBankTests(unittest.TestCase):
    def test_bank_integrity(self):
        bank = load_bank()
        self.assertEqual(len(bank), 300)
        self.assertEqual(len({q.prompt for q in bank}), len(bank))
        self.assertTrue(all(q.explanation and q.source for q in bank))

    def test_rotation_covers_each_subject_before_repeating(self):
        bank = load_bank()
        sizes = collections.Counter(q.skill for q in bank)
        seen = collections.defaultdict(set)
        for number in range(30):
            _, exam = make_exam("ABCDEF1234", number)
            self.assertEqual(len({q.id for q in exam}), 60)
            self.assertEqual(collections.Counter(q.skill for q in exam), QUOTAS)
            self.assertEqual(collections.Counter(q.answer for q in exam), dict.fromkeys("ABCDE", 12))
            for skill, count in QUOTAS.items():
                current = {q.id for q in exam if q.skill == skill}
                if len(seen[skill]) < sizes[skill]:
                    remaining = sizes[skill] - len(seen[skill])
                    self.assertEqual(len(current - seen[skill]), min(count, remaining))
                seen[skill].update(current)

    def test_replay_and_preview(self):
        code, exam = make_exam("ABCDEF1234", 17)
        self.assertEqual(replay_exam(code), (code, exam))
        with self.assertRaises(ValueError):
            replay_exam(code[:-1] + ("0" if code[-1] != "0" else "1"))
        review = review_options()
        result = preview({"version": "v3", "protocol": code,
                          "marks": "".join(q.answer for q in exam), "confirmed": True,
                          "expires": review["expires"], "ticket": review["ticket"]})
        self.assertEqual(result["score"], 60)
        self.assertEqual(result["mistakes"], [])

    def test_series_cookie(self):
        seed, number, cookie = next_series("")
        self.assertEqual(number, 0)
        self.assertEqual(next_series(cookie), (seed, 1, seed + ":2"))
        self.assertEqual(next_series("invalid")[1], 0)


if __name__ == "__main__":
    unittest.main()
