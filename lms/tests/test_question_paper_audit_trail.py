# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from lms.lms.ai.ai_assessment_api import (
	api_archive_question_paper,
	api_delete_question_paper,
	api_download_paper_pdf,
	api_get_paper_audit_dashboard,
	api_get_paper_html_preview,
	api_get_question_paper,
	api_publish_assessment,
	api_save_question_paper,
)
from lms.lms.ai.question_paper_generator import generate_question_paper


class TestQuestionPaperAuditTrail(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")

		if not frappe.db.exists("LMS Course", "test-audit-course"):
			c = frappe.new_doc("LMS Course")
			c.title = "Test Audit Course"
			c.short_introduction = "Chemistry & Physics fundamentals."
			c.description = "Acids, bases, salts, and thermodynamics."
			c.published = 1
			c.append("instructors", {"instructor": "Administrator"})
			c.insert(ignore_permissions=True)
		cls.course = "test-audit-course"

		ch = frappe.new_doc("Course Chapter")
		ch.title = "Acids Bases and Salts"
		ch.course = cls.course
		ch.insert(ignore_permissions=True)
		cls.chapter = ch.name

		lesson = frappe.new_doc("Course Lesson")
		lesson.title = "Acids and Bases"
		lesson.chapter = cls.chapter
		lesson.course = cls.course
		lesson.body = "Acids turn blue litmus red and have pH below 7. Bases turn red litmus blue."
		lesson.insert(ignore_permissions=True)

		cls.student_email = "audit_student@example.com"
		if not frappe.db.exists("User", cls.student_email):
			u = frappe.new_doc("User")
			u.email = cls.student_email
			u.first_name = "Audit Student"
			u.send_welcome_email = 0
			u.append("roles", {"role": "LMS Student"})
			u.insert(ignore_permissions=True)

		cls.teacher_email = "audit_teacher@example.com"
		if not frappe.db.exists("User", cls.teacher_email):
			u = frappe.new_doc("User")
			u.email = cls.teacher_email
			u.first_name = "Audit Teacher"
			u.send_welcome_email = 0
			u.append("roles", {"role": "Course Creator"})
			u.append("roles", {"role": "Instructor"})
			u.insert(ignore_permissions=True)

		cls.principal_email = "audit_principal@example.com"
		if not frappe.db.exists("User", cls.principal_email):
			u = frappe.new_doc("User")
			u.email = cls.principal_email
			u.first_name = "Audit Principal"
			u.send_welcome_email = 0
			u.append("roles", {"role": "Principal"})
			u.insert(ignore_permissions=True)

		frappe.db.commit()

	def setUp(self):
		frappe.set_user("Administrator")
		self._papers = []

	def tearDown(self):
		frappe.set_user("Administrator")
		for p in self._papers:
			if frappe.db.exists("AI Question Paper", p):
				doc = frappe.get_doc("AI Question Paper", p)
				doc.flags.audit_already_logged = True
				frappe.delete_doc("AI Question Paper", p, force=True, ignore_permissions=True)
		frappe.db.commit()

	def _create_sample_paper(self, examination_date=None):
		paper = generate_question_paper(
			academic_year="2026-27",
			class_level="Class 10",
			subject="Chemistry",
			course=self.course,
			selected_chapters=[self.chapter],
			total_marks=20,
			examination_date=examination_date,
		)
		saved = api_save_question_paper(paper, action="Draft")
		self._papers.append(saved["name"])
		return saved["name"]

	def test_01_lifecycle_audit_events_recorded_and_retained_after_delete(self):
		"""Generation, preview, download, modification, regeneration, archive, and delete are all logged and retained."""
		frappe.set_user(self.teacher_email)
		paper_name = self._create_sample_paper()

		# Preview HTML
		html = api_get_paper_html_preview(paper_name, doc_type="question_paper")
		self.assertIn("QUESTION PAPER", html)

		# Download PDF
		api_download_paper_pdf(paper_name, doc_type="question_paper")
		self.assertEqual(frappe.local.response.type, "pdf")
		self.assertIn("no-store", frappe.local.response.headers.get("Cache-Control", ""))

		# Modify & Regenerate
		loaded = api_get_question_paper(paper_name)
		loaded["instructions"] = "Updated instructions v2"
		mod_res = api_save_question_paper(loaded, action="Draft")
		self.assertGreaterEqual(mod_res["version"], 2)

		loaded["is_regeneration"] = True
		loaded["instructions"] = "Regenerated instructions v3"
		regen_res = api_save_question_paper(loaded, action="Draft")
		self.assertGreaterEqual(regen_res["version"], 3)

		# Archive & Delete
		api_archive_question_paper(paper_name)
		self.assertEqual(frappe.db.get_value("AI Question Paper", paper_name, "is_archived"), 1)
		api_delete_question_paper(paper_name)
		self.assertFalse(frappe.db.exists("AI Question Paper", paper_name))

		# Audit records MUST survive paper deletion
		frappe.set_user(self.principal_email)
		dash = api_get_paper_audit_dashboard()
		paper_actions = {l["action"] for l in dash["logs"] if l["question_paper"] == paper_name}
		for expected in ("Previewed", "Downloaded", "Modified", "Regenerated", "Archived", "Deleted"):
			self.assertIn(expected, paper_actions)
		self.assertGreaterEqual(dash["summary"]["total_generated"], 1)
		self.assertGreaterEqual(dash["summary"]["total_downloads"], 1)

	def test_02_unauthorized_access_blocked_and_audited(self):
		"""Students cannot access unpublished papers, answer keys, future exams, or raw DocType."""
		frappe.set_user("Administrator")
		paper_name = self._create_sample_paper(examination_date=add_days(today(), 5))

		# Raw DocType read denied for student
		self.assertFalse(frappe.has_permission("AI Question Paper", "read", user=self.student_email))

		frappe.set_user(self.student_email)
		# Unpublished Draft paper blocked
		with self.assertRaises(frappe.PermissionError):
			api_download_paper_pdf(paper_name, doc_type="question_paper")

		# Answer key blocked
		with self.assertRaises(frappe.PermissionError):
			api_download_paper_pdf(paper_name, doc_type="answer_key")

		# Even when published, future examination_date blocks student access
		frappe.set_user(self.principal_email)
		api_publish_assessment("AI Question Paper", paper_name)

		frappe.set_user(self.student_email)
		with self.assertRaises(frappe.PermissionError):
			api_get_question_paper(paper_name)

		# Move exam date to today -> student can view question_paper (answers stripped), but STILL blocked from answer_key
		frappe.set_user("Administrator")
		frappe.db.set_value("AI Question Paper", paper_name, "examination_date", today())
		frappe.db.commit()

		frappe.set_user(self.student_email)
		stu_paper = api_get_question_paper(paper_name)
		first_q = stu_paper["sections"][0]["questions"][0]
		self.assertNotIn("correct_answer", first_q)
		self.assertNotIn("solution", first_q)

		with self.assertRaises(frappe.PermissionError):
			api_download_paper_pdf(paper_name, doc_type="detailed_solutions")

		# Verify unauthorized attempts were logged
		frappe.set_user(self.principal_email)
		dash = api_get_paper_audit_dashboard(action="Unauthorized Access Attempted")
		unauth_users = [l["user"] for l in dash["unauthorized_logs"] if l["question_paper"] == paper_name]
		self.assertIn(self.student_email, unauth_users)
		self.assertGreaterEqual(dash["summary"]["unauthorized_attempts"], 3)

	def test_03_audit_logs_immutable_and_dashboard_restricted(self):
		"""Ordinary users cannot access dashboard or modify/delete audit logs; even admins cannot edit/delete audit logs."""
		frappe.set_user("Administrator")
		paper_name = self._create_sample_paper()
		api_download_paper_pdf(paper_name, doc_type="question_paper")

		# Ordinary teacher & student blocked from audit dashboard
		frappe.set_user(self.student_email)
		with self.assertRaises(frappe.PermissionError):
			api_get_paper_audit_dashboard()

		frappe.set_user(self.teacher_email)
		with self.assertRaises(frappe.PermissionError):
			api_get_paper_audit_dashboard()

		# Immutability check
		frappe.set_user("Administrator")
		log_name = frappe.db.get_value("Question Paper Audit Log", {"question_paper": paper_name}, "name")
		log_doc = frappe.get_doc("Question Paper Audit Log", log_name)
		log_doc.details = "Tampered details"
		with self.assertRaises(frappe.PermissionError):
			log_doc.save(ignore_permissions=True)

		with self.assertRaises(frappe.PermissionError):
			frappe.delete_doc("Question Paper Audit Log", log_name, ignore_permissions=True)

		# Date & user filters work
		dash_filtered = api_get_paper_audit_dashboard(
			from_date=today(),
			to_date=today(),
			user="Administrator",
			action="Downloaded",
		)
		self.assertGreaterEqual(len(dash_filtered["user_download_history"]), 1)
		self.assertGreaterEqual(len(dash_filtered["date_activity"]), 1)
		self.assertGreaterEqual(len(dash_filtered["paper_access_history"]), 1)
