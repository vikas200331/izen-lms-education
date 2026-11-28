# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, now_datetime


INSTITUTION_ADMIN_ROLES = {"Principal", "Moderator"}
TECHNICAL_SUPPORT_ROLES = {"iZensphere Support", "System Manager", "Administrator"}
TEACHER_ROLES = {"Course Creator", "Instructor", "Batch Evaluator"}
ACADEMIC_ISSUE_TYPES = {"Course Issue", "Examination Issue", "Student Query", "Teacher Query"}


def get_support_role_profile(user: str | None = None) -> dict:
	user = user or frappe.session.user
	if not user or user == "Guest":
		return {
			"user": "Guest",
			"is_guest": True,
			"is_system_manager": False,
			"is_tech_support": False,
			"is_institution_admin": False,
			"is_teacher": False,
			"is_student_only": False,
		}

	roles = set(frappe.get_roles(user))
	is_sys = "System Manager" in roles or user == "Administrator"
	is_tech = "iZensphere Support" in roles or is_sys
	is_inst = bool(roles & INSTITUTION_ADMIN_ROLES)
	is_teacher = bool(roles & TEACHER_ROLES)
	is_student_only = "LMS Student" in roles and not (is_tech or is_inst or is_teacher)
	return {
		"user": user,
		"is_guest": False,
		"is_system_manager": is_sys,
		"is_tech_support": is_tech,
		"is_institution_admin": is_inst,
		"is_teacher": is_teacher,
		"is_student_only": is_student_only,
		"roles": roles,
	}


def can_user_view_ticket(ticket_doc, user: str | None = None) -> bool:
	"""Enforce strict visibility boundaries across Student, Teacher, Institution Admin, and iZensphere Tech Support."""
	profile = get_support_role_profile(user)
	if profile["is_guest"]:
		return False

	uid = profile["user"]
	if ticket_doc.raised_by == uid or ticket_doc.assigned_to == uid:
		return True

	if profile["is_system_manager"]:
		return True

	if profile["is_tech_support"]:
		# iZensphere technical support accesses ONLY technical tickets or escalated tickets
		return (
			ticket_doc.support_category == "iZensphere Technical Support"
			or ticket_doc.assigned_team == "iZensphere Technical Support"
			or cint(ticket_doc.is_escalated) == 1
		)

	if profile["is_institution_admin"]:
		# Institution admins manage institution-level tickets
		return ticket_doc.support_category == "Institution Support"

	if profile["is_teacher"]:
		# Teachers access permitted academic institution support requests (Course / Examination issues for courses they instruct)
		if (
			ticket_doc.support_category == "Institution Support"
			and ticket_doc.issue_type in ("Course Issue", "Examination Issue")
			and ticket_doc.course
		):
			is_course_instructor = frappe.db.exists(
				"Course Instructor",
				{"parent": ticket_doc.course, "instructor": uid},
			)
			if is_course_instructor:
				return True
		return False

	# Students can access ONLY their own tickets
	return False


def can_user_view_internal_notes(ticket_doc, user: str | None = None) -> bool:
	"""Internal technical discussions must never be exposed to students or unauthorized institution users."""
	profile = get_support_role_profile(user)
	if profile["is_guest"] or profile["is_student_only"]:
		return False
	if profile["is_tech_support"] or profile["is_system_manager"]:
		return True
	# Institution admins can view internal notes only on non-technical, un-escalated Institution Support tickets
	if (
		profile["is_institution_admin"]
		and ticket_doc.support_category == "Institution Support"
		and not cint(ticket_doc.is_escalated)
	):
		return True
	return False


class LMSSupportTicket(Document):
	def before_insert(self):
		if not self.raised_by:
			self.raised_by = frappe.session.user
		if not self.status:
			self.status = "Open"

	def after_insert(self):
		if self.ticket_number != self.name:
			frappe.db.set_value("LMS Support Ticket", self.name, "ticket_number", self.name, update_modified=False)
			self.ticket_number = self.name

	def validate(self):
		if self.name and not self.is_new():
			self.ticket_number = self.name
		if self.status == "Resolved" and not self.resolved_on:
			self.resolved_on = now_datetime()
		if self.status == "Closed" and not self.closed_on:
			self.closed_on = now_datetime()


def get_permission_query_conditions(user=None):
	profile = get_support_role_profile(user)
	if profile["is_guest"]:
		return "1=0"
	uid = frappe.db.escape(profile["user"])
	if profile["is_system_manager"]:
		return ""
	if profile["is_tech_support"]:
		return (
			f"(`tabLMS Support Ticket`.support_category = 'iZensphere Technical Support' "
			f"OR `tabLMS Support Ticket`.assigned_team = 'iZensphere Technical Support' "
			f"OR `tabLMS Support Ticket`.is_escalated = 1 "
			f"OR `tabLMS Support Ticket`.raised_by = {uid} "
			f"OR `tabLMS Support Ticket`.assigned_to = {uid})"
		)
	if profile["is_institution_admin"]:
		return (
			f"(`tabLMS Support Ticket`.support_category = 'Institution Support' "
			f"OR `tabLMS Support Ticket`.raised_by = {uid} "
			f"OR `tabLMS Support Ticket`.assigned_to = {uid})"
		)
	return f"(`tabLMS Support Ticket`.raised_by = {uid} OR `tabLMS Support Ticket`.assigned_to = {uid})"


def has_permission(doc, ptype="read", user=None):
	if ptype == "create":
		profile = get_support_role_profile(user)
		return not profile["is_guest"]
	if ptype == "delete":
		profile = get_support_role_profile(user)
		return profile["is_system_manager"]
	return can_user_view_ticket(doc, user=user)
