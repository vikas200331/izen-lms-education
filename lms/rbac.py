# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

"""Centralized Role-Based Access Control (RBAC) and Data Isolation Service.

Provides unified, reusable permission evaluation across all Izensphere Frappe LMS
modules (LMS Core, Attendance, E-Lab, IDE Workspace, AI Assessment & Question Bank,
Certificates, Live Classes, and Support).
"""

from __future__ import annotations

import frappe
from frappe import _

ADMIN_ROLES = frozenset({"System Manager", "Moderator"})
PRINCIPAL_ROLES = frozenset({"Principal"})
SUPERVISOR_ROLES = frozenset({"Supervisor"})
CREATOR_ROLES = frozenset({"Course Creator"})
INSTRUCTOR_ROLES = frozenset({"Instructor", "Batch Evaluator"})
STUDENT_ROLES = frozenset({"LMS Student"})
STAFF_ROLES = ADMIN_ROLES | PRINCIPAL_ROLES | SUPERVISOR_ROLES | CREATOR_ROLES | INSTRUCTOR_ROLES


def _resolve_user(user: str | None = None) -> str:
	return user or frappe.session.user or "Guest"


def is_authenticated(user: str | None = None) -> bool:
	resolved = _resolve_user(user)
	return bool(resolved and resolved != "Guest")


def require_authenticated(user: str | None = None) -> str:
	resolved = _resolve_user(user)
	if not resolved or resolved == "Guest":
		frappe.throw(_("Authentication is required."), frappe.PermissionError)
	return resolved


def get_user_roles(user: str | None = None) -> set[str]:
	resolved = _resolve_user(user)
	if not resolved or resolved == "Guest":
		return set()
	return set(frappe.get_roles(resolved))


def is_admin(user: str | None = None) -> bool:
	resolved = _resolve_user(user)
	if resolved == "Administrator":
		return True
	return bool(get_user_roles(resolved) & ADMIN_ROLES)


def is_principal(user: str | None = None) -> bool:
	return bool(get_user_roles(user) & PRINCIPAL_ROLES)


def is_supervisor(user: str | None = None) -> bool:
	return bool(get_user_roles(user) & SUPERVISOR_ROLES)


def is_creator(user: str | None = None) -> bool:
	return bool(get_user_roles(user) & CREATOR_ROLES)


def is_instructor(user: str | None = None) -> bool:
	return bool(get_user_roles(user) & INSTRUCTOR_ROLES)


def is_staff(user: str | None = None) -> bool:
	resolved = _resolve_user(user)
	if resolved == "Administrator":
		return True
	return bool(get_user_roles(resolved) & STAFF_ROLES)


def sql_in_list(values: list[str] | set[str] | tuple[str, ...]) -> str:
	"""Return an escaped SQL IN (...) list, or 'NULL' if empty."""
	clean = sorted({str(v) for v in values if v})
	if not clean:
		return "NULL"
	return ", ".join(frappe.db.escape(v) for v in clean)


def get_shared_docnames(doctype: str, user: str | None = None, ptype: str = "read") -> list[str]:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return []
	perm_field = "write" if ptype in ("write", "create", "submit", "cancel", "amend", "delete") else "read"
	return frappe.get_all(
		"DocShare",
		filters={"share_doctype": doctype, "user": resolved, perm_field: 1},
		pluck="share_name",
	)


def get_user_courses_managed(user: str | None = None) -> list[str]:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return []
	courses = set(
		frappe.get_all(
			"Course Instructor",
			filters={"parenttype": "LMS Course", "instructor": resolved},
			pluck="parent",
		)
	)
	courses.update(frappe.get_all("LMS Course", filters={"owner": resolved}, pluck="name"))
	return sorted(courses)


def get_user_batches_managed(user: str | None = None) -> list[str]:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return []
	batches = set(
		frappe.get_all(
			"Course Instructor",
			filters={"parenttype": "LMS Batch", "instructor": resolved},
			pluck="parent",
		)
	)
	batches.update(
		frappe.get_all(
			"Batch Course",
			filters={"parenttype": "LMS Batch", "evaluator": resolved},
			pluck="parent",
		)
	)
	batches.update(frappe.get_all("LMS Batch", filters={"owner": resolved}, pluck="name"))
	return sorted(batches)


def get_user_enrolled_batches(user: str | None = None) -> list[str]:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return []
	return frappe.get_all("LMS Batch Enrollment", filters={"member": resolved}, pluck="batch")


def get_user_enrolled_courses(user: str | None = None) -> list[str]:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return []
	courses = set(frappe.get_all("LMS Enrollment", filters={"member": resolved}, pluck="course"))
	batches = get_user_enrolled_batches(resolved)
	if batches:
		batch_courses = frappe.get_all(
			"Batch Course",
			filters={"parenttype": "LMS Batch", "parent": ["in", batches]},
			pluck="course",
		)
		courses.update(batch_courses)
	return sorted(courses)


def get_user_managed_labs(user: str | None = None) -> list[str]:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return []
	labs = set(frappe.get_all("Programming Lab", filters={"owner": resolved}, pluck="name"))
	courses = get_user_courses_managed(resolved)
	if courses:
		labs.update(
			frappe.get_all("Programming Lab", filters={"course": ["in", courses]}, pluck="name")
		)
	batches = get_user_batches_managed(resolved)
	if batches:
		labs.update(
			frappe.get_all("Programming Lab", filters={"batch": ["in", batches]}, pluck="name")
		)
	return sorted(labs)


def _doc_is_shared(doctype: str, name: str | None, user: str, ptype: str = "read") -> bool:
	if not name:
		return False
	perm_field = "write" if ptype in ("write", "delete", "submit", "cancel", "amend") else "read"
	return bool(
		frappe.db.exists(
			"DocShare",
			{"share_doctype": doctype, "share_name": name, "user": user, perm_field: 1},
		)
	)


def _owner_match(doc, user: str, owner_fields: tuple[str, ...]) -> bool:
	for field in owner_fields:
		val = doc.get(field) if hasattr(doc, "get") else getattr(doc, field, None)
		if val == user:
			return True
	return False


def _owner_sql(table: str, user: str, owner_fields: tuple[str, ...]) -> str:
	esc_user = frappe.db.escape(user)
	parts = [f"`{table}`.`{f}` = {esc_user}" for f in owner_fields]
	return "(" + " OR ".join(parts) + ")"


# ---------------------------------------------------------------------------
# Generic Ownership / Shared Helpers
# ---------------------------------------------------------------------------

def owned_query_conditions(
	doctype: str,
	user: str | None = None,
	owner_fields: tuple[str, ...] = ("owner",),
	allow_admin: bool = True,
	allow_principal: bool = False,
) -> str:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return "1=0"
	if allow_admin and is_admin(resolved):
		return ""
	if allow_principal and is_principal(resolved):
		return ""
	table = f"tab{doctype}"
	clauses = [_owner_sql(table, resolved, owner_fields)]
	shared = get_shared_docnames(doctype, resolved, ptype="read")
	if shared:
		clauses.append(f"`{table}`.`name` IN ({sql_in_list(shared)})")
	return "(" + " OR ".join(clauses) + ")"


def owned_has_permission(
	doc,
	ptype: str = "read",
	user: str | None = None,
	owner_fields: tuple[str, ...] = ("owner",),
	allow_admin: bool = True,
	allow_principal: bool = False,
) -> bool:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return False
	if allow_admin and is_admin(resolved):
		return True
	if allow_principal and is_principal(resolved):
		return True
	if _owner_match(doc, resolved, owner_fields):
		return True
	doctype = getattr(doc, "doctype", None)
	name = getattr(doc, "name", None)
	if doctype and name and _doc_is_shared(doctype, name, resolved, ptype=ptype):
		return True
	return False


# ---------------------------------------------------------------------------
# LMS Course & Course Chapter
# ---------------------------------------------------------------------------

def lms_course_query_conditions(user: str | None = None) -> str:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return "`tabLMS Course`.`published` = 1"
	if is_admin(resolved) or is_principal(resolved):
		return ""
	clauses = [
		"`tabLMS Course`.`published` = 1",
		_owner_sql("tabLMS Course", resolved, ("owner",)),
	]
	managed = get_user_courses_managed(resolved)
	if managed:
		clauses.append(f"`tabLMS Course`.`name` IN ({sql_in_list(managed)})")
	enrolled = get_user_enrolled_courses(resolved)
	if enrolled:
		clauses.append(f"`tabLMS Course`.`name` IN ({sql_in_list(enrolled)})")
	shared = get_shared_docnames("LMS Course", resolved)
	if shared:
		clauses.append(f"`tabLMS Course`.`name` IN ({sql_in_list(shared)})")
	return "(" + " OR ".join(clauses) + ")"


def lms_course_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	resolved = _resolve_user(user)
	if is_admin(resolved) or is_principal(resolved):
		return True
	if not is_authenticated(resolved):
		return ptype == "read" and bool(getattr(doc, "published", 0))
	if _owner_match(doc, resolved, ("owner",)):
		return True
	managed = get_user_courses_managed(resolved)
	if doc.name in managed:
		return True
	if _doc_is_shared("LMS Course", doc.name, resolved, ptype=ptype):
		return True
	if ptype == "read":
		if getattr(doc, "published", 0):
			return True
		if doc.name in get_user_enrolled_courses(resolved):
			return True
	return False


def course_chapter_query_conditions(user: str | None = None) -> str:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return (
			"`tabCourse Chapter`.`course` IN (SELECT name FROM `tabLMS Course` WHERE `published` = 1)"
		)
	if is_admin(resolved) or is_principal(resolved):
		return ""
	clauses = [
		_owner_sql("tabCourse Chapter", resolved, ("owner",)),
		"`tabCourse Chapter`.`course` IN (SELECT name FROM `tabLMS Course` WHERE `published` = 1)",
	]
	courses = set(get_user_courses_managed(resolved)) | set(get_user_enrolled_courses(resolved))
	if courses:
		clauses.append(f"`tabCourse Chapter`.`course` IN ({sql_in_list(courses)})")
	return "(" + " OR ".join(clauses) + ")"


def course_chapter_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	resolved = _resolve_user(user)
	if is_admin(resolved) or is_principal(resolved):
		return True
	course = getattr(doc, "course", None)
	if not is_authenticated(resolved):
		return ptype == "read" and bool(course and frappe.db.get_value("LMS Course", course, "published"))
	if _owner_match(doc, resolved, ("owner",)):
		return True
	if course and course in get_user_courses_managed(resolved):
		return True
	if ptype == "read" and course:
		if frappe.db.get_value("LMS Course", course, "published"):
			return True
		if course in get_user_enrolled_courses(resolved):
			return True
	return False


# ---------------------------------------------------------------------------
# Enrollments
# ---------------------------------------------------------------------------

def lms_enrollment_query_conditions(user: str | None = None) -> str:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return "1=0"
	if is_admin(resolved) or is_principal(resolved):
		return ""
	clauses = [_owner_sql("tabLMS Enrollment", resolved, ("member", "owner"))]
	managed = get_user_courses_managed(resolved)
	if managed:
		clauses.append(f"`tabLMS Enrollment`.`course` IN ({sql_in_list(managed)})")
	return "(" + " OR ".join(clauses) + ")"


def lms_enrollment_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return False
	if is_admin(resolved) or is_principal(resolved):
		return True
	if _owner_match(doc, resolved, ("member", "owner")):
		return True
	course = getattr(doc, "course", None)
	if course and course in get_user_courses_managed(resolved):
		return True
	return False


def lms_batch_enrollment_query_conditions(user: str | None = None) -> str:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return "1=0"
	if is_admin(resolved) or is_principal(resolved):
		return ""
	clauses = [_owner_sql("tabLMS Batch Enrollment", resolved, ("member", "owner"))]
	managed = get_user_batches_managed(resolved)
	if managed:
		clauses.append(f"`tabLMS Batch Enrollment`.`batch` IN ({sql_in_list(managed)})")
	return "(" + " OR ".join(clauses) + ")"


def lms_batch_enrollment_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return False
	if is_admin(resolved) or is_principal(resolved):
		return True
	if _owner_match(doc, resolved, ("member", "owner")):
		return True
	batch = getattr(doc, "batch", None)
	if batch and batch in get_user_batches_managed(resolved):
		return True
	return False


# ---------------------------------------------------------------------------
# Quizzes, Questions, Submissions, Attempts, Results
# ---------------------------------------------------------------------------

def lms_quiz_query_conditions(user: str | None = None) -> str:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return "1=0"
	if is_admin(resolved) or is_principal(resolved):
		return ""
	clauses = [_owner_sql("tabLMS Quiz", resolved, ("owner",))]
	courses = set(get_user_courses_managed(resolved)) | set(get_user_enrolled_courses(resolved))
	if courses:
		clauses.append(f"`tabLMS Quiz`.`course` IN ({sql_in_list(courses)})")
	shared = get_shared_docnames("LMS Quiz", resolved)
	if shared:
		clauses.append(f"`tabLMS Quiz`.`name` IN ({sql_in_list(shared)})")
	return "(" + " OR ".join(clauses) + ")"


def lms_quiz_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return False
	if is_admin(resolved) or is_principal(resolved):
		return True
	if _owner_match(doc, resolved, ("owner",)):
		return True
	course = getattr(doc, "course", None)
	if course and course in get_user_courses_managed(resolved):
		return True
	if _doc_is_shared("LMS Quiz", doc.name, resolved, ptype=ptype):
		return True
	if ptype == "read" and course and course in get_user_enrolled_courses(resolved):
		return True
	return False


def lms_question_query_conditions(user: str | None = None) -> str:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return "1=0"
	if is_admin(resolved) or is_principal(resolved):
		return ""
	clauses = [_owner_sql("tabLMS Question", resolved, ("owner",))]
	if is_instructor(resolved) or is_creator(resolved):
		managed = get_user_courses_managed(resolved)
		if managed:
			clauses.append(
				"`tabLMS Question`.`name` IN ("
				"SELECT qq.question FROM `tabLMS Quiz Question` qq "
				"INNER JOIN `tabLMS Quiz` q ON q.name = qq.parent "
				f"WHERE q.course IN ({sql_in_list(managed)}))"
			)
	return "(" + " OR ".join(clauses) + ")"


def lms_question_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return False
	if is_admin(resolved) or is_principal(resolved):
		return True
	if _owner_match(doc, resolved, ("owner",)):
		return True
	if ptype == "read" and (is_instructor(resolved) or is_creator(resolved)):
		managed = get_user_courses_managed(resolved)
		if managed:
			quiz_courses = frappe.db.sql(
				"""
				SELECT q.course FROM `tabLMS Quiz Question` qq
				INNER JOIN `tabLMS Quiz` q ON q.name = qq.parent
				WHERE qq.question = %s
				""",
				(doc.name,),
				pluck=True,
			)
			if any(c in managed for c in quiz_courses):
				return True
	return False


def _quiz_record_query_conditions(doctype: str, user: str | None = None) -> str:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return "1=0"
	if is_admin(resolved) or is_principal(resolved):
		return ""
	table = f"tab{doctype}"
	clauses = [_owner_sql(table, resolved, ("member", "owner"))]
	managed = get_user_courses_managed(resolved)
	if managed:
		clauses.append(
			f"`{table}`.`quiz` IN (SELECT name FROM `tabLMS Quiz` WHERE `course` IN ({sql_in_list(managed)}))"
		)
	return "(" + " OR ".join(clauses) + ")"


def _quiz_record_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return False
	if is_admin(resolved) or is_principal(resolved):
		return True
	if _owner_match(doc, resolved, ("member", "owner")):
		return True
	quiz = getattr(doc, "quiz", None)
	if quiz:
		course = frappe.db.get_value("LMS Quiz", quiz, "course")
		if course and course in get_user_courses_managed(resolved):
			return True
	return False


def lms_quiz_submission_query_conditions(user: str | None = None) -> str:
	return _quiz_record_query_conditions("LMS Quiz Submission", user)


def lms_quiz_submission_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	return _quiz_record_has_permission(doc, ptype, user)


def lms_quiz_attempt_query_conditions(user: str | None = None) -> str:
	return _quiz_record_query_conditions("LMS Quiz Attempt", user)


def lms_quiz_attempt_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	return _quiz_record_has_permission(doc, ptype, user)


def lms_quiz_result_query_conditions(user: str | None = None) -> str:
	return _quiz_record_query_conditions("LMS Quiz Result", user)


def lms_quiz_result_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	return _quiz_record_has_permission(doc, ptype, user)


# ---------------------------------------------------------------------------
# Assignments & Programming Exercises
# ---------------------------------------------------------------------------

def lms_assignment_query_conditions(user: str | None = None) -> str:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return "1=0"
	if is_admin(resolved) or is_principal(resolved):
		return ""
	clauses = [_owner_sql("tabLMS Assignment", resolved, ("owner",))]
	courses = set(get_user_courses_managed(resolved)) | set(get_user_enrolled_courses(resolved))
	if courses:
		clauses.append(f"`tabLMS Assignment`.`course` IN ({sql_in_list(courses)})")
	return "(" + " OR ".join(clauses) + ")"


def lms_assignment_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return False
	if is_admin(resolved) or is_principal(resolved):
		return True
	if _owner_match(doc, resolved, ("owner",)):
		return True
	course = getattr(doc, "course", None)
	if course and course in get_user_courses_managed(resolved):
		return True
	if ptype == "read" and course and course in get_user_enrolled_courses(resolved):
		return True
	return False


def lms_assignment_submission_query_conditions(user: str | None = None) -> str:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return "1=0"
	if is_admin(resolved) or is_principal(resolved):
		return ""
	clauses = [_owner_sql("tabLMS Assignment Submission", resolved, ("member", "owner"))]
	managed = get_user_courses_managed(resolved)
	if managed:
		clauses.append(
			"`tabLMS Assignment Submission`.`assignment` IN ("
			f"SELECT name FROM `tabLMS Assignment` WHERE `course` IN ({sql_in_list(managed)}))"
		)
	return "(" + " OR ".join(clauses) + ")"


def lms_assignment_submission_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return False
	if is_admin(resolved) or is_principal(resolved):
		return True
	if _owner_match(doc, resolved, ("member", "owner")):
		return True
	assignment = getattr(doc, "assignment", None)
	if assignment:
		course = frappe.db.get_value("LMS Assignment", assignment, "course")
		if course and course in get_user_courses_managed(resolved):
			return True
	return False


def lms_programming_exercise_query_conditions(user: str | None = None) -> str:
	return owned_query_conditions("LMS Programming Exercise", user, ("owner",), allow_admin=True, allow_principal=True)


def lms_programming_exercise_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	if ptype == "read" and is_authenticated(user):
		return True
	return owned_has_permission(doc, ptype, user, ("owner",), allow_admin=True, allow_principal=True)


def lms_programming_exercise_submission_query_conditions(user: str | None = None) -> str:
	return owned_query_conditions(
		"LMS Programming Exercise Submission", user, ("member", "owner"), allow_admin=True, allow_principal=True
	)


def lms_programming_exercise_submission_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	return owned_has_permission(
		doc, ptype, user, ("member", "owner"), allow_admin=True, allow_principal=True
	)


# ---------------------------------------------------------------------------
# Student Progress, Notes, Watch Duration, Certificates, Live Class Participant
# ---------------------------------------------------------------------------

def lms_course_progress_query_conditions(user: str | None = None) -> str:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return "1=0"
	if is_admin(resolved) or is_principal(resolved):
		return ""
	clauses = [_owner_sql("tabLMS Course Progress", resolved, ("member", "owner"))]
	managed = get_user_courses_managed(resolved)
	if managed:
		clauses.append(f"`tabLMS Course Progress`.`course` IN ({sql_in_list(managed)})")
	return "(" + " OR ".join(clauses) + ")"


def lms_course_progress_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return False
	if is_admin(resolved) or is_principal(resolved):
		return True
	if _owner_match(doc, resolved, ("member", "owner")):
		return True
	course = getattr(doc, "course", None)
	if ptype == "read" and course and course in get_user_courses_managed(resolved):
		return True
	return False


def lms_lesson_note_query_conditions(user: str | None = None) -> str:
	return owned_query_conditions("LMS Lesson Note", user, ("member", "owner"), allow_admin=True, allow_principal=False)


def lms_lesson_note_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	return owned_has_permission(doc, ptype, user, ("member", "owner"), allow_admin=True, allow_principal=False)


def lms_video_watch_duration_query_conditions(user: str | None = None) -> str:
	return owned_query_conditions("LMS Video Watch Duration", user, ("member", "owner"), allow_admin=True, allow_principal=True)


def lms_video_watch_duration_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	return owned_has_permission(doc, ptype, user, ("member", "owner"), allow_admin=True, allow_principal=True)


def lms_certificate_request_query_conditions(user: str | None = None) -> str:
	return owned_query_conditions(
		"LMS Certificate Request", user, ("member", "evaluator", "owner"), allow_admin=True, allow_principal=True
	)


def lms_certificate_request_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	return owned_has_permission(
		doc, ptype, user, ("member", "evaluator", "owner"), allow_admin=True, allow_principal=True
	)


def lms_certificate_evaluation_query_conditions(user: str | None = None) -> str:
	return owned_query_conditions(
		"LMS Certificate Evaluation", user, ("member", "evaluator", "owner"), allow_admin=True, allow_principal=True
	)


def lms_certificate_evaluation_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	return owned_has_permission(
		doc, ptype, user, ("member", "evaluator", "owner"), allow_admin=True, allow_principal=True
	)


def lms_live_class_participant_query_conditions(user: str | None = None) -> str:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return "1=0"
	if is_admin(resolved) or is_principal(resolved):
		return ""
	clauses = [_owner_sql("tabLMS Live Class Participant", resolved, ("participant", "owner"))]
	managed_batches = get_user_batches_managed(resolved)
	if managed_batches:
		clauses.append(
			"`tabLMS Live Class Participant`.`live_class` IN ("
			f"SELECT name FROM `tabLMS Live Class` WHERE `batch_name` IN ({sql_in_list(managed_batches)}))"
		)
	return "(" + " OR ".join(clauses) + ")"


def lms_live_class_participant_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return False
	if is_admin(resolved) or is_principal(resolved):
		return True
	if _owner_match(doc, resolved, ("participant", "owner")):
		return True
	live_class = getattr(doc, "live_class", None)
	if live_class:
		batch = frappe.db.get_value("LMS Live Class", live_class, "batch_name")
		if batch and batch in get_user_batches_managed(resolved):
			return True
	return False


# ---------------------------------------------------------------------------
# AI Assessment, Question Bank, Question Papers, Audit Logs
# ---------------------------------------------------------------------------

def ai_generation_log_query_conditions(user: str | None = None) -> str:
	return owned_query_conditions("AI Generation Log", user, ("owner",), allow_admin=True, allow_principal=True)


def ai_generation_log_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	return owned_has_permission(doc, ptype, user, ("owner",), allow_admin=True, allow_principal=True)


def ai_question_validation_query_conditions(user: str | None = None) -> str:
	return owned_query_conditions("AI Question Validation", user, ("owner",), allow_admin=True, allow_principal=True)


def ai_question_validation_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	return owned_has_permission(doc, ptype, user, ("owner",), allow_admin=True, allow_principal=True)


def ai_question_practice_log_query_conditions(user: str | None = None) -> str:
	return owned_query_conditions("AI Question Practice Log", user, ("user", "owner"), allow_admin=True, allow_principal=False)


def ai_question_practice_log_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	return owned_has_permission(doc, ptype, user, ("user", "owner"), allow_admin=True, allow_principal=False)


def previous_year_question_papers_query_conditions(user: str | None = None) -> str:
	return owned_query_conditions(
		"Previous Year Question Papers", user, ("owner",), allow_admin=True, allow_principal=True
	)


def previous_year_question_papers_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	return owned_has_permission(
		doc, ptype, user, ("owner",), allow_admin=True, allow_principal=True
	)


def previous_year_paper_analysis_query_conditions(user: str | None = None) -> str:
	return owned_query_conditions(
		"Previous Year Paper Analysis", user, ("owner",), allow_admin=True, allow_principal=True
	)


def previous_year_paper_analysis_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	return owned_has_permission(
		doc, ptype, user, ("owner",), allow_admin=True, allow_principal=True
	)


def question_paper_audit_log_query_conditions(user: str | None = None) -> str:
	return owned_query_conditions(
		"Question Paper Audit Log", user, ("performed_by", "owner"), allow_admin=True, allow_principal=True
	)


def question_paper_audit_log_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	return owned_has_permission(
		doc, ptype, user, ("performed_by", "owner"), allow_admin=True, allow_principal=True
	)


# ---------------------------------------------------------------------------
# E-Lab & IDE Workspace
# ---------------------------------------------------------------------------

def elab_project_query_conditions(user: str | None = None) -> str:
	return owned_query_conditions(
		"ELab Project", user, ("owner_user", "owner"), allow_admin=True, allow_principal=False
	)


def elab_project_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	return owned_has_permission(
		doc, ptype, user, ("owner_user", "owner"), allow_admin=True, allow_principal=False
	)


def lab_enrollment_query_conditions(user: str | None = None) -> str:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return "1=0"
	if is_admin(resolved) or is_principal(resolved):
		return ""
	clauses = [_owner_sql("tabLab Enrollment", resolved, ("student", "owner"))]
	managed = get_user_managed_labs(resolved)
	if managed:
		clauses.append(f"`tabLab Enrollment`.`programming_lab` IN ({sql_in_list(managed)})")
	return "(" + " OR ".join(clauses) + ")"


def lab_enrollment_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return False
	if is_admin(resolved) or is_principal(resolved):
		return True
	if _owner_match(doc, resolved, ("student", "owner")):
		return True
	lab = getattr(doc, "programming_lab", None)
	if lab and lab in get_user_managed_labs(resolved):
		return True
	return False


def lab_evaluation_query_conditions(user: str | None = None) -> str:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return "1=0"
	if is_admin(resolved) or is_principal(resolved):
		return ""
	clauses = [_owner_sql("tabLab Evaluation", resolved, ("student", "evaluator", "owner"))]
	managed = get_user_managed_labs(resolved)
	if managed:
		clauses.append(
			"`tabLab Evaluation`.`submission` IN ("
			"SELECT ls.name FROM `tabLab Submission` ls "
			"INNER JOIN `tabLab Experiment` le ON le.name = ls.experiment "
			f"WHERE le.programming_lab IN ({sql_in_list(managed)}))"
		)
	return "(" + " OR ".join(clauses) + ")"


def lab_evaluation_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return False
	if is_admin(resolved) or is_principal(resolved):
		return True
	if _owner_match(doc, resolved, ("student", "evaluator", "owner")):
		return True
	sub = getattr(doc, "submission", None)
	if sub:
		exp = frappe.db.get_value("Lab Submission", sub, "experiment")
		lab = frappe.db.get_value("Lab Experiment", exp, "programming_lab") if exp else None
		if lab and lab in get_user_managed_labs(resolved):
			return True
	return False


def lab_assignment_query_conditions(user: str | None = None) -> str:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return "1=0"
	if is_admin(resolved) or is_principal(resolved):
		return ""
	clauses = [_owner_sql("tabLab Assignment", resolved, ("owner",))]
	managed = get_user_managed_labs(resolved)
	if managed:
		clauses.append(f"`tabLab Assignment`.`programming_lab` IN ({sql_in_list(managed)})")
	return "(" + " OR ".join(clauses) + ")"


def lab_assignment_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	resolved = _resolve_user(user)
	if not is_authenticated(resolved):
		return False
	if is_admin(resolved) or is_principal(resolved):
		return True
	if _owner_match(doc, resolved, ("owner",)):
		return True
	lab = getattr(doc, "programming_lab", None)
	if lab and lab in get_user_managed_labs(resolved):
		return True
	return False
