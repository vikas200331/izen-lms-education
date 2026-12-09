import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_to_date, now_datetime

from lms.ide_integration.api.launch import (
	create_ide_launch_ticket,
	create_launch_ticket,
	get_assigned_workspace,
	get_available_ides,
	redeem_ticket,
	report_ide_connection_status,
	revoke_ide_session,
	validate_ide_launch_ticket,
)
from lms.ide_integration.api.workspace import get_workspace
from lms.ide_integration.utils.token_manager import generate_launch_ticket


class TestIDEIntegrationPhase2(FrappeTestCase):
	def setUp(self):
		self.student_a = "jane.smith@example.com"
		self.student_b = "john.doe@example.com"
		self.course = frappe.db.get_value("LMS Course", {}, "name")
		if not self.course:
			self.skipTest("No LMS Course found for testing.")
		self.orig_elab = frappe.db.get_value("LMS Course", self.course, "enable_elab")
		self.orig_ide = frappe.db.get_value("LMS Course", self.course, "enable_ide_workspace")

	def tearDown(self):
		frappe.set_user("Administrator")
		if self.course:
			frappe.db.set_value(
				"LMS Course",
				self.course,
				{
					"enable_elab": self.orig_elab or 0,
					"enable_ide_workspace": self.orig_ide or 0,
				},
			)

	def test_launch_denied_when_course_disabled(self):
		frappe.set_user("Administrator")
		frappe.db.set_value(
			"LMS Course",
			self.course,
			{"enable_elab": 0, "enable_ide_workspace": 0},
		)
		frappe.set_user(self.student_a)
		with self.assertRaises(frappe.PermissionError):
			create_launch_ticket(course=self.course, environment="vscode")

	def test_launch_redeem_replay_and_cross_student_isolation(self):
		frappe.set_user("Administrator")
		frappe.db.set_value(
			"LMS Course",
			self.course,
			{"enable_elab": 1, "enable_ide_workspace": 1},
		)
		if not frappe.db.exists("LMS Enrollment", {"course": self.course, "member": self.student_a}):
			frappe.get_doc({"doctype": "LMS Enrollment", "course": self.course, "member": self.student_a}).insert(ignore_permissions=True)

		frappe.set_user(self.student_a)
		res = create_launch_ticket(course=self.course, environment="vscode")
		self.assertIn("ticket", res)
		self.assertIn("workspace", res)

		# Redeem once succeeds
		session = redeem_ticket(res["ticket"])
		self.assertEqual(session["user"], self.student_a)
		self.assertIn("session_token", session)

		# Replay fails
		with self.assertRaises(frappe.PermissionError):
			redeem_ticket(res["ticket"])

		# Cross-student workspace access fails
		frappe.set_user(self.student_b)
		with self.assertRaises(frappe.PermissionError):
			get_workspace(res["workspace"])

	def test_expired_ticket_denied(self):
		frappe.set_user("Administrator")
		ticket_info = generate_launch_ticket(
			user=self.student_a,
			course=self.course,
			environment="vscode",
			ttl_seconds=60,
		)
		frappe.db.set_value(
			"IDE Launch Session",
			ticket_info["session_id"],
			"expires_at",
			add_to_date(now_datetime(), seconds=-10, as_datetime=True),
		)
		with self.assertRaises(frappe.PermissionError):
			redeem_ticket(ticket_info["ticket"])

	def test_connector_endpoints_and_session_revocation(self):
		frappe.set_user("Administrator")
		frappe.db.set_value(
			"LMS Course",
			self.course,
			{"enable_elab": 1, "enable_ide_workspace": 1},
		)
		if not frappe.db.exists("LMS Enrollment", {"course": self.course, "member": self.student_a}):
			frappe.get_doc({"doctype": "LMS Enrollment", "course": self.course, "member": self.student_a}).insert(ignore_permissions=True)

		frappe.set_user(self.student_a)
		ides = get_available_ides(course=self.course)
		self.assertTrue(ides["enabled"])
		self.assertIn("vscode", ides["ides"])

		ws = get_assigned_workspace(course=self.course)
		self.assertEqual(ws["user"], self.student_a)

		ticket_res = create_ide_launch_ticket(course=self.course, environment="vscode")
		session = validate_ide_launch_ticket(ticket_res["ticket"])
		status_res = report_ide_connection_status(session["session_id"], "Connected", "Opened in VS Code")
		self.assertEqual(status_res["status"], "Connected")

		revoked = revoke_ide_session(session["session_id"])
		self.assertEqual(revoked["status"], "Revoked")
		with self.assertRaises(frappe.PermissionError):
			report_ide_connection_status(session["session_id"], "Connected")
