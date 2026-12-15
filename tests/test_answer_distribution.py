import unittest
from collections import Counter

from src.adaptive_course import load_questions


class AnswerDistributionTests(unittest.TestCase):
    def test_full_bank_balances_correct_answer_letters(self):
        questions = load_questions("data/questions.json")
        counts = Counter(question.answer for question in questions)
        self.assertEqual(len(questions), 60)
        self.assertEqual(set(counts), set("ABCDE"))
        self.assertLessEqual(max(counts.values()) - min(counts.values()), 1)


