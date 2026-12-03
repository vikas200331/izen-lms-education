# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

from unittest.mock import patch
import frappe
from frappe.tests.utils import FrappeTestCase


class TestIDEWorkspaceAndAILab(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		for email in ("ide_student_a@example.com", "ide_student_b@example.com"):
			if not frappe.db.exists("User", email):
				u = frappe.new_doc("User")
				u.email = email
				u.first_name = email.split("@")[0]
				u.send_welcome_email = 0
				u.add_roles("LMS Student")
				try:
					u.insert(ignore_permissions=True, ignore_if_duplicate=True)
				except frappe.DuplicateEntryError:
					pass

	def test_01_ide_bootstrap_and_supported_languages(self):
		from lms.elab.ide_api import get_ide_bootstrap

		frappe.set_user("ide_student_a@example.com")
		boot = get_ide_bootstrap()
		self.assertTrue(boot["capabilities"]["can_access_ide"])
		for lang in ("Python", "Java", "C", "C++", "JavaScript", "PHP", "SQL"):
			self.assertIn(lang, boot["languages"])

	def test_02_private_project_ownership_isolation(self):
		from lms.elab.ide_api import get_ide_project, save_ide_project

		frappe.set_user("ide_student_a@example.com")
		saved = save_ide_project(title="Student A Private", language="Python")

		# Student B cannot read Student A's private project
		frappe.set_user("ide_student_b@example.com")
		with self.assertRaises(frappe.PermissionError):
			get_ide_project(saved["name"])

	def test_03_independent_execution_without_assigned_task(self):
		from lms.elab.ide_api import execute_ide_code, get_ide_execution_history

		frappe.set_user("ide_student_a@example.com")
		with patch(
			"lms.elab.ide_api.execute_program",
			return_value={"success": True, "status": "Completed", "stdout": "Hello!\n", "stderr": ""},
		):
			res = execute_ide_code(language="Python", code='print("Hello!")')
			self.assertTrue(res["success"])
			self.assertEqual(res["stdout"], "Hello!\n")

		history = get_ide_execution_history(limit=5)
		self.assertIsInstance(history, list)

	def test_04_jupyter_ai_lab_status_and_graceful_unconfigured(self):
		from lms.elab.jupyter_service import get_ai_lab_status, launch_jupyter_session

		frappe.set_user("ide_student_a@example.com")
		status = get_ai_lab_status()
		self.assertIn("Data Science", status["profiles"])
		res = launch_jupyter_session(profile="Data Science")
		self.assertFalse(res["started"])
		self.assertIn("Pending", res["status"])
