# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe
from frappe import _

ADMIN_ROLES = ("System Manager", "Moderator")
SUPERVISOR_ROLES = ("Principal",)
TEACHER_ROLES = ("Instructor", "Batch Evaluator", "Course Creator")


def get_user_roles(user: str | None = None) -> set[str]:
	user = user or frappe.session.user
	if not user or user == "Guest":
		return set()
	return set(frappe.get_roles(user))


def is_admin_user(user: str | None = None) -> bool:
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	return bool(get_user_roles(user) & set(ADMIN_ROLES))


def is_supervisor_user(user: str | None = None) -> bool:
	return bool(get_user_roles(user) & set(SUPERVISOR_ROLES))


def is_teacher_user(user: str | None = None) -> bool:
	return bool(get_user_roles(user) & set(TEACHER_ROLES))


def get_teacher_batches(user: str | None = None) -> list[str]:
	"""Return all LMS Batch names assigned to `user` as instructor, evaluator, or owner."""
	user = user or frappe.session.user
	batches = set(
		frappe.get_all(
			"Course Instructor",
			filters={"parenttype": "LMS Batch", "instructor": user},
			pluck="parent",
		)
	)
	batches.update(
		frappe.get_all(
			"Batch Course",
			filters={"parenttype": "LMS Batch", "evaluator": user},
			pluck="parent",
		)
	)
	batches.update(
		frappe.get_all("LMS Batch", filters={"owner": user}, pluck="name")
	)
	return sorted(batches)


def get_teacher_courses(user: str | None = None) -> list[str]:
	"""Return all LMS Course names assigned to `user` as instructor or owner."""
	user = user or frappe.session.user
	courses = set(
		frappe.get_all(
			"Course Instructor",
			filters={"parenttype": "LMS Course", "instructor": user},
			pluck="parent",
		)
	)
	courses.update(
		frappe.get_all("LMS Course", filters={"owner": user}, pluck="name")
	)
	return sorted(courses)


def get_student_batches(user: str | None = None) -> list[str]:
	user = user or frappe.session.user
	return frappe.get_all(
		"LMS Batch Enrollment",
		filters={"member": user},
		pluck="batch",
	)


def can_manage_batch(batch: str | None, user: str | None = None) -> bool:
	user = user or frappe.session.user
	if is_admin_user(user):
		return True
	if not is_teacher_user(user):
		return False
	if not batch:
		return False
	return batch in get_teacher_batches(user)


def can_manage_course(course: str | None, user: str | None = None) -> bool:
	user = user or frappe.session.user
	if is_admin_user(user):
		return True
	if not is_teacher_user(user):
		return False
	if not course:
		return False
	return course in get_teacher_courses(user)


def can_view_attendance(batch: str | None = None, course: str | None = None, user: str | None = None) -> bool:
	user = user or frappe.session.user
	if is_admin_user(user) or is_supervisor_user(user):
		return True
	if batch and can_manage_batch(batch, user):
		return True
	if course and can_manage_course(course, user):
		return True
	if batch and frappe.db.exists("LMS Batch Enrollment", {"batch": batch, "member": user}):
		return True
	if course and frappe.db.exists("LMS Enrollment", {"course": course, "member": user}):
		return True
	return False


def require_authenticated(user: str | None = None) -> str:
	user = user or frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Authentication is required."), frappe.PermissionError)
	return user


def require_admin(user: str | None = None):
	user = require_authenticated(user)
	if not is_admin_user(user):
		frappe.throw(_("Only administrators can perform this action."), frappe.PermissionError)


def require_supervisor_or_admin(user: str | None = None):
	user = require_authenticated(user)
	if not (is_admin_user(user) or is_supervisor_user(user)):
		frappe.throw(_("Only supervisors or administrators can perform this action."), frappe.PermissionError)


def require_teacher_or_admin(batch: str | None = None, course: str | None = None, user: str | None = None):
	user = require_authenticated(user)
	if is_admin_user(user):
		return
	if batch and can_manage_batch(batch, user):
		return
	if course and can_manage_course(course, user):
		return
	if not batch and not course and is_teacher_user(user):
		return
	frappe.throw(_("You do not have permission to manage attendance for this batch or course."), frappe.PermissionError)


# --- DocType permission hooks ---

def daily_attendance_has_permission(doc, ptype="read", user=None):
	user = user or frappe.session.user
	if is_admin_user(user):
		return True
	if is_supervisor_user(user):
		return ptype in ("read", "select", "print", "report", "export")
	if is_teacher_user(user) and can_manage_batch(getattr(doc, "batch", None), user):
		return ptype in ("read", "write", "create", "select", "print", "report", "export")
	if ptype in ("read", "select", "print"):
		return bool(
			frappe.db.exists("LMS Batch Enrollment", {"batch": getattr(doc, "batch", None), "member": user})
		)
	return False


def daily_attendance_query_conditions(user=None):
	user = user or frappe.session.user
	if is_admin_user(user) or is_supervisor_user(user):
		return ""
	escaped = frappe.db.escape(user)
	if is_teacher_user(user):
		batches = get_teacher_batches(user)
		if batches:
			quoted = ", ".join(frappe.db.escape(b) for b in batches)
			return f"`tabLMS Daily Attendance`.batch in ({quoted})"
		return "1=0"
	return f"""`tabLMS Daily Attendance`.batch in (
		select batch from `tabLMS Batch Enrollment` where member = {escaped}
	)"""


def class_attendance_has_permission(doc, ptype="read", user=None):
	user = user or frappe.session.user
	if is_admin_user(user):
		return True
	if is_supervisor_user(user):
		return ptype in ("read", "select", "print", "report", "export")
	if is_teacher_user(user) and (
		can_manage_batch(getattr(doc, "batch", None), user)
		or can_manage_course(getattr(doc, "course", None), user)
	):
		return ptype in ("read", "write", "create", "select", "print", "report", "export")
	if ptype in ("read", "select", "print"):
		return bool(
			frappe.db.exists("LMS Batch Enrollment", {"batch": getattr(doc, "batch", None), "member": user})
		)
	return False


def class_attendance_query_conditions(user=None):
	user = user or frappe.session.user
	if is_admin_user(user) or is_supervisor_user(user):
		return ""
	escaped = frappe.db.escape(user)
	if is_teacher_user(user):
		batches = get_teacher_batches(user)
		courses = get_teacher_courses(user)
		clauses = []
		if batches:
			quoted_b = ", ".join(frappe.db.escape(b) for b in batches)
			clauses.append(f"`tabLMS Class Attendance`.batch in ({quoted_b})")
		if courses:
			quoted_c = ", ".join(frappe.db.escape(c) for c in courses)
			clauses.append(f"`tabLMS Class Attendance`.course in ({quoted_c})")
		return f"({' or '.join(clauses)})" if clauses else "1=0"
	return f"""`tabLMS Class Attendance`.batch in (
		select batch from `tabLMS Batch Enrollment` where member = {escaped}
	)"""


def correction_request_has_permission(doc, ptype="read", user=None):
	user = user or frappe.session.user
	if is_admin_user(user) or is_supervisor_user(user):
		return True
	if getattr(doc, "student", None) == user or getattr(doc, "requested_by", None) == user:
		return ptype in ("read", "create", "select", "print")
	if is_teacher_user(user):
		return ptype in ("read", "create", "select", "print")
	return False


def correction_request_query_conditions(user=None):
	user = user or frappe.session.user
	if is_admin_user(user) or is_supervisor_user(user):
		return ""
	escaped = frappe.db.escape(user)
	return f"(`tabLMS Attendance Correction Request`.student = {escaped} or `tabLMS Attendance Correction Request`.requested_by = {escaped})"
