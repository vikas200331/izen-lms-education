# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import json
import os
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from lms.lms.ai.ai_service import (
	_call_ollama_provider,
	get_ai_settings,
)
from lms.lms.ai.content_extractor import (
	clean_educational_text,
	chunk_educational_content,
)
from lms.lms.ai.quiz_generator import (
	build_quiz_system_prompt,
	generate_quiz,
	_is_duplicate_stem,
)
from lms.lms.ai.question_paper_generator import (
	build_paper_system_prompt,
	generate_question_paper,
	validate_paper_structure,
)


class TestEnhancedOllamaQuizAndPaper(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")

		# Create a test course and chapter for grounded quiz generation tests
		if not frappe.db.exists("LMS Course", "test-grounded-course"):
			c = frappe.new_doc("LMS Course")
			c.title = "Test Grounded Course"
			c.short_introduction = "Cell biology, cellular metabolism, and energy conversion."
			c.description = "Covers glycolysis, Krebs cycle, electron transport chain, and ATP synthesis."
			c.published = 1
			c.append("instructors", {"instructor": "Administrator"})
			c.insert(ignore_permissions=True)
		cls.course = "test-grounded-course"

		ch = frappe.new_doc("Course Chapter")
		ch.title = "Cellular Respiration Chapter"
		ch.course = cls.course
		ch.insert(ignore_permissions=True)
		cls.chapter = ch.name

		lesson = frappe.new_doc("Course Lesson")
		lesson.title = "Glycolysis and ATP Generation"
		lesson.chapter = cls.chapter
		lesson.course = cls.course
		lesson.body = (
			"Glycolysis occurs in the cytoplasm and breaks down glucose into two molecules of pyruvate. "
			"This metabolic pathway yields a net gain of 2 ATP and 2 NADH molecules per glucose molecule. "
			"No oxygen is required for glycolysis to proceed, making it an anaerobic process. "
			"The key regulatory enzyme in glycolysis is phosphofructokinase (PFK), which is allosterically inhibited by ATP."
		)
		lesson.insert(ignore_permissions=True)
		cls.lesson = lesson.name
		frappe.db.commit()

	def test_01_ollama_options_num_ctx_temperature_top_p_stream(self):
		"""1. Ollama options: num_ctx 8192, temperature 0.3, top_p 0.9, stream False, format json."""
		cfg = get_ai_settings()
		with patch("lms.lms.ai.ai_service.requests.post") as mock_post:
			mock_post.return_value.status_code = 200
			mock_post.return_value.json.return_value = {
				"message": {"content": json.dumps({"title": "Test Quiz", "questions": []})},
				"prompt_eval_count": 100,
				"eval_count": 120,
			}

			_call_ollama_provider(
				cfg=cfg,
				system_prompt="Test system prompt",
				user_prompt="Test user prompt",
				generation_type="Quiz",
			)

			self.assertTrue(mock_post.called)
			call_args = mock_post.call_args[1]
			payload = call_args["json"]

			# Verify Ollama options
			self.assertFalse(payload["stream"])
			self.assertEqual(payload["format"], "json")
			options = payload["options"]
			self.assertEqual(options["num_ctx"], 8192)
			self.assertEqual(options["top_p"], 0.9)
			self.assertAlmostEqual(options["temperature"], 0.3, places=2)

	def test_02_ollama_model_configurable_via_env(self):
		"""Configurable model via OLLAMA_MODEL environment variable, defaulting to qwen2.5:7b."""
		with patch.dict(os.environ, {"OLLAMA_MODEL": "qwen2.5:7b"}):
			cfg = get_ai_settings()
			self.assertEqual(cfg["ollama_model"], "qwen2.5:7b")

		with patch.dict(os.environ, {"OLLAMA_MODEL": "mistral:7b"}):
			cfg = get_ai_settings()
			self.assertEqual(cfg["ollama_model"], "mistral:7b")

	def test_03_content_preprocessing_html_page_numbers_broken_breaks(self):
		"""2. Content preprocessing: remove HTML, page numbers, headers, and repair broken line breaks."""
		dirty_text = """
		<p>Glycolysis is a fun-
		damental metabolic pathway.</p>
		Page 1 of 12
		<div>It converts one glucose molecule into two molecules of pyru-
		vate in the cytoplasm.</div>
		--- Page 2 ---
		42
		The pathway produces a net
		yield of two ATP molecules.
		"""
		cleaned = clean_educational_text(dirty_text)

		# 1. HTML tags removed
		self.assertNotIn("<p>", cleaned)
		self.assertNotIn("</div>", cleaned)

		# 2. Page numbers and header artifacts removed
		self.assertNotIn("Page 1 of 12", cleaned)
		self.assertNotIn("--- Page 2 ---", cleaned)
		self.assertNotIn("\n42\n", f"\n{cleaned}\n")

		# 3. Hyphenated word breaks reconnected
		self.assertIn("fundamental", cleaned)
		self.assertIn("pyruvate", cleaned)
		self.assertNotIn("fun- damental", cleaned)
		self.assertNotIn("pyru- vate", cleaned)

		# 4. Broken line breaks in sentences joined
		self.assertIn("The pathway produces a net yield of two ATP molecules.", cleaned)

	def test_04_content_chunking_500_to_1000_words_with_overlap(self):
		"""Content chunking: split text into 500-1000 word chunks with small overlap."""
		# Create a text with ~1600 words across 6 paragraphs
		para = "Phosphofructokinase regulates glycolysis by responding to cellular ATP and AMP energy ratios in cytoplasm. " * 30  # ~330 words
		full_doc = "\n\n".join([f"# Section {i}\n" + para for i in range(1, 6)])

		chunks = chunk_educational_content(full_doc, chunk_size_words=750, overlap_words=100)
		self.assertGreaterEqual(len(chunks), 2)

		for ch in chunks:
			self.assertGreaterEqual(ch["word_count"], 300)
			self.assertLessEqual(ch["word_count"], 1100)
			self.assertTrue(ch["topic"])
			self.assertIn("text", ch)

	def test_05_grounded_quiz_prompt_and_schema(self):
		"""4. Quiz prompt: strict grounding with <content> tags, 4 options, answer_index, explanation, difficulty, topic."""
		prompt = build_quiz_system_prompt(language="English", mode="Chapter-Based")
		self.assertIn("Use ONLY the content inside <content> tags", prompt)
		self.assertIn("Do not use outside knowledge", prompt)
		self.assertIn("Every question must be answerable from the content", prompt)
		self.assertIn("Exactly 4 options, one correct answer", prompt)
		self.assertIn("answer_index", prompt)
		self.assertIn("topic", prompt)

	def test_06_chunk_wise_generation_deduplication_and_coverage_balancing(self):
		"""3. Chunk-wise generation: generate questions, deduplicate stems, and balance coverage."""
		# Verify stem deduplicator
		self.assertTrue(_is_duplicate_stem(
			"Where does glycolysis take place in a eukaryotic cell?",
			["Where does glycolysis take place in the eukaryotic cell?"],
		))
		self.assertFalse(_is_duplicate_stem(
			"Where does glycolysis take place in a eukaryotic cell?",
			["What is the primary regulatory enzyme of glycolysis?"],
		))

		# Mock Ollama response with schema matching answer_index and 4 options
		mock_q_data = {
			"title": "Cellular Respiration Quiz",
			"questions": [
				{
					"question": "Where does glycolysis occur within the cell?",
					"options": ["Cytoplasm", "Mitochondrial matrix", "Endoplasmic reticulum", "Nucleolus"],
					"answer_index": 0,
					"explanation": "Glycolysis takes place in the cytoplasm of the cell.",
					"difficulty": "Easy",
					"topic": "Glycolysis",
				},
				{
					"question": "What is the net ATP yield from one molecule of glucose during glycolysis?",
					"options": ["2 ATP", "4 ATP", "32 ATP", "36 ATP"],
					"answer_index": 0,
					"explanation": "Glycolysis yields a net gain of 2 ATP molecules per glucose.",
					"difficulty": "Medium",
					"topic": "ATP Yield",
				},
			],
		}

		with patch("lms.lms.ai.ai_service.requests.post") as mock_post:
			mock_post.return_value.status_code = 200
			mock_post.return_value.json.return_value = {
				"message": {"content": json.dumps(mock_q_data)},
				"prompt_eval_count": 80,
				"eval_count": 100,
			}

			quiz = generate_quiz(
				lesson=self.lesson,
				num_questions=2,
				total_marks=2,
				mode="Chapter-Based",
			)

			self.assertEqual(len(quiz["questions"]), 2)
			for q in quiz["questions"]:
				self.assertEqual(len(q["options"]), 4)
				self.assertIn(q["answer_index"], [0, 1, 2, 3])
				self.assertEqual(q["correct_answer"], q["options"][q["answer_index"]])
				self.assertTrue(q["explanation"])
				self.assertTrue(q["topic"])
				self.assertEqual(q["source"], "Course Content")

	def test_07_question_paper_configurable_inputs_and_grounding(self):
		"""5. Question paper generator: configurable marks, duration, sections, marks per question, and grounding."""
		paper_prompt = build_paper_system_prompt(language="English", mode="Chapter-Based")
		self.assertIn("Use ONLY the content inside <content> tags", paper_prompt)
		self.assertIn("Do not use outside knowledge", paper_prompt)

		mock_paper = {
			"title": "Midterm Examination",
			"sections": [
				{
					"section_name": "Section A",
					"title": "Multiple Choice Questions",
					"total_marks": 10,
					"questions": [
						{
							"question_number": "1",
							"question": "Which enzyme regulates glycolysis?",
							"options": ["(A) PFK", "(B) Amylase", "(C) Pepsin", "(D) Lipase"],
							"correct_answer": "(A) PFK",
							"marks": 5,
							"difficulty": "Easy",
							"solution": "Phosphofructokinase is the key regulatory enzyme.",
						},
						{
							"question_number": "2",
							"question": "What is the net yield of ATP per glucose?",
							"options": ["(A) 2 ATP", "(B) 4 ATP", "(C) 32 ATP", "(D) 36 ATP"],
							"correct_answer": "(A) 2 ATP",
							"marks": 5,
							"difficulty": "Medium",
							"solution": "2 ATP net gain.",
						},
					],
				},
				{
					"section_name": "Section B",
					"title": "Short Answer Questions",
					"total_marks": 10,
					"questions": [
						{
							"question_number": "3",
							"question": "Explain why glycolysis is considered an anaerobic pathway.",
							"correct_answer": "It does not require oxygen.",
							"marks": 10,
							"difficulty": "Medium",
							"solution": "Glycolysis proceeds without molecular oxygen.",
						},
					],
				},
			],
		}

		with patch("lms.lms.ai.ai_service.requests.post") as mock_post:
			mock_post.return_value.status_code = 200
			mock_post.return_value.json.return_value = {
				"message": {"content": json.dumps(mock_paper)},
				"prompt_eval_count": 150,
				"eval_count": 200,
			}

			custom_sections = [
				{"name": "Section A", "title": "MCQs", "type": "MCQ", "count": 2, "marks_each": 5, "total": 10},
				{"name": "Section B", "title": "Short Answer", "type": "Short Answer", "count": 1, "marks_each": 10, "total": 10},
			]

			paper = generate_question_paper(
				course=self.course,
				total_marks=20,
				duration="1 Hour",
				sections_config=custom_sections,
				difficulty_distribution={"easy": 50, "medium": 50, "hard": 0},
				mode="Chapter-Based",
			)

			self.assertEqual(paper["total_marks"], 20)
			self.assertEqual(paper["duration"], "1 Hour")
			self.assertTrue(paper["validation"]["is_valid"])
			self.assertEqual(paper["validation"]["calculated_total_marks"], 20)
			self.assertEqual(len(paper["sections"]), 2)
