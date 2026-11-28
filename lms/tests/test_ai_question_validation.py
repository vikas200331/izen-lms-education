# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import json
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from lms.lms.ai.ai_assessment_api import (
	api_get_question_validation_details,
	api_save_ai_settings,
	api_search_question_bank,
	api_teacher_review_question,
	api_validate_questions_async,
)
from lms.lms.ai.question_bank import create_or_update_bank_question
from lms.lms.ai.question_validator import (
	build_validation_system_prompt,
	enqueue_question_validation,
	get_validation_settings,
	run_background_question_validation,
	validate_question_record,
)
from lms.lms.ai.quiz_generator import build_quiz_system_prompt


def _ollama_val_response(payload: dict):
	resp = MagicMock()
	resp.status_code = 200
	resp.json.return_value = {"message": {"content": json.dumps(payload)}}
	return resp


class TestAIQuestionQualityValidation(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")

		if not frappe.db.exists("LMS Course", "test-val-course"):
			c = frappe.new_doc("LMS Course")
			c.title = "Test Val Course"
			c.short_introduction = "Photosynthesis and cellular respiration."
			c.description = "Covers chlorophyll, light reactions, Calvin cycle, and ATP synthesis."
			c.published = 1
			c.append("instructors", {"instructor": "Administrator"})
			c.insert(ignore_permissions=True)
		cls.course = "test-val-course"

		ch = frappe.new_doc("Course Chapter")
		ch.title = "Photosynthesis Chapter"
		ch.course = cls.course
		ch.insert(ignore_permissions=True)
		cls.chapter = ch.name

		lesson = frappe.new_doc("Course Lesson")
		lesson.title = "Chlorophyll and Light Reactions"
		lesson.chapter = cls.chapter
		lesson.course = cls.course
		lesson.body = (
			"Chlorophyll absorbs light energy in chloroplasts to split water molecules and produce ATP and NADPH "
			"during the light-dependent reactions of photosynthesis."
		)
		lesson.insert(ignore_permissions=True)
		cls.lesson = lesson.name

		api_save_ai_settings({
			"enable_ai_question_validation": 1,
			"validation_ai_provider": "Ollama",
			"validation_ollama_model": "",
		})
		frappe.db.commit()

	def setUp(self):
		frappe.set_user("Administrator")
		self._created_questions = []

	def tearDown(self):
		frappe.set_user("Administrator")
		for qn in self._created_questions:
			for v in frappe.get_all("AI Question Validation", filters={"question": qn}, pluck="name"):
				frappe.delete_doc("AI Question Validation", v, force=True)
			if frappe.db.exists("LMS Question", qn):
				frappe.delete_doc("LMS Question", qn, force=True)
		frappe.db.commit()

	def _make_ai_question(self, **overrides):
		q = frappe.new_doc("LMS Question")
		q.question = overrides.get("question", "Which pigment absorbs light energy in chloroplasts during photosynthesis?")
		q.type = overrides.get("type", "Choices")
		q.difficulty = overrides.get("difficulty", "Medium")
		q.marks = overrides.get("marks", 1)
		q.is_ai_generated = 1
		q.validation_status = overrides.get("validation_status", "Pending Validation")
		q.approval_status = overrides.get("approval_status", "Draft")
		q.course = overrides.get("course", self.course)
		q.chapter = overrides.get("chapter", self.chapter)
		q.lesson = overrides.get("lesson", self.lesson)
		q.explanation = overrides.get(
			"explanation",
			"Chlorophyll is the primary pigment in chloroplasts that captures light energy.",
		)
		if q.type == "Choices":
			opts = overrides.get("options", ["Chlorophyll", "Hemoglobin", "Melanin", "Insulin"])
			correct_indices = overrides.get("correct_indices", [1])
			q.multiple = overrides.get("multiple", 0)
			for idx, opt in enumerate(opts, 1):
				setattr(q, f"option_{idx}", opt)
				setattr(q, f"is_correct_{idx}", 1 if idx in correct_indices else 0)
		q.insert(ignore_permissions=True)
		self._created_questions.append(q.name)
		frappe.db.commit()
		return q

	def test_01_separate_validation_prompt_and_default_ollama_or_glm(self):
		"""Secondary validation uses a distinct validation prompt and defaults to Ollama (or optional GLM)."""
		val_prompt = build_validation_system_prompt()
		gen_prompt = build_quiz_system_prompt()
		self.assertNotEqual(val_prompt, gen_prompt)
		self.assertIn("Independent Academic Quality Assurance Reviewer", val_prompt)

		api_save_ai_settings({"validation_ai_provider": "Ollama", "validation_ollama_model": ""})
		cfg = get_validation_settings()
		self.assertEqual(cfg["provider"], "Ollama")

		api_save_ai_settings({"validation_ai_provider": "GLM (Ollama Local)", "validation_ollama_model": "glm4"})
		cfg_glm = get_validation_settings()
		self.assertEqual(cfg_glm["provider"], "GLM (Ollama Local)")
		self.assertEqual(cfg_glm["model"], "glm4")

		# Restore default Ollama
		api_save_ai_settings({"validation_ai_provider": "Ollama", "validation_ollama_model": ""})

	def test_02_valid_question_passes_validation(self):
		"""A well-formed, aligned, unambiguous question passes validation -> Validated."""
		q = self._make_ai_question()
		with patch("lms.lms.ai.question_validator.requests.post") as mock_post:
			mock_post.return_value = _ollama_val_response({
				"is_valid": True,
				"recommended_status": "Validated",
				"confidence_score": 96,
				"detected_ambiguity": False,
				"ambiguity_details": "",
				"correct_answer_verification": "Verified",
				"topic_relevance_ok": True,
				"difficulty_consistent": True,
				"issues": [],
				"remarks": "Question, options, answer key, and explanation are accurate and aligned.",
			})
			res = validate_question_record(q.name)
			self.assertEqual(res["validation_status"], "Validated")
			self.assertEqual(res["ai_validation_result"], "Pass")
			self.assertEqual(res["correct_answer_verification"], "Verified")
			self.assertFalse(res["detected_ambiguity"])

			# Verify AI Question Validation record fields
			records = api_get_question_validation_details(q.name)
			self.assertGreaterEqual(len(records), 1)
			self.assertEqual(records[0]["original_question"], q.question)
			self.assertEqual(records[0]["generated_answer"], "Chlorophyll")
			self.assertEqual(records[0]["validation_model"], "ollama:llama3.2")
			self.assertTrue(records[0]["validation_timestamp"])

	def test_03_ambiguous_question_flagged_needs_review(self):
		"""Ambiguous questions are flagged as Needs Review with ambiguity details."""
		q = self._make_ai_question(
			question="Which thing is something like good in chloroplasts usually sometimes?",
			options=["Chlorophyll", "Mitochondria", "Nucleus", "Vacuole"],
		)
		with patch("lms.lms.ai.question_validator.requests.post") as mock_post:
			mock_post.return_value = _ollama_val_response({
				"is_valid": False,
				"recommended_status": "Needs Review",
				"confidence_score": 45,
				"detected_ambiguity": True,
				"ambiguity_details": "Vague phrasing ('something like good', 'usually sometimes').",
				"correct_answer_verification": "Verified",
				"topic_relevance_ok": True,
				"difficulty_consistent": True,
				"issues": [{"scenario": "ambiguous_question", "severity": "warning", "message": "Ambiguous wording."}],
				"remarks": "Rewrite question stem clearly.",
			})
			res = validate_question_record(q.name)
			self.assertEqual(res["validation_status"], "Needs Review")
			self.assertTrue(res["detected_ambiguity"])
			self.assertIn("Ambiguous", res["validation_remarks"])

	def test_04_multiple_correct_answers_and_incorrect_key_detected(self):
		"""Single-answer MCQ with multiple correct answers or wrong answer key is flagged/rejected."""
		q_multi = self._make_ai_question(
			question="Which molecules are produced during light reactions of photosynthesis in chloroplasts?",
			options=["ATP", "NADPH", "Hemoglobin", "Carbon Monoxide"],
			correct_indices=[1],
			multiple=0,
		)
		with patch("lms.lms.ai.question_validator.requests.post") as mock_post:
			mock_post.return_value = _ollama_val_response({
				"is_valid": False,
				"recommended_status": "Needs Review",
				"confidence_score": 40,
				"detected_ambiguity": False,
				"correct_answer_verification": "Multiple Correct",
				"topic_relevance_ok": True,
				"difficulty_consistent": True,
				"issues": [
					{
						"scenario": "multiple_correct_answers",
						"severity": "warning",
						"message": "Both ATP and NADPH are produced during light reactions in a single-choice MCQ.",
					}
				],
				"remarks": "Multiple correct answers detected in single-answer MCQ.",
			})
			res_multi = validate_question_record(q_multi.name)
			self.assertEqual(res_multi["validation_status"], "Needs Review")
			self.assertEqual(res_multi["correct_answer_verification"], "Multiple Correct")

		# Incorrect answer key -> Rejected
		q_wrong_key = self._make_ai_question(
			question="Which pigment in chloroplasts absorbs light energy to drive photosynthesis?",
			options=["Chlorophyll", "Hemoglobin", "Keratin", "Collagen"],
			correct_indices=[2],  # Hemoglobin marked correct!
		)
		with patch("lms.lms.ai.question_validator.requests.post") as mock_post:
			mock_post.return_value = _ollama_val_response({
				"is_valid": False,
				"recommended_status": "Rejected",
				"confidence_score": 15,
				"detected_ambiguity": False,
				"correct_answer_verification": "Mismatch",
				"topic_relevance_ok": True,
				"difficulty_consistent": True,
				"issues": [
					{
						"scenario": "incorrect_answer_key",
						"severity": "critical",
						"message": "Hemoglobin carries oxygen in blood, not light absorption in chloroplasts.",
					}
				],
				"remarks": "Answer key is factually incorrect.",
			})
			res_wrong = validate_question_record(q_wrong_key.name)
			self.assertEqual(res_wrong["validation_status"], "Rejected")
			self.assertEqual(res_wrong["correct_answer_verification"], "Mismatch")

	def test_05_background_enqueue_non_blocking_and_publication_guard(self):
		"""Background validation enqueues via frappe.enqueue and blocks auto-publish of Needs Review/Rejected questions."""
		with patch("lms.lms.ai.question_validator.frappe.enqueue") as mock_enqueue:
			created = create_or_update_bank_question({
				"question": "How does chlorophyll assist light-dependent reactions in chloroplasts?",
				"type": "Choices",
				"difficulty": "Medium",
				"marks": 1,
				"course": self.course,
				"chapter": self.chapter,
				"lesson": self.lesson,
				"is_ai_generated": 1,
				"source": "Course Content",
				"options": ["Absorbs light energy", "Digests lipids", "Synthesizes urea", "Pumps blood"],
				"correct_answer": "Absorbs light energy",
				"explanation": "Chlorophyll captures photons to energize electrons.",
			})
			self._created_questions.append(created["name"])
			self.assertEqual(created["validation_status"], "Pending Validation")
			self.assertEqual(frappe.db.get_value("LMS Question", created["name"], "approval_status"), "Draft")
			self.assertTrue(mock_enqueue.called)

		# Attempting to auto-publish while Pending Validation or Needs Review must be blocked
		q_doc = frappe.get_doc("LMS Question", created["name"])
		q_doc.approval_status = "Approved"
		with self.assertRaises(frappe.ValidationError):
			q_doc.save(ignore_permissions=True)

		# Execute background worker directly -> flagged as Needs Review
		with patch("lms.lms.ai.question_validator.requests.post") as mock_post:
			mock_post.return_value = _ollama_val_response({
				"is_valid": False,
				"recommended_status": "Needs Review",
				"confidence_score": 55,
				"detected_ambiguity": True,
				"correct_answer_verification": "Verified",
				"topic_relevance_ok": True,
				"difficulty_consistent": True,
				"issues": [{"scenario": "ambiguous_question", "severity": "warning", "message": "Clarify 'assist'."}],
				"remarks": "Needs teacher review.",
			})
			run_background_question_validation([created["name"]], course=self.course, chapter=self.chapter)

		self.assertEqual(frappe.db.get_value("LMS Question", created["name"], "validation_status"), "Needs Review")
		self.assertEqual(frappe.db.get_value("LMS Question", created["name"], "approval_status"), "Draft")

		# Publish without manual approval must fail
		with self.assertRaises(frappe.ValidationError):
			api_teacher_review_question(created["name"], "publish")

		# Teacher manually corrects and approves -> Manually Approved + Published
		rev = api_teacher_review_question(
			created["name"],
			"correct_and_approve",
			updated_data={
				"question": "What primary role does chlorophyll play in light-dependent reactions of photosynthesis?",
				"options": ["Absorbs light energy", "Digests lipids", "Synthesizes urea", "Pumps blood"],
				"correct_answer": "Absorbs light energy",
				"explanation": "Chlorophyll absorbs light energy in the thylakoid membrane.",
			},
			teacher_remarks="Clarified wording and verified answer.",
		)
		self.assertEqual(rev["validation_status"], "Manually Approved")
		self.assertEqual(rev["approval_status"], "Approved")
		self.assertEqual(rev["teacher_approval_status"], "Corrected & Approved")

		# Search filter by validation_status
		found = api_search_question_bank(course=self.course, validation_status="Manually Approved")
		self.assertTrue(any(item["name"] == created["name"] for item in found["questions"]))
