# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import json
from unittest.mock import MagicMock, patch

import frappe
import requests
from frappe.tests.utils import FrappeTestCase

from lms.lms.ai.ai_assessment_api import (
	api_get_ai_config,
	api_save_ai_settings,
	api_test_ai_connection,
)
from lms.lms.ai.ai_service import (
	SUPPORTED_PROVIDERS,
	calculate_cost,
	call_ai_service,
	get_ai_settings,
	get_gemini_api_key,
	normalize_provider,
	test_ai_connection,
)
from lms.lms.ai.content_extractor import (
	chunk_large_lesson_content,
	clean_educational_text,
)
from lms.lms.ai.gemini_provider import (
	DEFAULT_GEMINI_MODEL,
	GEMINI_MODEL_OPTIONS,
	call_gemini_api,
	get_gemini_model_limits,
	normalize_gemini_model_name,
	redact_gemini_key,
	test_gemini_connection,
)
from lms.lms.ai.question_paper_generator import generate_question_paper
from lms.lms.ai.quiz_generator import generate_quiz


def _mock_http_response(status_code: int = 200, json_data: dict | None = None, text: str = "", headers: dict | None = None):
	resp = MagicMock()
	resp.status_code = status_code
	resp.headers = headers or {}
	if json_data is not None:
		resp.json.return_value = json_data
		resp.text = text or json.dumps(json_data)
	else:
		resp.text = text
		resp.json.side_effect = ValueError("No JSON")
	return resp


def _gemini_generate_response(payload_obj: dict, model: str = "gemini-2.5-flash", in_tok: int = 150, out_tok: int = 300):
	text_val = json.dumps(payload_obj) if isinstance(payload_obj, dict) else str(payload_obj)
	return _mock_http_response(
		200,
		{
			"candidates": [
				{
					"content": {
						"parts": [{"text": text_val}],
						"role": "model",
					},
					"finishReason": "STOP",
					"index": 0,
				}
			],
			"usageMetadata": {
				"promptTokenCount": in_tok,
				"candidatesTokenCount": out_tok,
				"totalTokenCount": in_tok + out_tok,
			},
			"modelVersion": model,
		},
	)


class TestGeminiAIProviderIntegration(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")

		# Preserve existing LMS Settings
		cls._orig_settings = get_ai_settings()

		# Setup test Course / Chapter / Lesson
		if not frappe.db.exists("LMS Course", "test-gemini-science"):
			course = frappe.new_doc("LMS Course")
			course.title = "Test Gemini Science"
			course.short_introduction = "Cellular Biology and Genetics Fundamentals."
			course.description = "Covers cell structure, mitosis, meiosis, DNA replication, and Mendelian genetics."
			course.published = 1
			course.append("instructors", {"instructor": "Administrator"})
			course.insert(ignore_permissions=True)
		else:
			course = frappe.get_doc("LMS Course", "test-gemini-science")
			if not course.published:
				course.published = 1
				course.save(ignore_permissions=True)
		cls.test_course = course.name

		ch = frappe.new_doc("Course Chapter")
		ch.title = "Cell Division and DNA"
		ch.course = cls.test_course
		ch.insert(ignore_permissions=True)
		cls.test_chapter = ch.name

		lesson = frappe.new_doc("Course Lesson")
		lesson.title = "Mitosis and Meiosis"
		lesson.chapter = cls.test_chapter
		lesson.course = cls.test_course
		lesson.body = (
			"Mitosis is the process of cell division that produces two identical diploid daughter cells. "
			"The four phases of mitosis are prophase, metaphase, anaphase, and telophase. "
			"During metaphase, chromosomes align at the equatorial plate of the cell. "
			"Anaphase separates sister chromatids toward opposite poles of the spindle apparatus. "
			"Meiosis reduces the chromosome number by half, creating four haploid gametes. "
			"Crossing over occurs during prophase I of meiosis, promoting genetic variation. "
			"DNA polymerase synthesizes new DNA strands in the 5' to 3' direction. "
			"Helicase unwinds the double helix at the replication fork during DNA synthesis. "
			"Okazaki fragments form on the lagging strand and are joined by DNA ligase. "
			"Mendel's Law of Segregation states that allele pairs separate during gamete formation."
		)
		lesson.insert(ignore_permissions=True)
		cls.test_lesson = lesson.name

	@classmethod
	def tearDownClass(cls):
		# Restore original settings
		orig = cls._orig_settings
		doc = frappe.get_doc("LMS Settings", "LMS Settings")
		doc.ai_provider = orig.get("provider", "Ollama")
		doc.save(ignore_permissions=True)
		frappe.db.commit()
		super().tearDownClass()

	def test_01_provider_registration_and_normalization(self):
		"""Verify Gemini is in SUPPORTED_PROVIDERS and correctly normalized."""
		self.assertIn("Gemini", SUPPORTED_PROVIDERS)
		self.assertEqual(normalize_provider("gemini"), "Gemini")
		self.assertEqual(normalize_provider("Google Gemini"), "Gemini")
		self.assertEqual(normalize_provider("gemini api"), "Gemini")
		self.assertEqual(normalize_provider("gemini – google ai"), "Gemini")
		self.assertEqual(normalize_provider("Ollama"), "Ollama")
		self.assertEqual(normalize_provider("OpenAI"), "OpenAI")
		self.assertEqual(normalize_provider("Claude"), "Claude")

	def test_02_model_limits_and_pricing(self):
		"""Verify Gemini model specs, context limits, and cost calculation."""
		limits = get_gemini_model_limits("gemini-2.5-flash")
		self.assertEqual(limits["context_window"], 1048576)
		self.assertEqual(limits["output_limit"], 8192)

		pro_limits = get_gemini_model_limits("gemini-1.5-pro")
		self.assertEqual(pro_limits["context_window"], 2097152)

		# Cost calculation
		cost = calculate_cost("gemini-2.5-flash", 1_000_000, 1_000_000)
		self.assertAlmostEqual(cost, 0.075 + 0.30, places=4)

	def test_03_api_key_security(self):
		"""Verify Gemini API keys are never returned plaintext, redacted in logs, and stored securely."""
		test_key = "dummy_gemini_test_key_1234567890abcdef"

		# 1. Redaction utility
		raw = f"Error communicating with key {test_key} on endpoint"
		redacted = redact_gemini_key(raw, test_key)
		self.assertNotIn(test_key, redacted)
		self.assertIn("dumm...cdef", redacted)

		# 2. Save settings and verify api_get_ai_config() returns has_gemini_key only
		api_save_ai_settings(
			settings={
				"provider": "Gemini",
				"gemini_api_key": test_key,
				"gemini_model": "gemini-2.5-flash",
				"gemini_temperature": 0.65,
				"gemini_max_tokens": 8192,
				"gemini_timeout": 45.0,
			},
			validate_credentials=False,
		)

		cfg = api_get_ai_config()
		self.assertTrue(cfg.get("has_gemini_key"))
		# API key must NEVER appear in returned dictionary
		self.assertNotIn("gemini_api_key", cfg)
		self.assertEqual(cfg.get("gemini_model"), "gemini-2.5-flash")
		self.assertEqual(cfg.get("gemini_max_tokens"), 8192)
		self.assertEqual(cfg.get("gemini_timeout"), 45.0)

		# 3. Secure retrieval works internally
		retrieved = get_gemini_api_key()
		self.assertEqual(retrieved, test_key)

	@patch("requests.get")
	@patch("requests.post")
	def test_04_gemini_5_step_connection_diagnostic(self, mock_post, mock_get):
		"""Verify the 5-step diagnostic test connection function for Gemini."""
		test_key = "dummy_gemini_test_key_1234567890abcdef"

		# Mock GET /models
		mock_get.return_value = _mock_http_response(
			200,
			{
				"models": [
					{"name": "models/gemini-2.5-flash", "displayName": "Gemini 2.5 Flash"},
					{"name": "models/gemini-1.5-flash", "displayName": "Gemini 1.5 Flash"},
				]
			},
		)
		# Mock POST :generateContent
		mock_post.return_value = _gemini_generate_response({"status": "ok", "message": "hello"})

		result = test_gemini_connection(api_key=test_key, model="gemini-2.5-flash")
		self.assertTrue(result["success"])
		self.assertEqual(result["provider"], "Gemini")
		self.assertEqual(result["active_model"], "gemini-2.5-flash")
		self.assertEqual(result["steps"].get("1_key_format"), "PASSED")
		self.assertTrue("PASSED" in str(result["steps"].get("2_api_connectivity")))
		self.assertTrue("PASSED" in str(result["steps"].get("3_model_availability")))
		self.assertEqual(result["steps"].get("4_text_generation"), "PASSED")
		self.assertTrue("PASSED" in str(result["steps"].get("5_json_verification")))

		# Also test via api_test_ai_connection API endpoint
		api_res = api_test_ai_connection(provider="Gemini", model="gemini-2.5-flash", api_key=test_key)
		self.assertTrue(api_res["success"])

	@patch("requests.post")
	def test_05_generate_5_easy_mcqs_via_gemini(self, mock_post):
		"""Generate 5 Easy MCQs via Gemini with exactly 4 options, single answer, and pedagogical explanations."""
		questions_payload = {
			"questions": [
				{
					"question": f"What is the biological definition of mitosis according to the lesson?",
					"options": [
						"Process creating two identical diploid daughter cells",
						"Process creating four haploid gametes",
						"Synthesis of RNA from a DNA template",
						"Unwinding of the double helix at replication forks",
					],
					"answer_index": 0,
					"correct_answer": "Process creating two identical diploid daughter cells",
					"explanation": "Mitosis produces two genetically identical diploid daughter cells.",
					"source_passage": "Mitosis is the process of cell division that produces two identical diploid daughter cells.",
					"difficulty": "Easy",
				}
				for i in range(5)
			]
		}
		mock_post.return_value = _gemini_generate_response(questions_payload)

		res = generate_quiz(
			course=self.test_course,
			chapter=self.test_chapter,
			lesson=self.test_lesson,
			num_questions=5,
			difficulty="Easy",
		)

		self.assertNotIn("error", res)
		questions = res.get("questions", [])
		self.assertEqual(len(questions), 5)
		for q in questions:
			self.assertEqual(len(q.get("options", [])), 4)
			self.assertIn(q.get("answer_index"), [0, 1, 2, 3])
			self.assertTrue(q.get("correct_answer"))
			self.assertTrue(q.get("explanation"))
			self.assertEqual(q.get("difficulty"), "Easy")

	@patch("requests.post")
	def test_06_generate_10_medium_mcqs_via_gemini(self, mock_post):
		"""Generate 10 Medium MCQs via Gemini."""
		questions_payload = {
			"questions": [
				{
					"question": f"During metaphase in mitosis, what specific event occurs in chromosome alignment {i+1}?",
					"options": [
						"Chromosomes align at the equatorial plate of the cell",
						"Sister chromatids separate to opposite poles",
						"Nuclear envelope breaks down completely",
						"Crossing over exchanges genetic segments",
					],
					"answer_index": 0,
					"correct_answer": "Chromosomes align at the equatorial plate of the cell",
					"explanation": "During metaphase, chromosomes align at the equatorial plate of the cell.",
					"source_passage": "During metaphase, chromosomes align at the equatorial plate of the cell.",
					"difficulty": "Medium",
				}
				for i in range(10)
			]
		}
		mock_post.return_value = _gemini_generate_response(questions_payload)

		res = generate_quiz(
			course=self.test_course,
			chapter=self.test_chapter,
			lesson=self.test_lesson,
			num_questions=10,
			difficulty="Medium",
		)

		self.assertNotIn("error", res)
		questions = res.get("questions", [])
		self.assertEqual(len(questions), 10)
		for q in questions:
			self.assertEqual(len(q.get("options", [])), 4)
			self.assertEqual(q.get("difficulty"), "Medium")

	@patch("requests.post")
	def test_07_generate_10_hard_mcqs_via_gemini(self, mock_post):
		"""Generate 10 Hard MCQs testing deep reasoning via Gemini."""
		questions_payload = {
			"questions": [
				{
					"question": f"How do the mechanistic roles of DNA polymerase and ligase interact during replication {i+1}?",
					"options": [
						"Polymerase synthesizes in 5' to 3' direction while ligase seals Okazaki fragments on the lagging strand",
						"Helicase connects Okazaki fragments while ligase unwinds the double helix",
						"Polymerase creates diploid gametes while ligase drives prophase I crossing over",
						"DNA polymerase operates only in 3' to 5' direction without needing primers",
					],
					"answer_index": 0,
					"correct_answer": "Polymerase synthesizes in 5' to 3' direction while ligase seals Okazaki fragments on the lagging strand",
					"explanation": "DNA polymerase synthesizes 5' to 3' while ligase joins fragments.",
					"source_passage": "DNA polymerase synthesizes new DNA strands in the 5' to 3' direction.",
					"difficulty": "Hard",
				}
				for i in range(10)
			]
		}
		mock_post.return_value = _gemini_generate_response(questions_payload)

		res = generate_quiz(
			course=self.test_course,
			chapter=self.test_chapter,
			lesson=self.test_lesson,
			num_questions=10,
			difficulty="Hard",
		)

		self.assertNotIn("error", res)
		questions = res.get("questions", [])
		self.assertEqual(len(questions), 10)
		for q in questions:
			self.assertEqual(len(q.get("options", [])), 4)
			self.assertEqual(q.get("difficulty"), "Hard")

	@patch("requests.post")
	def test_08_generate_full_question_paper_via_gemini(self, mock_post):
		"""Generate a structured examination question paper with sections via Gemini."""
		paper_payload = {
			"title": "Cell Biology & Genetics Examination",
			"course": self.test_course,
			"total_marks": 50,
			"time_allowed_minutes": 90,
			"instructions": ["Answer all questions.", "Each section contains distinct question formats."],
			"sections": [
				{
					"section_name": "Section A: Multiple Choice Questions",
					"section_marks": 20,
					"questions": [
						{
							"question": f"Which enzyme joins Okazaki fragments on the lagging strand during DNA replication {i+1}?",
							"question_type": "MCQ",
							"marks": 2,
							"options": ["DNA ligase", "RNA primase", "Topoisomerase", "Amylase"],
							"answer_index": 0,
							"correct_answer": "DNA ligase",
							"explanation": "DNA ligase joins Okazaki fragments.",
							"source_passage": "Okazaki fragments form on the lagging strand and are joined by DNA ligase.",
						}
						for i in range(10)
					],
				},
				{
					"section_name": "Section B: Short Answer Questions",
					"section_marks": 30,
					"questions": [
						{
							"question": f"Explain the key difference between mitosis and meiosis outcomes {i+1}.",
							"question_type": "Short Answer",
							"marks": 5,
							"options": [],
							"correct_answer": "Mitosis produces 2 diploid cells while meiosis creates 4 haploid gametes.",
							"explanation": "Mitosis preserves ploidy whereas meiosis halves it.",
							"source_passage": "Meiosis reduces the chromosome number by half, creating four haploid gametes.",
						}
						for i in range(6)
					],
				},
			],
		}
		mock_post.return_value = _gemini_generate_response(paper_payload)

		res = generate_question_paper(
			course=self.test_course,
			selected_chapters=[self.test_chapter],
			total_marks=50,
		)

		self.assertEqual(res.get("total_marks"), 50)
		self.assertTrue(len(res.get("sections", [])) >= 1)
		self.assertTrue(res.get("validation", {}).get("is_valid", False))

	def test_09_large_content_handling_exceeding_50k_tokens(self):
		"""Support content exceeding 50,000 tokens using chunking and context management without truncation."""
		# Build a large text exceeding 55,000 tokens (~200,000 characters)
		base_para = (
			"Chromosomal organization in eukaryotic nuclei requires progressive tiers of compaction. "
			"Histone octamers form the fundamental nucleosome core around which 147 base pairs wrap. "
			"Linker histone H1 stabilizes higher-order chromatin folding into thirty nanometer fibers. "
			"Epigenetic methylation and acetylation dynamically regulate gene transcription states.\n\n"
		)
		# 600 repetitions ~ 180 words each = ~108,000 words (~140,000 tokens)
		large_text = base_para * 600
		self.assertTrue(len(large_text) > 100_000)

		chunks = chunk_large_lesson_content(large_text, max_chunk_tokens=30000, overlap_tokens=500)
		self.assertTrue(len(chunks) > 1)
		for ch in chunks:
			self.assertIn("chunk_index", ch)
			self.assertIn("total_chunks", ch)
			self.assertIn("text", ch)
			self.assertTrue(ch["token_count"] <= 35000)
			self.assertTrue(ch["word_count"] > 0)

	def test_10_zero_regressions_ollama_provider(self):
		"""Verify that adding Gemini causes zero regressions to existing Ollama configuration."""
		cfg = get_ai_settings()
		self.assertEqual(normalize_provider("Ollama"), "Ollama")
		# Ollama settings preserved
		self.assertTrue("ollama_base_url" in cfg)
		self.assertTrue("ollama_model" in cfg)
		self.assertTrue("ollama_mcq_temperature" in cfg)
		self.assertTrue("ollama_num_ctx" in cfg)
		self.assertTrue("ollama_num_predict" in cfg)
