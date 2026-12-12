import tempfile
import unittest
from pathlib import Path

from src.adaptive_course import AdaptiveCourse, load_questions


class AdaptiveCourseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.course = AdaptiveCourse(Path(self.tmp.name) / "course.db")
        self.student = self.course.add_student("Ana", "ana@example.com")
        self.course.import_questions(load_questions("data/questions.json"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_starts_at_foundation_and_never_repeats_question(self):
        first = self.course.next_question(self.student, "balanco_patrimonial")
        self.assertIsNotNone(first)
        self.course.answer(self.student, first.id, "B")
        second = self.course.next_question(self.student, "balanco_patrimonial")
        self.assertIsNotNone(second)
        self.assertNotEqual(first.id, second.id)

    def test_mastery_after_five_recent_correct_answers(self):
        for q in load_questions("data/questions.json"):
            if q.skill == "balanco_patrimonial":
                self.course.answer(self.student, q.id, q.answer)
        state = self.course.mastery(self.student, "balanco_patrimonial")
        self.assertTrue(state["mastered"])
        self.assertAlmostEqual(state["accuracy"], 1.0)

    def test_email_preview_does_not_require_smtp(self):
        q = self.course.next_question(self.student, "lrf_despesa")
        message = self.course.send_exam_email(self.student, [q], send=False)
        self.assertIn("Sua prova adaptativa", message)
        self.assertIn("ana@example.com", message)

    def test_exam_has_no_duplicate_questions(self):
        exam = self.course.generate_exam(self.student, 4)
        self.assertEqual(len(exam), len({q.id for q in exam}))


if __name__ == "__main__":
    unittest.main()
