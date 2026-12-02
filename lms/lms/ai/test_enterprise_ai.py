# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

from __future__ import annotations

import json
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from lms.lms.ai import (
	enterprise_api,
	enterprise_assessment_service,
	multimodal_extractor,
	pdf_generator,
	provider_capabilities,
	question_taxonomy,
	vision_service,
)


def _make_user(email: str, roles: list[str]) -> str:
	if frappe.db.exists("User", email):
		return email
	u = frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": email.split("@")[0].title(),
			"enabled": 1,
			"user_type": "System User",
		}
	)
	for r in roles:
		if frappe.db.exists("Role", r):
			u.append("roles", {"role": r})
	u.insert(ignore_permissions=True)
	return u.name


class TestEnterpriseAIAssessment(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.teacher = _make_user("ai_ent_teacher@example.com", ["Instructor", "Course Creator"])
		cls.principal = _make_user("ai_ent_principal@example.com", ["Principal"])

		frappe.set_user(cls.principal)
		cls.course = frappe.get_doc(
			{
				"doctype": "LMS Course",
				"title": "Enterprise AI Test Course",
				"short_introduction": "Thermodynamics and Circuit Diagrams",
				"description": "Course covering heat engines, Carnot cycle diagrams, and Ohm's law circuits.",
				"published": 1,
				"instructors": [{"instructor": cls.teacher}],
			}
		).insert(ignore_permissions=True)

		cls.chapter = frappe.get_doc(
			{
				"doctype": "Course Chapter",
				"title": "Heat Engines & Circuits",
				"course": cls.course.name,
			}
		).insert(ignore_permissions=True)

		cls.lesson = frappe.get_doc(
			{
				"doctype": "Course Lesson",
				"title": "Carnot Cycle & Ohm's Law",
				"chapter": cls.chapter.name,
				"course": cls.course.name,
				"body": (
					"<p>The Carnot cycle consists of two isothermal and two adiabatic processes. "
					"Ohm's law states V = I * R where V is voltage, I is current, and R is resistance.</p>"
				),
			}
		).insert(ignore_permissions=True)

		# Ensure chapter links to lesson and course links to chapter
		cls.chapter.reload()
		cls.chapter.append("lessons", {"lesson": cls.lesson.name})
		cls.chapter.save(ignore_permissions=True)
		cls.course.reload()
		cls.course.append("chapters", {"chapter": cls.chapter.name})
		cls.course.save(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_01_multimodal_docx_pptx_extraction(self):
		fake_png = b"\x89PNG\r\n\x1a\n" + b"0" * 600
		with tempfile.TemporaryDirectory() as tmp:
			docx_path = Path(tmp) / "notes.docx"
			with zipfile.ZipFile(docx_path, "w") as zf:
				zf.writestr(
					"word/document.xml",
					'<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
					"<w:body><w:p><w:r><w:t>Carnot efficiency formula</w:t></w:r></w:p></w:body></w:document>",
				)
				zf.writestr("word/media/diagram1.png", fake_png)

			res_docx = multimodal_extractor.extract_multimodal_docx(str(docx_path), "notes.docx")
			self.assertIn("Carnot efficiency formula", res_docx["text"])
			self.assertEqual(len(res_docx["images"]), 1)

			pptx_path = Path(tmp) / "slides.pptx"
			with zipfile.ZipFile(pptx_path, "w") as zf:
				zf.writestr(
					"ppt/slides/slide1.xml",
					'<?xml version="1.0"?><p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
					'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
					"<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>Ohm Law Circuit</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>",
				)
				zf.writestr("ppt/media/chart1.png", fake_png)

			res_pptx = multimodal_extractor.extract_multimodal_pptx(str(pptx_path), "slides.pptx")
			self.assertIn("Ohm Law Circuit", res_pptx["text"])
			self.assertEqual(len(res_pptx["images"]), 1)

	def test_02_provider_capability_matrix_and_vision(self):
		self.assertFalse(provider_capabilities.model_supports_vision("Ollama", "llama3.2"))
		self.assertTrue(provider_capabilities.model_supports_vision("Ollama", "llava:latest"))
		self.assertTrue(provider_capabilities.model_supports_vision("Gemini", "gemini-2.5-flash"))

		matrix = provider_capabilities.get_provider_capability_matrix()
		self.assertEqual(len(matrix["providers"]), 4)

		# Create a temporary PNG in public/files for vision test
		site_files = Path(frappe.get_site_path("public", "files"))
		site_files.mkdir(parents=True, exist_ok=True)
		img_path = site_files / "test_circuit_vis.png"
		img_path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 600)

		with patch(
			"lms.lms.ai.vision_service.resolve_capability_provider",
			return_value={"provider": "Gemini", "model": "gemini-2.5-flash", "vision_understanding": True},
		), patch(
			"lms.lms.ai.vision_service._call_gemini_vision",
			return_value=json.dumps(
				{
					"visual_type": "Circuit Diagram",
					"detected_labels": ["Resistor R1", "Battery 12V"],
					"educational_summary": "Series circuit showing a 12V battery and resistor R1.",
					"key_concepts": ["Ohm's Law", "Current"],
				}
			),
		):
			va = vision_service.analyze_visual_asset("/files/test_circuit_vis.png", context_hint="Ohm's Law")
			self.assertEqual(va["visual_type"], "Circuit Diagram")
			self.assertIn("Resistor R1", va["detected_labels"])

	def test_03_taxonomy_and_blueprint_validation(self):
		meta = question_taxonomy.get_taxonomy_metadata()
		self.assertEqual(len(meta["question_types"]), 17)
		self.assertEqual(len(meta["cognitive_levels"]), 6)

		valid_bp = {
			"title": "Midterm Exam",
			"course": self.course.name,
			"total_marks": 20,
			"sections": [
				{"title": "Section A", "question_count": 5, "marks_per_question": 2, "question_type": "Multiple Choice"},
				{"title": "Section B", "question_count": 2, "marks_per_question": 5, "question_type": "Short Answer"},
			],
			"difficulty_distribution": {"Easy": 30, "Medium": 50, "Hard": 20},
			"cognitive_distribution": {"Remember": 20, "Understand": 30, "Apply": 30, "Analyse": 20, "Evaluate": 0, "Create": 0},
		}
		self.assertTrue(question_taxonomy.validate_examination_blueprint(valid_bp)["valid"])

		bad_bp = dict(valid_bp, total_marks=50)
		self.assertFalse(question_taxonomy.validate_examination_blueprint(bad_bp)["valid"])

	def test_04_enterprise_quiz_qa_and_review_workflow(self):
		frappe.set_user(self.teacher)
		fake_ai_response = {
			"content": json.dumps(
				{
					"questions": [
						{
							"question": "In the Carnot cycle, how many isothermal processes occur?",
							"question_subtype": "Multiple Choice",
							"cognitive_level": "Understand",
							"difficulty": "Easy",
							"marks": 2,
							"options": ["Two", "One", "Three", "Four"],
							"correct_answer": "Two",
							"explanation": "The Carnot cycle consists of two isothermal and two adiabatic processes.",
							"source_reference": "Carnot Cycle & Ohm's Law",
							"image_url": "",
						},
						{
							"question": "In the Carnot cycle, how many isothermal processes occur?",  # Duplicate stem
							"question_subtype": "Multiple Choice",
							"cognitive_level": "Understand",
							"difficulty": "Easy",
							"marks": 2,
							"options": ["Two", "One", "Three", "Four"],
							"correct_answer": "Two",
							"explanation": "Duplicate",
						},
						{
							"question": "Interpret the diagram without attaching an image.",
							"question_subtype": "Diagram-Based",
							"cognitive_level": "Analyse",
							"difficulty": "Hard",
							"marks": 5,
							"options": [],
							"correct_answer": "N/A",
							"explanation": "Short",
							"image_url": "",
						},
					]
				}
			)
		}

		with patch("lms.lms.ai.enterprise_assessment_service.call_ai_service", return_value=fake_ai_response):
			res = enterprise_api.api_generate_enterprise_quiz(
				course=self.course.name,
				question_count=3,
				question_types=["Multiple Choice", "Diagram-Based"],
				cognitive_levels=["Understand", "Analyse"],
			)

		# Duplicate stem filtered out -> 2 questions created
		self.assertEqual(res["generated_count"], 2)
		q1 = res["questions"][0]
		q2 = res["questions"][1]

		# Diagram-Based question without image MUST be flagged Needs Review
		self.assertFalse(q2["image_consistency_ok"])
		self.assertEqual(q2["validation_status"], "Needs Review")

		# Teacher reviews and publishes q1
		pub = enterprise_api.api_review_and_publish_question(
			question_name=q1["name"],
			action="publish",
			remarks="Verified against Carnot cycle lesson.",
		)
		self.assertEqual(pub["approval_status"], "Approved")
		self.assertEqual(pub["validation_status"], "Validated")

	def test_05_image_preserving_paper_html(self):
		paper = frappe.get_doc(
			{
				"doctype": "AI Question Paper",
				"title": "Visual Physics Paper",
				"course": self.course.name,
				"total_marks": 10,
				"duration": "1 Hour",
				"sections": [
					{
						"section_name": "Section A",
						"title": "Section A",
						"questions_count": 2,
						"marks_per_question": 5,
						"total_marks": 10,
						"questions_data": json.dumps(
							[
								{
									"question": "Identify Resistor R1 in the circuit diagram.",
									"marks": 5,
									"image_url": "/files/test_circuit_vis.png",
									"answer": "R1 is connected in series with the 12V battery.",
								}
							]
						),
					}
				],
			}
		).insert(ignore_permissions=True)

		html = pdf_generator.get_paper_html(paper.name, doc_type="question_paper")
		self.assertIn("/files/test_circuit_vis.png", html)
		self.assertIn("Question Diagram", html)

	def test_06_diagram_svg_sanitization_and_attachment(self):
		from lms.lms.ai.diagram_helper import attach_diagrams_to_questions

		qs = [
			{
				"question": "Trace the flowchart shown below.",
				"diagram_svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100"><script>alert(1)</script><rect x="10" y="10" width="80" height="40" onclick="alert(2)"/></svg>',
			}
		]
		attach_diagrams_to_questions(qs, course=self.course.name)
		self.assertTrue(qs[0].get("image_url", "").endswith(".svg"))
		svg_file = Path(frappe.get_site_path("public", "files", qs[0]["image_url"].split("/files/")[1]))
		content = svg_file.read_text()
		self.assertNotIn("<script", content)
		self.assertNotIn("onclick", content)
