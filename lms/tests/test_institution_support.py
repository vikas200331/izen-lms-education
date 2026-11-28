# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe
from frappe.tests.utils import FrappeTestCase

from lms.lms.support import (
	api_add_ticket_comment,
	api_create_support_ticket,
	api_get_support_ticket,
	api_list_support_tickets,
	api_update_support_ticket,
)


class TestInstitutionSupportManagement(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")

		if not frappe.db.exists("Role", "iZensphere Support"):
			r = frappe.new_doc("Role")
			r.role_name = "iZensphere Support"
			r.desk_access = 0
			r.insert(ignore_permissions=True)

		if not frappe.db.exists("Role", "Principal"):
			r = frappe.new_doc("Role")
			r.role_name = "Principal"
			r.desk_access = 0
			r.insert(ignore_permissions=True)

		cls.student_a = "sup_student_a@example.com"
		cls.student_b = "sup_student_b@example.com"
		cls.teacher = "sup_teacher@example.com"
		cls.inst_admin = "sup_principal@example.com"
		cls.tech_user = "sup_izensphere_tech@example.com"

		for email, fname, roles in [
			(cls.student_a, "Student A", ["LMS Student"]),
			(cls.student_b, "Student B", ["LMS Student"]),
			(cls.teacher, "Support Teacher", ["Course Creator", "Instructor"]),
			(cls.inst_admin, "Support Principal", ["Principal"]),
			(cls.tech_user, "Izensphere Tech", ["iZensphere Support"]),
		]:
			if not frappe.db.exists("User", email):
				u = frappe.new_doc("User")
				u.email = email
				u.first_name = fname
				u.send_welcome_email = 0
				for role in roles:
					u.append("roles", {"role": role})
				u.insert(ignore_permissions=True)

		course_name = frappe.db.get_value("LMS Course", {"title": "Test Support Course"}, "name")
		if not course_name:
			c = frappe.new_doc("LMS Course")
			c.title = "Test Support Course"
			c.short_introduction = "Support test course"
			c.description = "Support test course"
			c.published = 1
			c.append("instructors", {"instructor": cls.teacher})
			c.insert(ignore_permissions=True)
			course_name = c.name
		cls.course = course_name

		# Configure default designated support users
		settings = frappe.get_doc("LMS Settings", "LMS Settings")
		settings.institution_support_assignee = cls.inst_admin
		settings.izensphere_support_assignee = cls.tech_user
		settings.save(ignore_permissions=True)
		frappe.db.commit()

	def setUp(self):
		frappe.set_user("Administrator")
		self._tickets = []

	def tearDown(self):
		frappe.set_user("Administrator")
		for t in self._tickets:
			if frappe.db.exists("LMS Support Ticket", t):
				frappe.delete_doc("LMS Support Ticket", t, force=True, ignore_permissions=True)
		frappe.db.commit()

	def test_01_category_routing_ticket_number_and_notifications(self):
		"""Institution vs iZensphere Technical Support routing, unique ticket numbers, and Notification Log."""
		frappe.set_user(self.student_a)
		t_inst = api_create_support_ticket(
			subject="Cannot view Chapter 2 quiz",
			description="Quiz schedule shows locked even after completing lesson.",
			support_category="Institution Support",
			issue_type="Examination Issue",
			priority="High",
			course=self.course,
		)
		self._tickets.append(t_inst["name"])
		self.assertTrue(t_inst["ticket_number"].startswith("TKT-"))
		self.assertEqual(t_inst["assigned_team"], "Institution Administration")
		self.assertEqual(t_inst["assigned_to"], self.inst_admin)

		t_tech = api_create_support_ticket(
			subject="AI Tutor returning HTTP 502 error",
			description="Getting provider timeout on AI tutor button.",
			support_category="iZensphere Technical Support",
			issue_type="AI Provider Issue",
			priority="Urgent",
		)
		self._tickets.append(t_tech["name"])
		self.assertNotEqual(t_inst["ticket_number"], t_tech["ticket_number"])
		self.assertEqual(t_tech["assigned_team"], "iZensphere Technical Support")
		self.assertEqual(t_tech["assigned_to"], self.tech_user)

		# Notifications created for assignees
		self.assertTrue(
			frappe.db.exists("Notification Log", {"document_type": "LMS Support Ticket", "document_name": t_inst["name"], "for_user": self.inst_admin})
		)
		self.assertTrue(
			frappe.db.exists("Notification Log", {"document_type": "LMS Support Ticket", "document_name": t_tech["name"], "for_user": self.tech_user})
		)

	def test_02_strict_role_isolation_and_internal_discussion_privacy(self):
		"""Students cannot access other students' tickets or internal notes; Institution vs Tech queues are isolated."""
		frappe.set_user(self.student_a)
		t_a = api_create_support_ticket(
			subject="Student A private enrollment query",
			description="Need help with enrollment.",
			support_category="Institution Support",
			issue_type="Student Query",
		)
		self._tickets.append(t_a["name"])

		t_tech = api_create_support_ticket(
			subject="Login crash on mobile browser",
			description="OAuth redirect loop.",
			support_category="iZensphere Technical Support",
			issue_type="Login & Authentication",
		)
		self._tickets.append(t_tech["name"])

		# Student B cannot view Student A's ticket
		frappe.set_user(self.student_b)
		with self.assertRaises(frappe.PermissionError):
			api_get_support_ticket(t_a["name"])
		list_b = api_list_support_tickets()
		self.assertFalse(any(t["name"] == t_a["name"] for t in list_b["tickets"]))

		# Student A cannot post an internal note
		frappe.set_user(self.student_a)
		with self.assertRaises(frappe.PermissionError):
			api_add_ticket_comment(t_a["name"], "Trying internal note", is_internal=True)

		# iZensphere Tech Support adds an internal technical note and a public reply on t_tech
		frappe.set_user(self.tech_user)
		api_add_ticket_comment(t_tech["name"], "Internal stack trace: OAuth state mismatch on nginx", is_internal=True)
		api_add_ticket_comment(t_tech["name"], "We are investigating your login issue.", is_internal=False)

		# Tech Support CANNOT see un-escalated Institution Support ticket t_a
		with self.assertRaises(frappe.PermissionError):
			api_get_support_ticket(t_a["name"])

		# Institution Admin CANNOT see un-escalated Technical Support ticket t_tech
		frappe.set_user(self.inst_admin)
		with self.assertRaises(frappe.PermissionError):
			api_get_support_ticket(t_tech["name"])
		# But Institution Admin CAN see Institution Support ticket t_a
		inst_detail = api_get_support_ticket(t_a["name"])
		self.assertEqual(inst_detail["name"], t_a["name"])

		# Student A sees public reply on t_tech, NEVER internal technical note
		frappe.set_user(self.student_a)
		stu_tech_view = api_get_support_ticket(t_tech["name"])
		comment_texts = [c["comment_text"] for c in stu_tech_view["comments"]]
		self.assertIn("We are investigating your login issue.", comment_texts)
		self.assertNotIn("Internal stack trace: OAuth state mismatch on nginx", comment_texts)

	def test_03_teacher_academic_access_escalation_and_status_lifecycle(self):
		"""Teachers see academic tickets for their course; escalation moves ticket to Tech Support while keeping internal notes private."""
		frappe.set_user(self.student_a)
		t_course = api_create_support_ticket(
			subject="Course video playback error",
			description="Lesson 1 video freezes.",
			support_category="Institution Support",
			issue_type="Course Issue",
			course=self.course,
		)
		self._tickets.append(t_course["name"])

		# Teacher of self.course can view it
		frappe.set_user(self.teacher)
		t_list = api_list_support_tickets(scope="institution")
		self.assertTrue(any(t["name"] == t_course["name"] for t in t_list["tickets"]))

		# Institution Admin sets In Progress and escalates to iZensphere Technical Support
		frappe.set_user(self.inst_admin)
		updated = api_update_support_ticket(
			t_course["name"],
			status="In Progress",
			escalate_to_technical=True,
			remarks="Escalating video CDN bug to iZensphere team.",
		)
		self.assertEqual(updated["status"], "In Progress")
		self.assertEqual(updated["is_escalated"], 1)
		self.assertEqual(updated["assigned_team"], "iZensphere Technical Support")
		self.assertEqual(updated["assigned_to"], self.tech_user)
		self.assertGreaterEqual(len(updated["assignment_history"]), 2)

		# Now Tech Support CAN view it, add internal technical note, and resolve it
		frappe.set_user(self.tech_user)
		api_add_ticket_comment(t_course["name"], "Internal CDN bucket CORS rule updated.", is_internal=True)
		resolved = api_update_support_ticket(t_course["name"], status="Resolved")
		self.assertEqual(resolved["status"], "Resolved")
		self.assertTrue(resolved["resolved_on"])

		# Institution Admin cannot see internal technical note on escalated ticket
		frappe.set_user(self.inst_admin)
		inst_view = api_get_support_ticket(t_course["name"])
		self.assertFalse(any("Internal CDN bucket CORS" in c["comment_text"] for c in inst_view["comments"]))

		# Close ticket
		closed = api_update_support_ticket(t_course["name"], status="Closed")
		self.assertEqual(closed["status"], "Closed")
		self.assertTrue(closed["closed_on"])
