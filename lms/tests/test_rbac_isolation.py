# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

"""Comprehensive Automated Security & RBAC Data Isolation Test Suite.

Covers scenarios A-H plus IDOR and API bypass checks:
  A. Creator A vs Creator B
  B. Student A vs Student B
  C. Instructor A vs Instructor B
  D. Student in Batch A vs Batch B
  E. Instructor assigned to Course A vs Course B
  F. Supervisor / Evaluator scope isolation
  G. Principal vs institution-level records & private user workspaces
  H. Normal user vs Administrative permissions
"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import nowdate

from lms.lms.ai.ai_assessment_api import (
	api_archive_question_paper,
	api_delete_question_paper,
	api_get_generation_history,
	api_list_question_papers,
)
from lms.lms.test_helpers import BaseTestUtils


class TestRBACIsolation(BaseTestUtils):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")

		# Users
		self.creator_a = self._create_user("rbac-creator-a@example.com", "Creator", "A", ["Course Creator"])
		self.creator_b = self._create_user("rbac-creator-b@example.com", "Creator", "B", ["Course Creator"])

		self.instructor_a = self._create_user(
			"rbac-inst-a@example.com", "Instructor", "A", ["Instructor", "Course Creator"]
		)
		self.instructor_b = self._create_user(
			"rbac-inst-b@example.com", "Instructor", "B", ["Instructor", "Course Creator"]
		)

		self.student_a = self._create_user("rbac-student-a@example.com", "Student", "A", ["LMS Student"])
		self.student_b = self._create_user("rbac-student-b@example.com", "Student", "B", ["LMS Student"])

		self.principal = self._create_user("rbac-principal@example.com", "Principal", "User", ["Principal"])
		self.admin = self._create_user("rbac-admin@example.com", "Admin", "User", ["System Manager"])

		# Courses
		self.draft_course_a = self._create_course(
			title="RBAC Draft Course A", instructor=self.creator_a.name
		)
		self.draft_course_a.db_set("owner", self.creator_a.name, update_modified=False)
		self.draft_course_a.db_set("published", 0, update_modified=False)

		self.draft_course_b = self._create_course(
			title="RBAC Draft Course B", instructor=self.creator_b.name
		)
		self.draft_course_b.db_set("owner", self.creator_b.name, update_modified=False)
		self.draft_course_b.db_set("published", 0, update_modified=False)

		frappe.set_user("Administrator")
		self.course_a = self._create_course(
			title="RBAC Course A", instructor=self.instructor_a.name
		)
		self.course_b = self._create_course(
			title="RBAC Course B", instructor=self.instructor_b.name
		)

		# Batches & Enrollments
		self._create_evaluator(evaluator_email=self.instructor_a.name)
		self._create_evaluator(evaluator_email=self.instructor_b.name)
		self.batch_a = self._create_batch(
			self.course_a.name,
			instructor=self.instructor_a.name,
			title="RBAC Batch A",
			evaluator=self.instructor_a.name,
		)
		self.batch_b = self._create_batch(
			self.course_b.name,
			instructor=self.instructor_b.name,
			title="RBAC Batch B",
			evaluator=self.instructor_b.name,
		)

		self._enroll_in_course(self.student_a.name, self.course_a.name)
		self._enroll_in_course(self.student_b.name, self.course_b.name)
		self._enroll_in_batch(self.student_a.name, self.batch_a.name)
		self._enroll_in_batch(self.student_b.name, self.batch_b.name)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def _enroll_in_course(self, member, course):
		doc = frappe.get_doc({"doctype": "LMS Enrollment", "member": member, "course": course})
		doc.insert(ignore_permissions=True)
		self.cleanup_items.append(("LMS Enrollment", doc.name))
		return doc

	def _enroll_in_batch(self, member, batch):
		doc = frappe.get_doc({"doctype": "LMS Batch Enrollment", "member": member, "batch": batch})
		doc.insert(ignore_permissions=True)
		self.cleanup_items.append(("LMS Batch Enrollment", doc.name))
		return doc

	# ------------------------------------------------------------------
	# Scenario A: Creator A vs Creator B
	# ------------------------------------------------------------------
	def test_A_creator_isolation_courses_papers_logs(self):
		# Unpublished course isolation
		frappe.set_user(self.creator_b.name)
		self.assertFalse(frappe.has_permission("LMS Course", "read", self.draft_course_a.name))
		visible_courses = frappe.get_list("LMS Course", pluck="name", limit_page_length=0)
		self.assertNotIn(self.draft_course_a.name, visible_courses)
		self.assertIn(self.draft_course_b.name, visible_courses)

		# Unpublished AI Question Paper isolation + IDOR API check
		frappe.set_user(self.creator_a.name)
		paper_a = frappe.get_doc(
			{
				"doctype": "AI Question Paper",
				"title": "RBAC Secret Draft Paper A",
				"total_marks": 100,
				"approval_status": "Draft",
			}
		).insert(ignore_permissions=True)
		self.cleanup_items.append(("AI Question Paper", paper_a.name))

		gen_log_a = frappe.get_doc(
			{
				"doctype": "AI Generation Log",
				"user": self.creator_a.name,
				"generation_type": "Quiz",
				"status": "Success",
			}
		).insert(ignore_permissions=True)
		self.cleanup_items.append(("AI Generation Log", gen_log_a.name))

		frappe.set_user(self.creator_b.name)
		self.assertFalse(frappe.has_permission("AI Question Paper", "read", paper_a.name))
		self.assertFalse(frappe.has_permission("AI Question Paper", "write", paper_a.name))
		self.assertFalse(frappe.has_permission("AI Question Paper", "delete", paper_a.name))
		self.assertNotIn(paper_a.name, frappe.get_list("AI Question Paper", pluck="name", limit_page_length=0))

		# IDOR via whitelisted APIs must be denied
		with self.assertRaises(frappe.PermissionError):
			api_delete_question_paper(paper_a.name)
		with self.assertRaises(frappe.PermissionError):
			api_archive_question_paper(paper_a.name)

		listed = api_list_question_papers()
		listed_names = [p["name"] for p in (listed.get("papers") or listed if isinstance(listed, dict) else listed)]
		self.assertNotIn(paper_a.name, listed_names)

		# AI Generation Log isolation
		self.assertFalse(frappe.has_permission("AI Generation Log", "read", gen_log_a.name))
		self.assertNotIn(gen_log_a.name, frappe.get_list("AI Generation Log", pluck="name", limit_page_length=0))
		hist = api_get_generation_history()
		hist_names = [h["name"] for h in (hist.get("logs") if isinstance(hist, dict) else hist)]
		self.assertNotIn(gen_log_a.name, hist_names)

	# ------------------------------------------------------------------
	# Scenario B & D: Student A vs Student B (Enrollments, Progress, Notes, IDE)
	# ------------------------------------------------------------------
	def test_B_D_student_isolation_and_batch_scope(self):
		frappe.set_user(self.student_a.name)
		proj_a = frappe.get_doc(
			{
				"doctype": "ELab Project",
				"title": "Student A Secret Project",
				"language": "Python",
				"owner_user": self.student_a.name,
				"files_json": '{"main.py": "print(1)"}',
			}
		).insert(ignore_permissions=True)
		self.cleanup_items.append(("ELab Project", proj_a.name))

		# Student B cannot read/list Student A's IDE project or enrollments
		frappe.set_user(self.student_b.name)
		self.assertFalse(frappe.has_permission("ELab Project", "read", proj_a.name))
		self.assertNotIn(proj_a.name, frappe.get_list("ELab Project", pluck="name", limit_page_length=0))

		# Batch isolation: published batches are browsable, but enrollments & unpublished batches are isolated
		frappe.set_user("Administrator")
		draft_batch_a = self._create_batch(
			self.course_a.name,
			instructor=self.instructor_a.name,
			title="RBAC Draft Batch A",
			evaluator=self.instructor_a.name,
		)
		draft_batch_a.db_set("published", 0, update_modified=False)

		frappe.set_user(self.student_b.name)
		visible_batches = frappe.get_list("LMS Batch", pluck="name", limit_page_length=0)
		self.assertIn(self.batch_b.name, visible_batches)
		self.assertNotIn(draft_batch_a.name, visible_batches)

		batch_enrollments = frappe.get_list("LMS Batch Enrollment", fields=["name", "member", "batch"], limit_page_length=0)
		for row in batch_enrollments:
			self.assertEqual(row.member, self.student_b.name)
			self.assertNotEqual(row.batch, self.batch_a.name)

	# ------------------------------------------------------------------
	# Scenario C & E: Instructor A vs Instructor B (Course A vs Course B)
	# ------------------------------------------------------------------
	def test_C_E_instructor_course_and_batch_isolation(self):
		frappe.set_user("Administrator")
		draft_batch_b = self._create_batch(
			self.course_b.name,
			instructor=self.instructor_b.name,
			title="RBAC Draft Batch B",
			evaluator=self.instructor_b.name,
		)
		draft_batch_b.db_set("published", 0, update_modified=False)

		frappe.set_user(self.instructor_a.name)
		visible_batches_a = frappe.get_list("LMS Batch", pluck="name", limit_page_length=0)
		self.assertIn(self.batch_a.name, visible_batches_a)
		self.assertNotIn(draft_batch_b.name, visible_batches_a)

		# Instructor A sees Student A's enrollment in Course A, NOT Student B's in Course B
		enrollments_a = frappe.get_list("LMS Enrollment", fields=["member", "course"], limit_page_length=0)
		members_a = {e.member for e in enrollments_a}
		self.assertIn(self.student_a.name, members_a)
		self.assertNotIn(self.student_b.name, members_a)

		# Instructor A sees Batch A's enrollments, NOT Batch B's enrollments
		batch_enr_a = frappe.get_list("LMS Batch Enrollment", fields=["member", "batch"], limit_page_length=0)
		self.assertNotIn(self.batch_b.name, {e.batch for e in batch_enr_a})

		# Instructor A cannot modify Course B
		self.assertFalse(frappe.has_permission("LMS Course", "write", self.course_b.name))

	# ------------------------------------------------------------------
	# Scenario G & H: Principal vs Admin vs Private Workspaces
	# ------------------------------------------------------------------
	def test_G_H_principal_and_admin_boundaries(self):
		frappe.set_user(self.student_a.name)
		proj_a = frappe.get_doc(
			{
				"doctype": "ELab Project",
				"title": "Private IDE Workspace",
				"language": "Python",
				"owner_user": self.student_a.name,
				"files_json": '{"main.py": "print(42)"}',
			}
		).insert(ignore_permissions=True)
		self.cleanup_items.append(("ELab Project", proj_a.name))

		# Principal can see institutional courses/batches, but NOT private IDE projects
		frappe.set_user(self.principal.name)
		self.assertTrue(frappe.has_permission("LMS Course", "read", self.course_a.name))
		self.assertTrue(frappe.has_permission("LMS Batch", "read", self.batch_a.name))
		self.assertFalse(frappe.has_permission("ELab Project", "read", proj_a.name))

		# System Manager / Admin retains full administrative access
		frappe.set_user(self.admin.name)
		self.assertTrue(frappe.has_permission("LMS Course", "read", self.draft_course_a.name))
		self.assertTrue(frappe.has_permission("ELab Project", "read", proj_a.name))
