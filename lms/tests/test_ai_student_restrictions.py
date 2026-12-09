# Copyright (c) 2026, Izensphere and Contributors
# See license.txt

import frappe

from lms.lms.ai.ai_assessment_api import (
	api_check_ollama_status,
	api_generate_mcqs_with_quality_validation,
	api_generate_question_paper,
	api_generate_quiz,
	api_get_ai_config,
	api_get_generation_history,
	api_list_question_papers,
	api_regenerate_question,
	api_save_ai_settings,
)
from lms.lms.ai.enterprise_api import api_generate_enterprise_paper
from lms.lms.ai.previous_year_api import api_upload_previous_year_paper
from lms.lms.ai.student_practice_api import api_get_student_enrolled_courses
from lms.lms.test_helpers import BaseTestUtils


class TestAIStudentRestrictions(BaseTestUtils):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		self.inst_a = self._create_user("ai-sec-inst-a@example.com", "AI", "InstA", ["Instructor"])
		self.creator = self._create_user("ai-sec-creator@example.com", "AI", "Creator", ["Course Creator"])
		self.course_a = self._create_course(title="AI Sec Course A", instructor=self.inst_a.name)
		self.course_b = self._create_course(title="AI Sec Course B", instructor=self.creator.name)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def test_existing_student_accounts_cannot_generate_or_administer_ai(self):
		for student_email in ("jane.smith@example.com", "john.doe@example.com", "ash@ipp.com"):
			if not frappe.db.exists("User", student_email):
				continue
			frappe.set_user(student_email)

			with self.assertRaises(frappe.PermissionError):
				api_generate_quiz(course=self.course_a.name)
			with self.assertRaises(frappe.PermissionError):
				api_generate_mcqs_with_quality_validation(course=self.course_a.name, lesson="nonexistent")
			with self.assertRaises(frappe.PermissionError):
				api_generate_question_paper(course=self.course_a.name)
			with self.assertRaises(frappe.PermissionError):
				api_generate_enterprise_paper({"course": self.course_a.name})
			with self.assertRaises(frappe.PermissionError):
				api_regenerate_question(question_data={"question": "Q1"}, course=self.course_a.name)
			with self.assertRaises(frappe.PermissionError):
				api_get_generation_history()
			with self.assertRaises(frappe.PermissionError):
				api_get_ai_config()
			with self.assertRaises(frappe.PermissionError):
				api_save_ai_settings({"provider": "Ollama"})
			with self.assertRaises(frappe.PermissionError):
				api_check_ollama_status()
			with self.assertRaises(frappe.PermissionError):
				api_upload_previous_year_paper(course=self.course_a.name, subject="Science")

			# Student practice API remains accessible
			practice_courses = api_get_student_enrolled_courses()
			self.assertIsInstance(practice_courses, (list, dict))

	def test_instructor_course_scope_and_creator_paper_restriction(self):
		# Instructor A cannot generate for Course B (unassigned)
		frappe.set_user(self.inst_a.name)
		with self.assertRaises(frappe.PermissionError):
			api_generate_quiz(course=self.course_b.name)
		with self.assertRaises(frappe.PermissionError):
			api_generate_question_paper(course=self.course_b.name)
		with self.assertRaises(frappe.PermissionError):
			api_get_ai_config()

		# Course Creator cannot generate Question Papers by default or access AI config
		frappe.set_user(self.creator.name)
		with self.assertRaises(frappe.PermissionError):
			api_generate_question_paper(course=self.course_b.name)
		with self.assertRaises(frappe.PermissionError):
			api_get_ai_config()

	def test_principal_and_multirole_and_admin_permissions(self):
		# Principal: can list papers for review, CANNOT access AI provider credentials
		if frappe.db.exists("User", "principal@example.com"):
			frappe.set_user("principal@example.com")
			papers = api_list_question_papers()
			self.assertIsInstance(papers, (list, dict))
			with self.assertRaises(frappe.PermissionError):
				api_get_ai_config()

		# Multi-role user (vikasksmca2026@gmail.com has LMS Student + System Manager + Principal + Instructor)
		if frappe.db.exists("User", "vikasksmca2026@gmail.com"):
			frappe.set_user("vikasksmca2026@gmail.com")
			cfg = api_get_ai_config()
			self.assertIn("provider", cfg)

		# Administrator
		frappe.set_user("Administrator")
		cfg_admin = api_get_ai_config()
		self.assertIn("provider", cfg_admin)
