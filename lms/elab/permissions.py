# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe
from frappe import _

from lms.attendance.permissions import (
	ADMIN_ROLES,
	TEACHER_ROLES,
	can_manage_batch,
	can_manage_course,
	get_teacher_batches,
	get_teacher_courses,
	get_user_roles,
	is_admin_user,
	is_teacher_user,
)

SUPERVISOR_ROLES = ("Principal", "Supervisor")


def is_supervisor_user(user: str | None = None) -> bool:
	return bool(get_user_roles(user) & set(SUPERVISOR_ROLES))


def require_authenticated(user: str | None = None) -> str:
	user = user or frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Authentication is required."), frappe.PermissionError)
	return user


TA_ROLES = ("Teaching Assistant", "Lab Assistant")


def is_ta_user(user: str | None = None) -> bool:
	return bool(get_user_roles(user) & set(TA_ROLES))


def can_access_ide_workspace(user: str | None = None) -> bool:
	"""All authenticated LMS users (Students, Instructors, TAs, Supervisors, Principals, System Managers)
	can access the independent IDE Workspace without requiring an assigned task.
	"""
	user = user or frappe.session.user
	return bool(user and user != "Guest")


def can_access_ide_project(project_doc, user: str | None = None) -> bool:
	"""Enforce strict ownership on private IDE projects."""
	user = user or frappe.session.user
	if not user or user == "Guest":
		return False
	if is_admin_user(user):
		return True
	owner = getattr(project_doc, "owner_user", None) or getattr(project_doc, "owner", None)
	return owner == user


def get_ide_role_capabilities(user: str | None = None) -> dict:
	"""Return server-verified role capabilities for IDE Workspace and E-Lab."""
	user = require_authenticated(user)
	return {
		"user": user,
		"can_access_ide": can_access_ide_workspace(user),
		"can_manage_labs": is_admin_user(user) or is_teacher_user(user),
		"can_review_submissions": is_admin_user(user) or is_teacher_user(user) or is_ta_user(user),
		"can_monitor_institution": is_admin_user(user) or is_supervisor_user(user),
		"is_admin": is_admin_user(user),
	}


def get_student_courses(user: str | None = None) -> list[str]:
	user = user or frappe.session.user
	return frappe.get_all("LMS Enrollment", filters={"member": user}, pluck="course")


def get_student_batches(user: str | None = None) -> list[str]:
	user = user or frappe.session.user
	return frappe.get_all("LMS Batch Enrollment", filters={"member": user}, pluck="batch")


def get_student_enrolled_labs(user: str | None = None) -> list[str]:
	user = user or frappe.session.user
	return frappe.get_all(
		"Lab Enrollment",
		filters={"student": user, "status": ["!=", "Suspended"]},
		pluck="programming_lab",
	)


def can_manage_lab(lab: str | None, user: str | None = None) -> bool:
	user = user or frappe.session.user
	if not user or user == "Guest" or not lab:
		return False
	if is_admin_user(user):
		return True
	if not is_teacher_user(user):
		return False
	row = frappe.db.get_value(
		"Programming Lab",
		lab,
		["instructor", "owner", "course", "batch"],
		as_dict=True,
	)
	if not row:
		return False
	if row.instructor == user or row.owner == user:
		return True
	if row.course and can_manage_course(row.course, user):
		return True
	if row.batch and can_manage_batch(row.batch, user):
		return True
	return False


def can_access_lab(lab: str | None, user: str | None = None) -> bool:
	user = user or frappe.session.user
	if not user or user == "Guest" or not lab:
		return False
	if is_admin_user(user) or is_supervisor_user(user):
		return True
	if can_manage_lab(lab, user):
		return True

	row = frappe.db.get_value(
		"Programming Lab",
		lab,
		["published", "course", "batch", "is_standalone"],
		as_dict=True,
	)
	if not row or not row.published:
		return False

	if frappe.db.exists(
		"Lab Enrollment",
		{"programming_lab": lab, "student": user, "status": ["!=", "Suspended"]},
	):
		return True
	if row.course and frappe.db.exists("LMS Enrollment", {"course": row.course, "member": user}):
		return True
	if row.batch and frappe.db.exists("LMS Batch Enrollment", {"batch": row.batch, "member": user}):
		return True
	return False


def can_access_experiment(experiment: str | None, user: str | None = None) -> bool:
	user = user or frappe.session.user
	if not user or user == "Guest" or not experiment:
		return False
	row = frappe.db.get_value(
		"Lab Experiment",
		experiment,
		["programming_lab", "published"],
		as_dict=True,
	)
	if not row:
		return False
	if is_admin_user(user) or is_supervisor_user(user) or can_manage_lab(row.programming_lab, user):
		return True
	if not row.published:
		return False
	return can_access_lab(row.programming_lab, user)


def get_authorized_lab_names(user: str | None = None) -> list[str]:
	"""Return all Programming Lab names accessible to `user` (for reading)."""
	user = user or frappe.session.user
	if is_admin_user(user) or is_supervisor_user(user):
		return frappe.get_all("Programming Lab", pluck="name")

	labs = set(get_student_enrolled_labs(user))

	courses = get_student_courses(user)
	if courses:
		labs.update(
			frappe.get_all(
				"Programming Lab",
				filters={"course": ["in", courses], "published": 1},
				pluck="name",
			)
		)

	batches = get_student_batches(user)
	if batches:
		labs.update(
			frappe.get_all(
				"Programming Lab",
				filters={"batch": ["in", batches], "published": 1},
				pluck="name",
			)
		)

	if is_teacher_user(user):
		labs.update(frappe.get_all("Programming Lab", filters={"instructor": user}, pluck="name"))
		labs.update(frappe.get_all("Programming Lab", filters={"owner": user}, pluck="name"))
		t_courses = get_teacher_courses(user)
		if t_courses:
			labs.update(
				frappe.get_all("Programming Lab", filters={"course": ["in", t_courses]}, pluck="name")
			)
		t_batches = get_teacher_batches(user)
		if t_batches:
			labs.update(
				frappe.get_all("Programming Lab", filters={"batch": ["in", t_batches]}, pluck="name")
			)

	return sorted(labs)


def get_managed_lab_names(user: str | None = None) -> list[str]:
	"""Return all Programming Lab names that `user` can manage/evaluate."""
	user = user or frappe.session.user
	if is_admin_user(user):
		return frappe.get_all("Programming Lab", pluck="name")
	if not is_teacher_user(user):
		return []

	labs = set(frappe.get_all("Programming Lab", filters={"instructor": user}, pluck="name"))
	labs.update(frappe.get_all("Programming Lab", filters={"owner": user}, pluck="name"))
	t_courses = get_teacher_courses(user)
	if t_courses:
		labs.update(frappe.get_all("Programming Lab", filters={"course": ["in", t_courses]}, pluck="name"))
	t_batches = get_teacher_batches(user)
	if t_batches:
		labs.update(frappe.get_all("Programming Lab", filters={"batch": ["in", t_batches]}, pluck="name"))
	return sorted(labs)


# --- Frappe DocType Permission Hooks ---

def _sql_in(values: list[str]) -> str:
	if not values:
		return "1=0"
	escaped = ", ".join(frappe.db.escape(v) for v in values)
	return f"({escaped})"


def programming_lab_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if is_admin_user(user) or is_supervisor_user(user):
		return ""
	labs = get_authorized_lab_names(user)
	if not labs:
		return "1=0"
	return f"`tabProgramming Lab`.name IN {_sql_in(labs)}"


def programming_lab_has_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if ptype in ("write", "create", "delete"):
		if is_admin_user(user):
			return True
		if ptype == "create":
			return is_teacher_user(user)
		return can_manage_lab(doc.name, user)
	return can_access_lab(doc.name, user)


def lab_experiment_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if is_admin_user(user) or is_supervisor_user(user):
		return ""
	labs = get_authorized_lab_names(user)
	if not labs:
		return "1=0"
	managed = set(get_managed_lab_names(user))
	if managed:
		return (
			f"(`tabLab Experiment`.programming_lab IN {_sql_in(sorted(managed))} "
			f"OR (`tabLab Experiment`.programming_lab IN {_sql_in(labs)} AND `tabLab Experiment`.published = 1))"
		)
	return f"(`tabLab Experiment`.programming_lab IN {_sql_in(labs)} AND `tabLab Experiment`.published = 1)"


def lab_experiment_has_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if ptype in ("write", "create", "delete"):
		if is_admin_user(user):
			return True
		if ptype == "create":
			return is_teacher_user(user)
		return can_manage_lab(doc.programming_lab, user)
	return can_access_experiment(doc.name, user)


def lab_test_case_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if is_admin_user(user) or is_supervisor_user(user):
		return ""
	if is_teacher_user(user):
		managed = get_managed_lab_names(user)
		if managed:
			return (
				"`tabLab Test Case`.experiment IN ("
				f"SELECT name FROM `tabLab Experiment` WHERE programming_lab IN {_sql_in(managed)})"
			)
	return "1=0"


def lab_test_case_has_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if is_admin_user(user):
		return True
	if ptype == "read" and is_supervisor_user(user):
		return True
	if is_teacher_user(user):
		lab = frappe.db.get_value("Lab Experiment", doc.experiment, "programming_lab")
		return can_manage_lab(lab, user)
	return False


def lab_submission_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if is_admin_user(user) or is_supervisor_user(user):
		return ""
	managed = get_managed_lab_names(user)
	if managed:
		return (
			f"(`tabLab Submission`.student = {frappe.db.escape(user)} "
			f"OR `tabLab Submission`.programming_lab IN {_sql_in(managed)})"
		)
	return f"`tabLab Submission`.student = {frappe.db.escape(user)}"


def lab_submission_has_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if is_admin_user(user):
		return True
	if ptype == "read" and is_supervisor_user(user):
		return True
	if doc.student == user:
		return ptype in ("read", "create", "write")
	return can_manage_lab(doc.programming_lab, user)


def lab_draft_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if is_admin_user(user):
		return ""
	return f"`tabLab Draft`.student = {frappe.db.escape(user)}"


def lab_draft_has_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if is_admin_user(user):
		return True
	return doc.student == user


def lab_execution_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if is_admin_user(user) or is_supervisor_user(user):
		return ""
	return f"`tabLab Execution`.student = {frappe.db.escape(user)}"


def lab_execution_has_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if is_admin_user(user):
		return True
	if ptype == "read" and is_supervisor_user(user):
		return True
	if doc.student == user:
		return ptype in ("read", "create")
	lab = frappe.db.get_value("Lab Experiment", doc.experiment, "programming_lab")
	return can_manage_lab(lab, user)
