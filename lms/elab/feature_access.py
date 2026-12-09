# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

"""Centralized Course-Level & Batch-Level e-Lab and IDE Feature Resolution."""

from __future__ import annotations

import json
import frappe
from frappe import _
from frappe.utils import cint, getdate, nowdate

from lms.rbac import (
	get_user_batches_managed,
	get_user_courses_managed,
	is_admin,
	is_creator,
	is_instructor,
	is_principal,
	require_authenticated,
)

SUPPORTED_PROGRAMMING_LANGUAGES = ("Python", "Java", "C", "C++", "SQL")


def parse_languages(raw: str | list | tuple | None) -> list[str]:
	if not raw:
		return []
	if isinstance(raw, (list, tuple)):
		items = raw
	else:
		s = str(raw).strip()
		if s.startswith("["):
			try:
				items = json.loads(s)
			except Exception:
				items = [x.strip() for x in s.split(",") if x.strip()]
		else:
			items = [x.strip() for x in s.replace("\n", ",").split(",") if x.strip()]

	canon = {lang.lower(): lang for lang in SUPPORTED_PROGRAMMING_LANGUAGES}
	result = []
	for item in items:
		key = str(item).strip().lower()
		if key in canon and canon[key] not in result:
			result.append(canon[key])
	return result


def _resolve_batch_for_course(
	course_row: dict,
	batch_name: str | None,
	user: str,
) -> dict:
	"""Resolve effective (enable_elab, enable_ide, allowed_languages, reason) for a single batch."""
	course_elab = bool(cint(course_row.get("enable_elab")))
	course_ide = bool(cint(course_row.get("enable_ide_workspace"))) and course_elab
	course_langs = parse_languages(course_row.get("supported_programming_languages"))
	if course_elab and not course_langs:
		course_langs = list(SUPPORTED_PROGRAMMING_LANGUAGES)
	allow_custom = bool(cint(course_row.get("allow_batch_level_customization")))

	# Rule 1: Course e-Lab OFF -> unavailable for all batches
	if not course_elab:
		return {
			"enable_elab": False,
			"enable_ide": False,
			"allowed_languages": [],
			"reason": "e-Lab is disabled at the course level.",
		}

	if not batch_name:
		return {
			"enable_elab": True,
			"enable_ide": course_ide,
			"allowed_languages": course_langs,
			"reason": "Resolved from course configuration.",
		}

	batch_row = frappe.db.get_value(
		"LMS Batch",
		batch_name,
		[
			"name",
			"lab_config_mode",
			"inherit_course_settings",
			"enable_elab",
			"enable_ide_workspace",
			"allowed_programming_languages",
			"lab_access_start_date",
			"lab_access_end_date",
		],
		as_dict=True,
	)
	if not batch_row:
		return {
			"enable_elab": False,
			"enable_ide": False,
			"allowed_languages": [],
			"reason": "Batch not found.",
		}

	mode = batch_row.get("lab_config_mode") or (
		"Inherit Course Settings" if cint(batch_row.get("inherit_course_settings", 1)) else "Customize Batch Settings"
	)

	# Date window check (applies when set on batch)
	today = getdate(nowdate())
	if batch_row.get("lab_access_start_date") and today < getdate(batch_row.get("lab_access_start_date")):
		return {
			"enable_elab": False,
			"enable_ide": False,
			"allowed_languages": [],
			"reason": "Batch lab access window has not started yet.",
		}
	if batch_row.get("lab_access_end_date") and today > getdate(batch_row.get("lab_access_end_date")):
		return {
			"enable_elab": False,
			"enable_ide": False,
			"allowed_languages": [],
			"reason": "Batch lab access window has ended.",
		}

	# Rule 6: Disable for This Batch
	if mode == "Disable for This Batch":
		return {
			"enable_elab": False,
			"enable_ide": False,
			"allowed_languages": [],
			"reason": "Practical learning is disabled for this batch.",
		}

	# Rule 4: Inherit Course Settings (or course disallows batch customization)
	if mode == "Inherit Course Settings" or not allow_custom:
		return {
			"enable_elab": True,
			"enable_ide": course_ide,
			"allowed_languages": course_langs,
			"reason": "Inherited from course settings.",
		}

	# Rule 5: Customize Batch Settings (clamped by course-level ceiling)
	batch_elab = bool(cint(batch_row.get("enable_elab"))) and course_elab
	batch_ide = bool(cint(batch_row.get("enable_ide_workspace"))) and batch_elab and course_ide
	batch_langs = parse_languages(batch_row.get("allowed_programming_languages"))
	if batch_langs:
		effective_langs = [lang for lang in batch_langs if lang in course_langs]
	else:
		effective_langs = course_langs if batch_elab else []

	return {
		"enable_elab": batch_elab,
		"enable_ide": batch_ide,
		"allowed_languages": effective_langs if batch_elab else [],
		"reason": "Resolved from batch customization within course limits.",
	}


def _compute_modules(enable_elab: bool, enable_ide: bool) -> list[str]:
	if enable_elab and enable_ide:
		return ["Practical Lab", "IDE Workspace"]
	if enable_elab:
		return ["Practical Lab", "Practical Assignments"]
	return []


def resolve_course_batch_lab_access(
	course: str,
	batch: str | None = None,
	user: str | None = None,
) -> dict:
	"""Centralized backend resolver for course + batch e-Lab & IDE feature availability."""
	user = user or frappe.session.user
	if not user or user == "Guest" or not course:
		return {
			"course": course,
			"batch": batch,
			"has_access": False,
			"enable_elab": False,
			"enable_ide": False,
			"allowed_languages": [],
			"modules": [],
			"reason": "Authentication and course are required.",
		}

	course_row = frappe.db.get_value(
		"LMS Course",
		course,
		[
			"name",
			"enable_elab",
			"enable_ide_workspace",
			"supported_programming_languages",
			"allow_batch_level_customization",
		],
		as_dict=True,
	)
	if not course_row:
		return {
			"course": course,
			"batch": batch,
			"has_access": False,
			"enable_elab": False,
			"enable_ide": False,
			"allowed_languages": [],
			"modules": [],
			"reason": "Course not found.",
		}

	is_privileged = is_admin(user) or is_principal(user)
	is_course_staff = (is_instructor(user) or is_creator(user)) and course in get_user_courses_managed(user)
	is_batch_staff = is_instructor(user) and bool(batch and batch in get_user_batches_managed(user))

	if is_privileged or is_course_staff or is_batch_staff:
		resolved = _resolve_batch_for_course(course_row, batch, user)
		return {
			"course": course,
			"batch": batch,
			"has_access": resolved["enable_elab"],
			"enable_elab": resolved["enable_elab"],
			"enable_ide": resolved["enable_ide"],
			"allowed_languages": resolved["allowed_languages"],
			"modules": _compute_modules(resolved["enable_elab"], resolved["enable_ide"]),
			"reason": resolved["reason"],
		}

	# Student / Enrolled Member check
	if batch:
		is_batch_member = bool(frappe.db.exists("LMS Batch Enrollment", {"batch": batch, "member": user}))
		if not is_batch_member:
			return {
				"course": course,
				"batch": batch,
				"has_access": False,
				"enable_elab": False,
				"enable_ide": False,
				"allowed_languages": [],
				"modules": [],
				"reason": "User is not enrolled in the specified batch.",
			}
		resolved = _resolve_batch_for_course(course_row, batch, user)
		return {
			"course": course,
			"batch": batch,
			"has_access": resolved["enable_elab"],
			"enable_elab": resolved["enable_elab"],
			"enable_ide": resolved["enable_ide"],
			"allowed_languages": resolved["allowed_languages"],
			"modules": _compute_modules(resolved["enable_elab"], resolved["enable_ide"]),
			"reason": resolved["reason"],
		}

	# Find student's enrolled batches that include this course
	student_batches = frappe.get_all("LMS Batch Enrollment", filters={"member": user}, pluck="batch")
	course_batches = []
	if student_batches:
		course_batches = frappe.get_all(
			"Batch Course",
			filters={"parenttype": "LMS Batch", "parent": ["in", student_batches], "course": course},
			pluck="parent",
		)

	if course_batches:
		any_elab = False
		any_ide = False
		langs: list[str] = []
		for b in course_batches:
			res = _resolve_batch_for_course(course_row, b, user)
			if res["enable_elab"]:
				any_elab = True
			if res["enable_ide"]:
				any_ide = True
			for l in res["allowed_languages"]:
				if l not in langs:
					langs.append(l)
		return {
			"course": course,
			"batch": course_batches[0],
			"has_access": any_elab,
			"enable_elab": any_elab,
			"enable_ide": any_ide,
			"allowed_languages": langs,
			"modules": _compute_modules(any_elab, any_ide),
			"reason": "Resolved from enrolled batch membership.",
		}

	# Direct course enrollment (LMS Enrollment without batch)
	if frappe.db.exists("LMS Enrollment", {"course": course, "member": user}):
		resolved = _resolve_batch_for_course(course_row, None, user)
		return {
			"course": course,
			"batch": None,
			"has_access": resolved["enable_elab"],
			"enable_elab": resolved["enable_elab"],
			"enable_ide": resolved["enable_ide"],
			"allowed_languages": resolved["allowed_languages"],
			"modules": _compute_modules(resolved["enable_elab"], resolved["enable_ide"]),
			"reason": resolved["reason"],
		}

	return {
		"course": course,
		"batch": None,
		"has_access": False,
		"enable_elab": False,
		"enable_ide": False,
		"allowed_languages": [],
		"modules": [],
		"reason": "User is not enrolled in this course or any associated batch.",
	}


@frappe.whitelist()
def get_course_lab_access(course: str, batch: str | None = None) -> dict:
	user = require_authenticated()
	return resolve_course_batch_lab_access(course=course, batch=batch, user=user)


@frappe.whitelist()
def update_course_lab_config(
	course: str,
	enable_elab: int | bool = 0,
	enable_ide_workspace: int | bool = 0,
	supported_programming_languages: str | list | None = None,
	allow_batch_level_customization: int | bool = 1,
) -> dict:
	user = require_authenticated()
	if not (
		is_admin(user)
		or is_principal(user)
		or ((is_instructor(user) or is_creator(user)) and course in get_user_courses_managed(user))
	):
		frappe.throw(_("You do not have permission to configure e-Lab/IDE for this course."), frappe.PermissionError)

	doc = frappe.get_doc("LMS Course", course)
	elab_on = cint(enable_elab)
	ide_on = cint(enable_ide_workspace)
	if ide_on and not elab_on:
		frappe.throw(_("IDE Workspace cannot be enabled without enabling e-Lab first."))

	langs = parse_languages(supported_programming_languages)
	doc.enable_elab = elab_on
	doc.enable_ide_workspace = ide_on
	doc.supported_programming_languages = ", ".join(langs)
	doc.allow_batch_level_customization = cint(allow_batch_level_customization)
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	return {
		"course": doc.name,
		"enable_elab": bool(doc.enable_elab),
		"enable_ide_workspace": bool(doc.enable_ide_workspace),
		"supported_programming_languages": langs,
		"allow_batch_level_customization": bool(doc.allow_batch_level_customization),
	}


@frappe.whitelist()
def update_batch_lab_config(
	batch: str,
	lab_config_mode: str = "Inherit Course Settings",
	enable_elab: int | bool = 0,
	enable_ide_workspace: int | bool = 0,
	allowed_programming_languages: str | list | None = None,
	lab_access_start_date: str | None = None,
	lab_access_end_date: str | None = None,
) -> dict:
	user = require_authenticated()
	if not (
		is_admin(user)
		or is_principal(user)
		or (is_instructor(user) and batch in get_user_batches_managed(user))
	):
		frappe.throw(_("You do not have permission to configure e-Lab/IDE for this batch."), frappe.PermissionError)

	doc = frappe.get_doc("LMS Batch", batch)
	doc.lab_config_mode = lab_config_mode
	doc.inherit_course_settings = 1 if lab_config_mode == "Inherit Course Settings" else 0
	doc.enable_elab = 0 if lab_config_mode == "Disable for This Batch" else cint(enable_elab)
	doc.enable_ide_workspace = 0 if lab_config_mode == "Disable for This Batch" else cint(enable_ide_workspace)
	doc.allowed_programming_languages = ", ".join(parse_languages(allowed_programming_languages))
	doc.lab_access_start_date = lab_access_start_date or None
	doc.lab_access_end_date = lab_access_end_date or None
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	return {
		"batch": doc.name,
		"lab_config_mode": doc.lab_config_mode,
		"enable_elab": bool(doc.enable_elab),
		"enable_ide_workspace": bool(doc.enable_ide_workspace),
		"allowed_programming_languages": parse_languages(doc.allowed_programming_languages),
	}
