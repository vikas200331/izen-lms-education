# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import json
from unittest.mock import MagicMock, patch
import frappe
from frappe.tests.utils import FrappeTestCase
from lms.lms.ai.ai_service import get_ai_settings, _test_ollama_connection, _call_ollama_provider
from lms.lms.ai.ai_assessment_api import api_get_ai_config, api_save_ai_settings
from lms.lms.ai.content_extractor import estimate_token_count, check_context_capacity, clean_html
from lms.lms.ai.mcq_quality_generator import (
	generate_mcqs_with_validation_and_retry,
	validate_mcq_structure,
	run_independent_quality_validation,
	_call_ollama_mcq,
)
from lms.lms.ai.question_paper_generator import generate_question_paper, validate_paper_structure


class TestOllamaTokenLimitsAndBatchGeneration(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		# Ensure test course exists
		if not frappe.db.exists("LMS Course", {"title": "Test AI Batch Course"}):
			c = frappe.new_doc("LMS Course")
			c.title = "Test AI Batch Course"
			c.short_introduction = "Introduction to Cloud Computing and Batch Testing."
			c.description = "Covers service models, deployment models, virtualization, and testing."
			c.published = 1
			c.append("instructors", {"instructor": "Administrator"})
			c.insert(ignore_permissions=True)
			cls.course_name = c.name
		else:
			cls.course_name = frappe.db.get_value("LMS Course", {"title": "Test AI Batch Course"}, "name")

		if not frappe.db.exists("Course Chapter", {"title": "Cloud Foundations", "course": cls.course_name}):
			ch = frappe.new_doc("Course Chapter")
			ch.title = "Cloud Foundations"
			ch.course = cls.course_name
			ch.insert(ignore_permissions=True)
			cls.chapter_name = ch.name
		else:
			cls.chapter_name = frappe.db.get_value("Course Chapter", {"title": "Cloud Foundations", "course": cls.course_name}, "name")

		if not frappe.db.exists("Course Lesson", {"title": "Test Batch Lesson"}):
			l = frappe.new_doc("Course Lesson")
			l.title = "Test Batch Lesson"
			l.course = cls.course_name
			l.chapter = cls.chapter_name
			l.body = """<h1>Introduction to Cloud Computing</h1>
			<p>Cloud computing delivers computing services over the internet including servers, storage, databases, networking, software, and analytics.</p>
			<h2>Service Models</h2>
			<ul>
				<li><strong>IaaS</strong>: Infrastructure as a Service provides virtualized computing resources over the internet.</li>
				<li><strong>PaaS</strong>: Platform as a Service provides hardware and software tools over the internet.</li>
				<li><strong>SaaS</strong>: Software as a Service delivers applications over the internet managed by a third-party vendor.</li>
			</ul>
			<h2>Deployment Models</h2>
			<p>Public cloud is owned and operated by third-party cloud service providers. Private cloud refers to cloud computing resources used exclusively by a single business or organization. Hybrid cloud combines public and private clouds bound together by technology.</p>
			"""
			l.insert(ignore_permissions=True)
			cls.lesson_name = l.name
		else:
			cls.lesson_name = frappe.db.get_value("Course Lesson", {"title": "Test Batch Lesson"}, "name")

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		# Reset default settings before each test
		default_settings = {
			"provider": "Ollama",
			"ollama_mcq_temperature": 0.2,
			"ollama_paper_temperature": 0.2,
			"ollama_validation_temperature": 0.0,
			"ollama_num_predict": 6000,
			"ollama_num_ctx": 8192,
			"ollama_top_p": 0.85,
			"ollama_top_k": 30,
			"ollama_repeat_penalty": 1.1,
			"ollama_batch_size": 5,
			"ollama_timeout": 120.0,
			"ollama_max_retries": 2,
		}
		api_save_ai_settings(settings=json.dumps(default_settings))

	def test_01_configurable_settings_and_defaults(self):
		"""Verify all 11 new Ollama parameters are configurable and retrieved with defaults."""
		cfg = get_ai_settings()
		self.assertIn("ollama_mcq_temperature", cfg)
		self.assertIn("ollama_paper_temperature", cfg)
		self.assertIn("ollama_validation_temperature", cfg)
		self.assertIn("ollama_num_predict", cfg)
		self.assertIn("ollama_num_ctx", cfg)
		self.assertIn("ollama_top_p", cfg)
		self.assertIn("ollama_top_k", cfg)
		self.assertIn("ollama_repeat_penalty", cfg)
		self.assertIn("ollama_batch_size", cfg)
		self.assertIn("ollama_timeout", cfg)
		self.assertIn("ollama_max_retries", cfg)

		# Verify recommended defaults
		self.assertEqual(cfg["ollama_mcq_temperature"], 0.2)
		self.assertEqual(cfg["ollama_validation_temperature"], 0.0)
		self.assertEqual(cfg["ollama_num_predict"], 6000)
		self.assertEqual(cfg["ollama_num_ctx"], 8192)
		self.assertEqual(cfg["ollama_batch_size"], 5)
		self.assertEqual(cfg["ollama_max_retries"], 2)

	def test_02_api_save_and_retrieve_custom_settings(self):
		"""Verify administrators can update and persist all 11 parameters without hardcoding."""
		new_settings = {
			"ollama_mcq_temperature": 0.25,
			"ollama_paper_temperature": 0.3,
			"ollama_validation_temperature": 0.05,
			"ollama_num_predict": 4096,
			"ollama_num_ctx": 16384,
			"ollama_top_p": 0.9,
			"ollama_top_k": 40,
			"ollama_repeat_penalty": 1.15,
			"ollama_batch_size": 4,
			"ollama_timeout": 90.0,
			"ollama_max_retries": 1,
		}
		res = api_save_ai_settings(settings=json.dumps(new_settings))
		self.assertTrue(res.get("success"))

		fetched = api_get_ai_config()
		for k, v in new_settings.items():
			self.assertEqual(fetched.get(k), v)

		# Revert back to recommended defaults
		revert_settings = {
			"ollama_mcq_temperature": 0.2,
			"ollama_paper_temperature": 0.2,
			"ollama_validation_temperature": 0.0,
			"ollama_num_predict": 6000,
			"ollama_num_ctx": 8192,
			"ollama_top_p": 0.85,
			"ollama_top_k": 30,
			"ollama_repeat_penalty": 1.1,
			"ollama_batch_size": 5,
			"ollama_timeout": 120.0,
			"ollama_max_retries": 2,
		}
		api_save_ai_settings(settings=json.dumps(revert_settings))

	@patch("requests.get")
	@patch("requests.post")
	def test_03_five_step_ollama_connection_test(self, mock_post, mock_get):
		"""Verify the 5-step diagnostic test connection routine."""
		# Step 1 & 2 mock: GET /api/tags
		mock_tags = MagicMock()
		mock_tags.status_code = 200
		mock_tags.json.return_value = {
			"models": [
				{"name": "llama3.2:latest", "model": "llama3.2:latest"},
				{"name": "qwen2.5:7b", "model": "qwen2.5:7b"},
			]
		}

		# Step 3 mock: POST /api/show
		mock_show = MagicMock()
		mock_show.status_code = 200
		mock_show.json.return_value = {
			"details": {
				"family": "llama",
				"parameter_size": "3.2B",
				"quantization_level": "Q4_K_M",
			},
			"model_info": {
				"llama.context_length": 131072,
			},
		}

		# Step 3b mock: GET /api/ps
		mock_ps = MagicMock()
		mock_ps.status_code = 200
		mock_ps.json.return_value = {"models": [{"model": "llama3.2:latest"}]}

		# Step 4 & 5 mock: POST /api/chat test generation
		mock_chat = MagicMock()
		mock_chat.status_code = 200
		mock_chat.json.return_value = {
			"message": {"content": '{"status": "ok", "test": "pass"}'},
			"prompt_eval_count": 25,
			"eval_count": 15,
			"total_duration": 150000000,
		}

		def get_router(url, *args, **kwargs):
			if "/api/ps" in url:
				return mock_ps
			return mock_tags

		def post_router(url, *args, **kwargs):
			if "/api/show" in url:
				return mock_show
			return mock_chat

		mock_get.side_effect = get_router
		mock_post.side_effect = post_router

		diag = _test_ollama_connection(base_url="http://localhost:11434", model="llama3.2")
		self.assertTrue(diag["success"])
		self.assertIn("steps", diag)
		self.assertEqual(len(diag["steps"]), 5)
		self.assertIn("llama3.2:latest", diag["models"])
		self.assertTrue(diag["is_running"])
		self.assertEqual(diag["model_info"]["family"], "llama")

	def test_04_token_estimation_and_context_capacity_rejection(self):
		"""Verify input token estimation and rejection of oversized prompt content."""
		short_text = "What is Cloud Computing?"
		short_tokens = estimate_token_count(short_text)
		self.assertGreater(short_tokens, 0)
		self.assertLess(short_tokens, 20)

		# Context capacity test: prompt tokens + min_reserve_output (500) > num_ctx
		huge_text = "word " * 9000
		fits, est_tokens, max_pred = check_context_capacity(huge_text, num_ctx=8192, min_reserve_output=500)
		self.assertFalse(fits)
		self.assertGreater(est_tokens, 8192)

		# Normal fits
		fits_ok, est_ok, err_ok = check_context_capacity("Normal educational content", num_ctx=8192, min_reserve_output=500)
		self.assertTrue(fits_ok)
		self.assertEqual(err_ok, "")

	def test_05_html_cleaning_preserves_structure_markdown(self):
		"""Verify HTML conversion preserves headings, tables, code, and lists in Markdown."""
		raw_html = """
		<h2>Core Concept</h2>
		<p>Explanation of <strong>bold term</strong>.</p>
		<table>
			<tr><th>Term</th><th>Definition</th></tr>
			<tr><td>IaaS</td><td>Infrastructure as a Service</td></tr>
		</table>
		<pre><code>def test(): pass</code></pre>
		<ul><li>Item 1</li><li>Item 2</li></ul>
		<script>alert('bad');</script>
		"""
		cleaned = clean_html(raw_html)
		self.assertIn("## Core Concept", cleaned)
		self.assertIn("| Term | Definition |", cleaned)
		self.assertIn("```", cleaned)
		self.assertIn("- Item 1", cleaned)
		self.assertNotIn("alert('bad')", cleaned)

	def test_06_single_batch_mcqs_generation(self):
		"""Verify generation of 5 MCQs in a single batch with validation."""
		res = generate_mcqs_with_validation_and_retry(
			course=self.course_name,
			lesson=self.lesson_name,
			num_questions=5,
			difficulty="Medium",
			allow_offline_fallback=True,
		)
		self.assertEqual(res.get("status"), "success")
		self.assertEqual(len(res.get("questions", [])), 5)
		self.assertEqual(res.get("batches_count"), 1)
		self.assertEqual(res["questions"][0]["question_number"], 1)
		self.assertEqual(res["questions"][4]["question_number"], 5)
		for q in res["questions"]:
			self.assertEqual(len(q["options"]), 4)
			self.assertIn(q["correct_answer"], q["options"])

	def test_07_ten_mcqs_two_batches_and_deduplication(self):
		"""Verify 10 MCQs generated in 2 sequential batches of 5 with deduplication."""
		res = generate_mcqs_with_validation_and_retry(
			course=self.course_name,
			lesson=self.lesson_name,
			num_questions=10,
			difficulty="Medium",
			allow_offline_fallback=True,
		)
		self.assertEqual(res.get("status"), "success")
		self.assertEqual(len(res.get("questions", [])), 10)
		self.assertEqual(res.get("batches_count"), 2)

		# Ensure all question texts are distinct across batches
		questions_stems = [q["question"].strip().lower() for q in res["questions"]]
		self.assertEqual(len(questions_stems), len(set(questions_stems)))

		# Verify sequential numbering 1..10
		q_numbers = [q["question_number"] for q in res["questions"]]
		self.assertEqual(q_numbers, list(range(1, 11)))

	def test_08_twenty_mcqs_four_batches_no_duplicates(self):
		"""Verify 20 MCQs generated across 4 sequential batches without duplicate questions."""
		res = generate_mcqs_with_validation_and_retry(
			course=self.course_name,
			lesson=self.lesson_name,
			num_questions=20,
			difficulty="Hard",
			allow_offline_fallback=True,
		)
		self.assertEqual(res.get("status"), "success")
		self.assertEqual(len(res.get("questions", [])), 20)
		self.assertEqual(res.get("batches_count"), 4)

		questions_stems = [q["question"].strip().lower() for q in res["questions"]]
		self.assertEqual(len(questions_stems), len(set(questions_stems)))

	def test_09_question_paper_section_based_generation(self):
		"""Verify question paper generates sections separately and validates total marks."""
		res = generate_question_paper(
			course=self.course_name,
			total_marks=20,
			duration="1 Hour",
			mode="Chapter-Based",
		)
		self.assertEqual(res.get("total_marks"), 20)
		self.assertIn("sections", res)
		self.assertGreaterEqual(len(res["sections"]), 2)

		total_calc = sum(s.get("total_marks", 0) for s in res["sections"])
		self.assertEqual(total_calc, 20)

		# Verify validation report passed
		val = res.get("validation", {})
		self.assertTrue(val.get("is_valid", True))

	def test_10_retry_pipeline_on_validation_failure(self):
		"""Verify that initial quality validation failure triggers regeneration with feedback."""
		res = generate_mcqs_with_validation_and_retry(
			course=self.course_name,
			lesson=self.lesson_name,
			num_questions=5,
			difficulty="Medium",
			force_flaw="incorrect_answer",
			allow_offline_fallback=True,
		)
		# Flaw on attempt 1 should be caught and regenerated on attempt 2 successfully
		self.assertEqual(res.get("status"), "success")
		self.assertGreaterEqual(len(res.get("attempt_history", [])), 2)
		self.assertEqual(len(res.get("questions", [])), 5)
