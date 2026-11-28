# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import io
import json
import os
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET
from unittest.mock import patch, MagicMock

import frappe
from frappe.tests.utils import FrappeTestCase

from lms.lms.ai.document_extractor import (
	extract_structured_docx,
	extract_structured_pdf,
	extract_structured_pptx,
	validate_and_extract_document,
)
from lms.lms.ai.rag_engine import (
	BM25Retriever,
	create_chunks_from_content,
	retrieve_relevant_course_content,
)
from lms.lms.ai.quiz_generator import generate_quiz, build_quiz_system_prompt
from lms.lms.ai.question_paper_generator import generate_question_paper
from lms.lms.ai.question_validator import _run_deterministic_checks, _find_duplicate_excluding_self


class TestGroundedRagQuizAndPaper(FrappeTestCase):
	"""Comprehensive test suite for Content-Grounded RAG AI Quiz & Question Paper generation."""

	def setUp(self):
		self.temp_dir = tempfile.mkdtemp()

	def tearDown(self):
		import shutil
		if os.path.exists(self.temp_dir):
			shutil.rmtree(self.temp_dir)

	# -------------------------------------------------------------
	# 1. Document Extraction Tests: DOCX, PPTX, PDF, Corrupted/Empty
	# -------------------------------------------------------------
	def test_01_docx_extraction_with_headings_and_tables(self):
		"""Verify DOCX extraction preserves paragraphs, headings, and markdown tables."""
		docx_path = os.path.join(self.temp_dir, "science_notes.docx")
		with zipfile.ZipFile(docx_path, "w") as zf:
			doc_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
			<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
				<w:body>
					<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Chemical Reactions and Equations</w:t></w:r></w:p>
					<w:p><w:r><w:t>A chemical reaction involves the breaking and making of bonds between atoms.</w:t></w:r></w:p>
					<w:tbl>
						<w:tr><w:tc><w:p><w:r><w:t>Reactants</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Products</w:t></w:r></w:p></w:tc></w:tr>
						<w:tr><w:tc><w:p><w:r><w:t>Hydrogen + Oxygen</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Water (H2O)</w:t></w:r></w:p></w:tc></w:tr>
					</w:tbl>
				</w:body>
			</w:document>"""
			zf.writestr("word/document.xml", doc_xml)

		res = extract_structured_docx(docx_path)
		self.assertIn("# Chemical Reactions and Equations", res["text"])
		self.assertIn("breaking and making of bonds", res["text"])
		self.assertIn("| Reactants | Products |", res["text"])
		self.assertIn("| Hydrogen + Oxygen | Water (H2O) |", res["text"])
		self.assertIsNone(res["error"])

	def test_02_pptx_extraction_with_slides_and_notes(self):
		"""Verify PPTX extraction extracts slide titles, bullets, and speaker notes."""
		pptx_path = os.path.join(self.temp_dir, "lesson_slides.pptx")
		with zipfile.ZipFile(pptx_path, "w") as zf:
			slide1_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
			<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
			       xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
				<p:cSld><p:spTree>
					<p:sp>
						<p:nvSpPr><p:cNvSpPr><p:ph type="title"/></p:cNvSpPr></p:nvSpPr>
						<p:txBody><a:p><a:r><a:t>Photosynthesis Overview</a:t></a:r></a:p></p:txBody>
					</p:sp>
					<p:sp>
						<p:txBody><a:p><a:r><a:t>Plants convert sunlight, carbon dioxide, and water into glucose and oxygen.</a:t></a:r></a:p></p:txBody>
					</p:sp>
				</p:spTree></p:cSld>
			</p:sld>"""
			notes1_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
			<p:notes xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
			         xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
				<p:cSld><p:spTree>
					<p:sp><p:txBody><a:p><a:r><a:t>Emphasize chlorophyll role in chloroplasts during lecture.</a:t></a:r></a:p></p:txBody></p:sp>
				</p:spTree></p:cSld>
			</p:notes>"""
			zf.writestr("ppt/slides/slide1.xml", slide1_xml)
			zf.writestr("ppt/notesSlides/notesSlide1.xml", notes1_xml)

		res = extract_structured_pptx(pptx_path)
		self.assertIn("[Slide 1: Photosynthesis Overview]", res["text"])
		self.assertIn("convert sunlight, carbon dioxide", res["text"])
		self.assertIn("chlorophyll role in chloroplasts", res["text"])
		self.assertEqual(len(res["slides"]), 1)

	def test_03_empty_corrupted_and_unsupported_documents(self):
		"""Verify document extractor handles empty, corrupted, or unsupported files with clear errors."""
		# 1. Empty file (0 bytes)
		empty_path = os.path.join(self.temp_dir, "empty.docx")
		with open(empty_path, "w") as f:
			pass
		with self.assertRaises(ValueError) as cm:
			validate_and_extract_document(empty_path)
		self.assertIn("empty", str(cm.exception).lower())

		# 2. Corrupted file (invalid zip)
		corrupt_path = os.path.join(self.temp_dir, "corrupt.docx")
		with open(corrupt_path, "wb") as f:
			f.write(b"not a real zip file content")
		res = extract_structured_docx(corrupt_path)
		self.assertIn("corrupted", res["error"].lower())

		# 3. Unsupported file extension
		unsupported_path = os.path.join(self.temp_dir, "document.exe")
		with open(unsupported_path, "wb") as f:
			f.write(b"binary payload")
		with self.assertRaises(ValueError) as cm:
			validate_and_extract_document(unsupported_path)
		self.assertIn("unsupported file format", str(cm.exception).lower())

	def test_04_scanned_pdf_detection(self):
		"""Verify extractor identifies scanned PDFs with no selectable text."""
		dummy_pdf = os.path.join(self.temp_dir, "scanned_doc.pdf")
		# Minimal PDF binary with 0 text
		with open(dummy_pdf, "wb") as f:
			f.write(b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n3 0 obj\n<< /Type /Page /Parent 2 0 R >>\nendobj\nxref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \ntrailer\n<< /Size 4 /Root 1 0 R >>\nstartxref\n164\n%%EOF")

		res = extract_structured_pdf(dummy_pdf)
		self.assertTrue(res["is_scanned"] or res.get("text") == "")

	# -------------------------------------------------------------
	# 2. RAG Chunking, Embeddings & Course Isolation Tests
	# -------------------------------------------------------------
	def test_05_rag_chunking_with_provenance_metadata(self):
		"""Verify content chunks retain course, chapter, source document, and page references."""
		sample_text = """[Page 1]
# Newton's First Law of Motion
An object remains in a state of rest or of uniform motion in a straight line unless acted upon by an external unbalanced force.

[Page 2]
## Inertia and Mass
Inertia is the natural tendency of an object to resist a change in its state of motion or of rest. The mass of an object is a quantitative measure of its inertia."""

		chunks = create_chunks_from_content(
			content_text=sample_text,
			course="physics-101",
			course_title="Class 9 Physics",
			chapter="motion-laws",
			chapter_title="Laws of Motion",
			lesson="first-law",
			lesson_title="Newton's First Law",
			source_doc="Class 9 Physics Textbook.pdf",
			source_type="file",
		)

		self.assertGreaterEqual(len(chunks), 1)
		chunk = chunks[0]
		self.assertEqual(chunk["course"], "physics-101")
		self.assertEqual(chunk["chapter"], "motion-laws")
		self.assertEqual(chunk["source_doc"], "Class 9 Physics Textbook.pdf")
		self.assertIn("Page", chunk["source_page"])
		self.assertIn("external unbalanced force", chunk["text"])

	def test_06_rag_strict_course_isolation(self):
		"""Verify RAG retrieval NEVER leaks content from an unrelated course."""
		course_a_chunks = create_chunks_from_content(
			content_text="Photosynthesis occurs in chloroplasts using chlorophyll, water, and carbon dioxide.",
			course="class-10-biology",
			course_title="Class 10 Biology",
			source_doc="Biology Unit 1.pdf",
		)
		course_b_chunks = create_chunks_from_content(
			content_text="Python list comprehensions provide a concise way to create lists using square brackets.",
			course="python-fullstack",
			course_title="Python Full Stack",
			source_doc="Python Guide.docx",
		)

		all_chunks = course_a_chunks + course_b_chunks
		retriever = BM25Retriever()
		retriever.fit(all_chunks)

		# Search in Biology course for a programming term or biology term
		res_biology = retrieve_relevant_course_content(
			query="list comprehensions and programming syntax",
			course="class-10-biology",
			retriever=retriever,
			all_chunks=all_chunks,
		)

		# Every retrieved chunk must strictly belong to class-10-biology
		for c in res_biology["chunks"]:
			self.assertEqual(c["course"], "class-10-biology")
			self.assertNotIn("Python list comprehensions", c["text"])

	def test_07_bm25_semantic_relevance_ranking(self):
		"""Verify BM25 ranks topically matching chunks higher than generic chunks."""
		c1 = {"text": "Cellular respiration produces ATP in the mitochondria of animal and plant cells.", "course": "bio", "word_count": 12}
		c2 = {"text": "Mendelian genetics studies the inheritance of dominant and recessive alleles.", "course": "bio", "word_count": 10}
		c3 = {"text": "Ecosystem energy flows from primary producers to apex predators in trophic levels.", "course": "bio", "word_count": 12}

		retriever = BM25Retriever()
		retriever.fit([c1, c2, c3])

		score_mito = retriever.score("mitochondria ATP cellular respiration", 0)
		score_genetics = retriever.score("mitochondria ATP cellular respiration", 1)
		self.assertGreater(score_mito, score_genetics)

	# -------------------------------------------------------------
	# 3. Grounded AI Quiz & Question Paper Generation Tests
	# -------------------------------------------------------------
	@patch("lms.lms.ai.quiz_generator.call_openai_json")
	@patch("lms.lms.ai.quiz_generator.extract_chapter_content")
	def test_08_grounded_quiz_generation_with_source_citations(self, mock_extract, mock_ai):
		"""Verify quiz generation includes verified source citations and exactly 4 options."""
		mock_extract.return_value = {
			"name": "chapter-acid-bases",
			"title": "Acids, Bases and Salts",
			"course": "class-10-chemistry",
			"content": """[Page 5]
# Acids and Bases
Acids turn blue litmus paper red, while bases turn red litmus blue.
When an acid reacts with a metal, hydrogen gas is evolved and a salt is formed.""",
			"insufficient": False,
		}

		mock_ai.return_value = {
			"title": "Acids and Bases Assessment",
			"questions": [
				{
					"question": "What is produced when an acid reacts with a reactive metal?",
					"options": ["Hydrogen gas and salt", "Carbon dioxide and water", "Oxygen gas and alkali", "Nitrogen gas and oxide"],
					"answer_index": 0,
					"correct_answer": "Hydrogen gas and salt",
					"explanation": "According to the textbook on Page 5, acid reaction with metals evolves hydrogen gas and forms a salt.",
					"difficulty": "Easy",
					"topic": "Acids and Bases",
					"source_passage": "When an acid reacts with a metal, hydrogen gas is evolved and a salt is formed.",
				}
			],
		}

		res = generate_quiz(course="class-10-chemistry", chapter="chapter-acid-bases", num_questions=1)
		self.assertEqual(len(res["questions"]), 1)
		q = res["questions"][0]
		self.assertEqual(len(q["options"]), 4)
		self.assertEqual(q["answer_index"], 0)
		self.assertEqual(q["correct_answer"], "Hydrogen gas and salt")
		self.assertIn("source_passage", q)
		self.assertIn("hydrogen gas is evolved", q["source_passage"])
		self.assertEqual(q["source_doc"], "Acids, Bases and Salts")

	@patch("lms.lms.ai.question_paper_generator.call_openai_json")
	@patch("lms.lms.ai.question_paper_generator.extract_course_content")
	def test_09_grounded_question_paper_with_exact_marks_and_numbering(self, mock_extract, mock_ai):
		"""Verify generated question paper maintains continuous numbering and exact total marks."""
		mock_extract.return_value = {
			"name": "class-10-science",
			"title": "Class 10 Science",
			"content": "Comprehensive syllabus on Chemical Reactions, Life Processes, and Electricity.",
			"chapters": [{"name": "ch1", "title": "Chemical Reactions"}, {"name": "ch2", "title": "Life Processes"}],
		}

		mock_ai.return_value = {
			"sections": [
				{
					"section_name": "Section A",
					"title": "Multiple Choice Questions",
					"total_marks": 2,
					"questions": [
						{"question": "Q1 text", "marks": 1, "difficulty": "Easy", "options": ["A", "B", "C", "D"], "answer_index": 0},
						{"question": "Q2 text", "marks": 1, "difficulty": "Medium", "options": ["A", "B", "C", "D"], "answer_index": 1},
					],
				},
				{
					"section_name": "Section B",
					"title": "Short Answer Questions",
					"total_marks": 3,
					"questions": [
						{"question": "Q3 text", "marks": 3, "difficulty": "Hard", "solution": "Step by step proof."},
					],
				},
			]
		}

		res = generate_question_paper(
			course="class-10-science",
			total_marks=5,
			duration="1 Hour",
			mode="Chapter-Based",
		)

		self.assertEqual(res["total_marks"], 5)
		all_q = [q for s in res["sections"] for q in s.get("questions", [])]
		self.assertEqual(len(all_q), 3)
		self.assertEqual([q["question_number"] for q in all_q], ["1", "2", "3"])
		self.assertEqual(all_q[0]["course"], "class-10-science")
		self.assertTrue(all_q[0].get("source_doc"))

	def test_10_insufficient_content_warning(self):
		"""Verify quiz generator warns or reports limitation when content is missing/insufficient."""
		res = generate_quiz(course="non-existent-course", chapter="empty-chapter", num_questions=5, mode="Chapter-Based")
		self.assertTrue(res.get("is_insufficient") or res.get("warning") or len(res.get("questions", [])) == 0)

	def test_11_deterministic_validation_checks(self):
		"""Verify deterministic validator catches invalid options, duplicates, and missing answers."""
		# 1. Invalid option count (< 2)
		invalid_q = {
			"question": "What is the capital of France?",
			"type": "Choices",
			"multiple": 0,
			"difficulty": "Easy",
			"marks": 1,
			"options": ["Paris"],
			"correct_answers": ["Paris"],
			"possibilities": [],
			"explanation": "Paris is the capital.",
		}
		det_res = _run_deterministic_checks(invalid_q)
		self.assertIn("No Valid Answer", det_res.get("correct_answer_verification", ""))
		self.assertTrue(any(iss["scenario"] == "missing_options" for iss in det_res["issues"]))

		# 2. Marked answer not in options
		mismatched_q = {
			"question": "Which gas is released during photosynthesis?",
			"type": "Choices",
			"multiple": 0,
			"difficulty": "Easy",
			"marks": 1,
			"options": ["Nitrogen", "Carbon Dioxide", "Hydrogen"],
			"correct_answers": ["Oxygen"],
			"possibilities": [],
			"explanation": "Oxygen is evolved.",
		}
		det_res2 = _run_deterministic_checks(mismatched_q)
		self.assertEqual(det_res2.get("correct_answer_verification"), "Mismatch")
		self.assertTrue(any(iss["scenario"] == "incorrect_answer_key" for iss in det_res2["issues"]))
