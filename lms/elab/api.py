# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

from __future__ import annotations

import json
from typing import Any

import frappe
from frappe import _
from frappe.utils import now_datetime

from lms.elab.evaluation import (
	compare_output,
	evaluate_submission as run_auto_evaluation,
	record_manual_evaluation,
	sanitize_test_results_for_student,
)
from lms.elab.execution import execution_service, sql_execution_adapter
from lms.elab.execution.language_registry import (
	LANGUAGE_SPECS,
	SUPPORTED_LANGUAGES,
	is_supported_language,
)
from lms.elab.permissions import (
	can_access_experiment,
	can_access_lab,
	can_manage_lab,
	get_authorized_lab_names,
	get_managed_lab_names,
	is_admin_user,
	is_supervisor_user,
	is_teacher_user,
	require_authenticated,
)


def _parse_json_arg(val: Any) -> Any:
	if isinstance(val, str):
		try:
			return json.loads(val)
		except Exception:
			return val
	return val


@frappe.whitelist()
def get_my_labs(course: str | None = None, batch: str | None = None) -> dict[str, Any]:
	user = require_authenticated()
	authorized_names = get_authorized_lab_names(user)
	managed_names = set(get_managed_lab_names(user))

	filters: dict[str, Any] = {}
	if course:
		filters["course"] = course
	elif batch:
		batch_courses = frappe.get_all("Batch Course", filters={"parent": batch}, pluck="course")
		if batch_courses:
			or_filters = [["batch", "=", batch], ["course", "in", batch_courses]]
		else:
			filters["batch"] = batch

	my_labs: list[dict[str, Any]] = []
	if authorized_names:
		filters_auth = dict(filters, name=["in", authorized_names])
		query_kwargs: dict[str, Any] = {
			"filters": filters_auth,
			"fields": [
				"name",
				"title",
				"course",
				"batch",
				"instructor",
				"is_standalone",
				"published",
				"academic_period",
				"description",
			],
			"order_by": "modified desc",
		}
		if batch and not course and "batch" not in filters:
			query_kwargs["or_filters"] = or_filters
		my_labs = frappe.get_all("Programming Lab", **query_kwargs)

	for lab in my_labs:
		lab["can_manage"] = lab["name"] in managed_names or is_admin_user(user)
		lab["experiment_count"] = frappe.db.count(
			"Lab Experiment",
			{"programming_lab": lab["name"]} if lab["can_manage"] else {"programming_lab": lab["name"], "published": 1},
		)
		if lab.get("course"):
			lab["course_title"] = frappe.db.get_value("LMS Course", lab["course"], "title")

	# Available standalone published labs that the student is not yet enrolled in
	avail_filters: dict[str, Any] = {"is_standalone": 1, "published": 1}
	if authorized_names:
		avail_filters["name"] = ["not in", authorized_names]
	if course:
		avail_filters["course"] = course
	available_labs = frappe.get_all(
		"Programming Lab",
		filters=avail_filters,
		fields=["name", "title", "course", "instructor", "is_standalone", "published", "description"],
		order_by="modified desc",
	)

	# Student assignments & drafts summary
	assignments = []
	if authorized_names:
		assignments = frappe.get_all(
			"Lab Assignment",
			filters={"programming_lab": ["in", authorized_names], "published": 1},
			fields=["name", "title", "programming_lab", "experiment", "due_date", "max_submissions"],
			order_by="due_date asc",
		)

	drafts = frappe.get_all(
		"Lab Draft",
		filters={"student": user},
		fields=["name", "experiment", "language", "last_saved_at"],
		order_by="last_saved_at desc",
		limit=20,
	)

	return {
		"labs": my_labs,
		"available_labs": available_labs,
		"assignments": assignments,
		"drafts": drafts,
		"can_create_lab": is_admin_user(user) or is_teacher_user(user),
		"is_supervisor": is_supervisor_user(user),
		"is_admin": is_admin_user(user),
	}


@frappe.whitelist()
def enroll_in_lab(lab: str) -> dict[str, Any]:
	user = require_authenticated()
	row = frappe.db.get_value("Programming Lab", lab, ["published", "is_standalone"], as_dict=True)
	if not row or not row.published or not row.is_standalone:
		frappe.throw(_("This lab is not open for self-enrollment."), frappe.PermissionError)
	if not frappe.db.exists("Lab Enrollment", {"programming_lab": lab, "student": user}):
		doc = frappe.get_doc(
			{
				"doctype": "Lab Enrollment",
				"programming_lab": lab,
				"student": user,
				"status": "Active",
				"enrolled_on": now_datetime(),
			}
		)
		doc.insert(ignore_permissions=True)
	return {"enrolled": True, "programming_lab": lab}


@frappe.whitelist()
def get_lab_experiments(lab: str) -> dict[str, Any]:
	user = require_authenticated()
	if not can_access_lab(lab, user):
		frappe.throw(_("You do not have permission to access this Programming Lab."), frappe.PermissionError)

	can_manage = can_manage_lab(lab, user)
	lab_doc = frappe.get_doc("Programming Lab", lab)

	exp_filters: dict[str, Any] = {"programming_lab": lab}
	if not can_manage and not is_supervisor_user(user) and not is_admin_user(user):
		exp_filters["published"] = 1

	experiments = frappe.get_all(
		"Lab Experiment",
		filters=exp_filters,
		fields=[
			"name",
			"title",
			"difficulty",
			"published",
			"sequence_order",
			"evaluation_mode",
			"total_marks",
			"automatic_marks",
			"manual_marks",
			"is_sql_exercise",
			"time_limit_seconds",
			"memory_limit_mb",
		],
		order_by="sequence_order asc, creation asc",
	)

	for exp in experiments:
		latest_sub = frappe.get_all(
			"Lab Submission",
			filters={"experiment": exp["name"], "student": user},
			fields=["name", "evaluation_status", "execution_status", "final_marks", "published", "submitted_at"],
			order_by="submitted_at desc",
			limit=1,
		)
		exp["my_latest_submission"] = latest_sub[0] if latest_sub else None

	return {
		"lab": {
			"name": lab_doc.name,
			"title": lab_doc.title,
			"course": lab_doc.course,
			"batch": lab_doc.batch,
			"description": lab_doc.description,
			"published": lab_doc.published,
			"is_standalone": lab_doc.is_standalone,
			"allowed_languages": [r.language for r in (lab_doc.allowed_languages or [])] or SUPPORTED_LANGUAGES,
		},
		"can_manage": can_manage,
		"experiments": experiments,
	}


@frappe.whitelist()
def get_experiment_details(experiment: str) -> dict[str, Any]:
	user = require_authenticated()
	if not can_access_experiment(experiment, user):
		frappe.throw(_("You do not have permission to access this experiment."), frappe.PermissionError)

	exp = frappe.get_doc("Lab Experiment", experiment)
	can_manage = can_manage_lab(exp.programming_lab, user)

	# Determine allowed languages (experiment override -> lab override -> all 7)
	exp_langs = [{"language": r.language, "starter_code": r.starter_code} for r in (exp.allowed_languages or [])]
	if not exp_langs:
		lab_doc = frappe.get_doc("Programming Lab", exp.programming_lab)
		exp_langs = [{"language": r.language, "starter_code": r.starter_code} for r in (lab_doc.allowed_languages or [])]
	if not exp_langs:
		exp_langs = [{"language": lang, "starter_code": ""} for lang in SUPPORTED_LANGUAGES]

	languages_meta = []
	for item in exp_langs:
		lang = item["language"]
		if is_supported_language(lang):
			spec = LANGUAGE_SPECS[lang]
			languages_meta.append(
				{
					"language": lang,
					"monaco_id": spec["monaco_id"],
					"filename": spec["filename"],
					"multi_file": spec["multi_file"],
					"starter_code": item.get("starter_code") or spec["starter_code"],
				}
			)

	# Public test cases ONLY for students; all test cases for teachers/admins
	tc_filters: dict[str, Any] = {"experiment": exp.name}
	if not can_manage and not is_admin_user(user):
		tc_filters["is_hidden"] = 0

	test_cases = frappe.get_all(
		"Lab Test Case",
		filters=tc_filters,
		fields=["name", "title", "is_hidden", "input_data", "expected_output", "marks", "compare_mode"],
		order_by="sequence_order asc, creation asc",
	)

	drafts = frappe.get_all(
		"Lab Draft",
		filters={"experiment": exp.name, "student": user},
		fields=["name", "language", "source_code", "custom_input", "last_saved_at"],
		order_by="last_saved_at desc",
	)

	assignments = frappe.get_all(
		"Lab Assignment",
		filters={"experiment": exp.name, "published": 1},
		fields=["name", "title", "due_date", "max_submissions", "instructions"],
		order_by="due_date asc",
	)

	return {
		"experiment": {
			"name": exp.name,
			"title": exp.title,
			"programming_lab": exp.programming_lab,
			"course": exp.course,
			"difficulty": exp.difficulty,
			"published": exp.published,
			"problem_statement": exp.problem_statement,
			"instructions": exp.instructions,
			"sample_input": exp.sample_input,
			"expected_output": exp.expected_output,
			"sample_code": exp.sample_code if can_manage else None,
			"evaluation_mode": exp.evaluation_mode,
			"total_marks": exp.total_marks,
			"automatic_marks": exp.automatic_marks,
			"manual_marks": exp.manual_marks,
			"time_limit_seconds": exp.time_limit_seconds,
			"memory_limit_mb": exp.memory_limit_mb,
			"is_sql_exercise": exp.is_sql_exercise,
			"sql_setup_script": exp.sql_setup_script if (can_manage or exp.is_sql_exercise) else None,
			"evaluation_criteria": [
				{"criterion": r.criterion, "max_marks": r.max_marks, "description": r.description}
				for r in (exp.evaluation_criteria or [])
			],
			"attachments": [
				{"title": r.title, "file": r.file, "description": r.description}
				for r in (exp.attachments or [])
			],
		},
		"can_manage": can_manage,
		"languages": languages_meta,
		"public_test_cases": test_cases,
		"drafts": drafts,
		"assignments": assignments,
	}


@frappe.whitelist()
def save_lab_draft(
	experiment: str,
	language: str,
	source_code: str,
	custom_input: str = "",
	additional_files: list[dict[str, str]] | str | None = None,
) -> dict[str, Any]:
	user = require_authenticated()
	if not can_access_experiment(experiment, user):
		frappe.throw(_("You do not have permission to access this experiment."), frappe.PermissionError)
	if not is_supported_language(language):
		frappe.throw(_("Unsupported language: {0}").format(language))

	extra_files = _parse_json_arg(additional_files) or []
	existing = frappe.db.get_value(
		"Lab Draft",
		{"experiment": experiment, "student": user, "language": language},
		"name",
	)
	if existing:
		doc = frappe.get_doc("Lab Draft", existing)
	else:
		doc = frappe.get_doc(
			{
				"doctype": "Lab Draft",
				"experiment": experiment,
				"student": user,
				"language": language,
			}
		)

	doc.source_code = source_code or ""
	doc.custom_input = custom_input or ""
	doc.last_saved_at = now_datetime()
	doc.additional_files = []
	for f in extra_files:
		if isinstance(f, dict) and f.get("filename"):
			doc.append("additional_files", {"filename": f["filename"], "content": f.get("content", "")})
	doc.save(ignore_permissions=True)
	return {"draft": doc.name, "last_saved_at": str(doc.last_saved_at)}


@frappe.whitelist()
def execute_lab_code(
	experiment: str,
	language: str,
	source_code: str,
	custom_input: str = "",
	additional_files: list[dict[str, str]] | str | None = None,
	run_sample_tests: bool | int = False,
) -> dict[str, Any]:
	user = require_authenticated()
	if not can_access_experiment(experiment, user):
		frappe.throw(_("You do not have permission to access this experiment."), frappe.PermissionError)

	exp = frappe.get_doc("Lab Experiment", experiment)
	extra_files = _parse_json_arg(additional_files) or []

	if not run_sample_tests:
		return execution_service.execute_program(
			experiment=exp.name,
			student=user,
			language=language,
			source_code=source_code,
			stdin=custom_input or "",
			time_limit=float(exp.time_limit_seconds or 5.0),
			memory_limit_mb=int(exp.memory_limit_mb or 256),
			additional_files=extra_files,
			is_evaluation=False,
		)

	# Run ONLY public (non-hidden) test cases
	public_tcs = frappe.get_all(
		"Lab Test Case",
		filters={"experiment": exp.name, "is_hidden": 0},
		fields=["name", "title", "input_data", "expected_output", "compare_mode", "marks"],
		order_by="sequence_order asc, creation asc",
	)
	results = []
	last_exec: dict[str, Any] = {}
	for tc in public_tcs:
		if language == "SQL" or exp.is_sql_exercise:
			matched, res, expected_str = sql_execution_adapter.evaluate_sql_query(
				student_sql=source_code,
				setup_script=exp.sql_setup_script or "",
				expected_query=tc.get("input_data") or exp.sql_expected_query or "",
				expected_output=tc.get("expected_output") or "",
				time_limit=float(exp.time_limit_seconds or 5.0),
			)
		else:
			res = execution_service.execute_program(
				experiment=exp.name,
				student=user,
				language=language,
				source_code=source_code,
				stdin=tc.get("input_data") or "",
				time_limit=float(exp.time_limit_seconds or 5.0),
				memory_limit_mb=int(exp.memory_limit_mb or 256),
				additional_files=extra_files,
				is_evaluation=False,
			)
			expected_str = tc.get("expected_output") or ""
			matched = (
				res.get("status") == "Accepted"
				and compare_output(res.get("stdout"), expected_str, tc.get("compare_mode") or "Trimmed")
			)
		last_exec = res
		results.append(
			{
				"test_case_title": tc["title"],
				"passed": matched,
				"status": "Passed" if matched else ("Wrong Answer" if res.get("status") == "Accepted" else res.get("status")),
				"actual_output": res.get("stdout") or "",
				"expected_output": expected_str,
				"error_output": res.get("compile_output") or res.get("stderr") or "",
				"execution_time_ms": res.get("execution_time_ms") or 0,
			}
		)

	return {
		"status": last_exec.get("status", "Accepted"),
		"provider": last_exec.get("provider"),
		"runtime_version": last_exec.get("runtime_version"),
		"stdout": last_exec.get("stdout", ""),
		"stderr": last_exec.get("stderr", ""),
		"compile_output": last_exec.get("compile_output", ""),
		"execution_time_ms": last_exec.get("execution_time_ms", 0),
		"sample_test_results": results,
	}


@frappe.whitelist()
def submit_lab_solution(
	experiment: str,
	language: str,
	source_code: str,
	assignment: str | None = None,
	additional_files: list[dict[str, str]] | str | None = None,
	run_async: bool | int = False,
) -> dict[str, Any]:
	user = require_authenticated()
	if not can_access_experiment(experiment, user):
		frappe.throw(_("You do not have permission to submit to this experiment."), frappe.PermissionError)

	execution_service.validate_code_payload(language, source_code)
	exp = frappe.get_doc("Lab Experiment", experiment)

	if assignment:
		assign_doc = frappe.get_doc("Lab Assignment", assignment)
		if assign_doc.due_date and now_datetime() > assign_doc.due_date:
			frappe.throw(_("Submission deadline has passed for this assignment."))
		if assign_doc.max_submissions and int(assign_doc.max_submissions) > 0:
			prev_count = frappe.db.count(
				"Lab Submission",
				{"experiment": exp.name, "student": user, "assignment": assignment},
			)
			if prev_count >= int(assign_doc.max_submissions):
				frappe.throw(_("Maximum submission limit ({0}) reached.").format(assign_doc.max_submissions))

	attempt = frappe.db.count("Lab Submission", {"experiment": exp.name, "student": user}) + 1
	extra_files = _parse_json_arg(additional_files) or []

	sub = frappe.get_doc(
		{
			"doctype": "Lab Submission",
			"experiment": exp.name,
			"assignment": assignment,
			"student": user,
			"language": language,
			"source_code": source_code,
			"submitted_at": now_datetime(),
			"attempt_number": attempt,
			"execution_status": "Pending",
			"evaluation_status": "Pending",
			"max_marks": float(exp.total_marks or 0),
		}
	)
	for f in extra_files:
		if isinstance(f, dict) and f.get("filename"):
			sub.append("additional_files", {"filename": f["filename"], "content": f.get("content", "")})
	sub.insert(ignore_permissions=True)

	if run_async:
		frappe.enqueue(
			"lms.elab.evaluation.evaluate_submission",
			submission_name=sub.name,
			queue="default",
		)
		return {"submission": sub.name, "status": "Queued", "attempt_number": attempt}

	run_auto_evaluation(sub.name)
	return get_submission_results(sub.name)


@frappe.whitelist()
def get_submission_status(submission: str) -> dict[str, Any]:
	user = require_authenticated()
	sub = frappe.get_doc("Lab Submission", submission)
	if sub.student != user and not can_manage_lab(sub.programming_lab, user) and not is_admin_user(user) and not is_supervisor_user(user):
		frappe.throw(_("Not permitted."), frappe.PermissionError)
	return {
		"submission": sub.name,
		"execution_status": sub.execution_status,
		"evaluation_status": sub.evaluation_status,
		"passed_test_cases": sub.passed_test_cases,
		"total_test_cases": sub.total_test_cases,
		"automatic_marks": sub.automatic_marks,
		"manual_marks": sub.manual_marks,
		"final_marks": sub.final_marks if (sub.published or sub.student != user) else sub.automatic_marks,
		"published": sub.published,
	}


@frappe.whitelist()
def get_submission_results(submission: str) -> dict[str, Any]:
	user = require_authenticated()
	sub = frappe.get_doc("Lab Submission", submission)
	is_staff = can_manage_lab(sub.programming_lab, user) or is_admin_user(user) or is_supervisor_user(user)
	if sub.student != user and not is_staff:
		frappe.throw(_("You do not have permission to view this submission."), frappe.PermissionError)

	rows = [
		{
			"test_case": r.test_case,
			"test_case_title": r.test_case_title,
			"is_hidden": r.is_hidden,
			"passed": r.passed,
			"marks_awarded": r.marks_awarded,
			"max_marks": r.max_marks,
			"status": r.status,
			"actual_output": r.actual_output,
			"expected_output": r.expected_output,
			"error_output": r.error_output,
			"execution_time_ms": r.execution_time_ms,
			"memory_kb": r.memory_kb,
		}
		for r in (sub.test_case_results or [])
	]
	if not is_staff:
		rows = sanitize_test_results_for_student(rows)

	evaluations = frappe.get_all(
		"Lab Evaluation",
		filters={"submission": sub.name},
		fields=["name", "evaluator", "evaluated_at", "automatic_marks", "manual_marks", "final_marks", "status", "comments"],
		order_by="evaluated_at desc",
	)

	return {
		"submission": {
			"name": sub.name,
			"experiment": sub.experiment,
			"programming_lab": sub.programming_lab,
			"course": sub.course,
			"student": sub.student,
			"student_name": sub.student_name,
			"language": sub.language,
			"source_code": sub.source_code,
			"submitted_at": str(sub.submitted_at),
			"attempt_number": sub.attempt_number,
			"provider_used": sub.provider_used,
			"runtime_version": sub.runtime_version,
			"execution_status": sub.execution_status,
			"evaluation_status": sub.evaluation_status,
			"total_test_cases": sub.total_test_cases,
			"passed_test_cases": sub.passed_test_cases,
			"automatic_marks": sub.automatic_marks,
			"manual_marks": sub.manual_marks if (is_staff or sub.published) else None,
			"final_marks": sub.final_marks if (is_staff or sub.published) else sub.automatic_marks,
			"max_marks": sub.max_marks,
			"teacher_comments": sub.teacher_comments if (is_staff or sub.published) else None,
			"evaluated_by": sub.evaluated_by,
			"evaluated_at": str(sub.evaluated_at) if sub.evaluated_at else None,
			"published": sub.published,
		},
		"test_case_results": rows,
		"evaluations": evaluations if (is_staff or sub.published) else [],
	}


@frappe.whitelist()
def get_my_submissions(
	lab: str | None = None,
	experiment: str | None = None,
	course: str | None = None,
) -> list[dict[str, Any]]:
	user = require_authenticated()
	filters: dict[str, Any] = {"student": user}
	if lab:
		filters["programming_lab"] = lab
	if experiment:
		filters["experiment"] = experiment
	if course:
		filters["course"] = course

	rows = frappe.get_all(
		"Lab Submission",
		filters=filters,
		fields=[
			"name",
			"experiment",
			"programming_lab",
			"course",
			"language",
			"submitted_at",
			"attempt_number",
			"execution_status",
			"evaluation_status",
			"passed_test_cases",
			"total_test_cases",
			"automatic_marks",
			"manual_marks",
			"final_marks",
			"max_marks",
			"published",
			"teacher_comments",
		],
		order_by="submitted_at desc",
		limit=100,
	)
	for r in rows:
		r["experiment_title"] = frappe.db.get_value("Lab Experiment", r["experiment"], "title")
		if not r["published"]:
			r["manual_marks"] = None
			r["final_marks"] = r["automatic_marks"]
	return rows


@frappe.whitelist()
def create_lab(
	title: str,
	course: str | None = None,
	batch: str | None = None,
	is_standalone: bool | int = 0,
	published: bool | int = 1,
	description: str = "",
	academic_period: str = "",
	allowed_languages: list[str] | str | None = None,
	default_time_limit: float = 5.0,
	default_memory_limit_mb: int = 256,
) -> dict[str, Any]:
	user = require_authenticated()
	if not is_admin_user(user) and not is_teacher_user(user):
		frappe.throw(_("Only instructors, course creators, or administrators can create labs."), frappe.PermissionError)

	langs = _parse_json_arg(allowed_languages) or []
	doc = frappe.get_doc(
		{
			"doctype": "Programming Lab",
			"title": title,
			"course": course or None,
			"batch": batch or None,
			"instructor": user,
			"is_standalone": 1 if is_standalone else 0,
			"published": 1 if published else 0,
			"description": description,
			"academic_period": academic_period,
			"default_time_limit": float(default_time_limit or 5.0),
			"default_memory_limit_mb": int(default_memory_limit_mb or 256),
		}
	)
	for lang in langs:
		if is_supported_language(lang):
			doc.append("allowed_languages", {"language": lang})
	doc.insert(ignore_permissions=True)
	return {"name": doc.name, "title": doc.title}


@frappe.whitelist()
def update_lab(
	lab: str,
	title: str | None = None,
	course: str | None = None,
	batch: str | None = None,
	is_standalone: bool | int | None = None,
	published: bool | int | None = None,
	description: str | None = None,
	academic_period: str | None = None,
	allowed_languages: list[str] | str | None = None,
	default_time_limit: float | None = None,
	default_memory_limit_mb: int | None = None,
) -> dict[str, Any]:
	user = require_authenticated()
	if not frappe.db.exists("Programming Lab", lab):
		frappe.throw(_("Programming Lab not found."), frappe.DoesNotExistError)
	if not can_manage_lab(lab, user):
		frappe.throw(
			_("You do not have permission to edit this Programming Lab."),
			frappe.PermissionError,
		)

	doc = frappe.get_doc("Programming Lab", lab)
	if title is not None:
		if not str(title).strip():
			frappe.throw(_("Lab title cannot be empty."))
		doc.title = str(title).strip()
	if course is not None:
		doc.course = course or None
	if batch is not None:
		doc.batch = batch or None
	if is_standalone is not None:
		doc.is_standalone = 1 if int(is_standalone) else 0
	if published is not None:
		doc.published = 1 if int(published) else 0
	if description is not None:
		doc.description = description
	if academic_period is not None:
		doc.academic_period = academic_period
	if default_time_limit is not None:
		doc.default_time_limit = float(default_time_limit or 5.0)
	if default_memory_limit_mb is not None:
		doc.default_memory_limit_mb = int(default_memory_limit_mb or 256)
	if allowed_languages is not None:
		langs = _parse_json_arg(allowed_languages) or []
		doc.set("allowed_languages", [])
		for lang in langs:
			if is_supported_language(lang):
				doc.append("allowed_languages", {"language": lang})

	doc.save(ignore_permissions=True)
	return {"name": doc.name, "title": doc.title}


@frappe.whitelist()
def delete_lab(lab: str) -> dict[str, Any]:
	user = require_authenticated()
	if not frappe.db.exists("Programming Lab", lab):
		frappe.throw(_("Programming Lab not found."), frappe.DoesNotExistError)
	if not can_manage_lab(lab, user):
		frappe.throw(
			_("You do not have permission to delete this Programming Lab."),
			frappe.PermissionError,
		)

	if frappe.db.exists("Lab Submission", {"programming_lab": lab}):
		frappe.throw(
			_("Cannot delete this Programming Lab because student submissions exist. Unpublish it instead."),
			frappe.ValidationError,
		)

	for exp_name in frappe.get_all("Lab Experiment", filters={"programming_lab": lab}, pluck="name"):
		for draft_name in frappe.get_all("Lab Draft", filters={"experiment": exp_name}, pluck="name"):
			frappe.delete_doc("Lab Draft", draft_name, ignore_permissions=True, force=True)
		for exec_name in frappe.get_all("Lab Execution", filters={"experiment": exp_name}, pluck="name"):
			frappe.delete_doc("Lab Execution", exec_name, ignore_permissions=True, force=True)
		for assign_name in frappe.get_all("Lab Assignment", filters={"experiment": exp_name}, pluck="name"):
			frappe.delete_doc("Lab Assignment", assign_name, ignore_permissions=True, force=True)
		frappe.delete_doc("Lab Experiment", exp_name, ignore_permissions=True, force=True)

	for assign_name in frappe.get_all("Lab Assignment", filters={"programming_lab": lab}, pluck="name"):
		frappe.delete_doc("Lab Assignment", assign_name, ignore_permissions=True, force=True)
	for enroll_name in frappe.get_all("Lab Enrollment", filters={"programming_lab": lab}, pluck="name"):
		frappe.delete_doc("Lab Enrollment", enroll_name, ignore_permissions=True, force=True)

	frappe.delete_doc("Programming Lab", lab, ignore_permissions=True, force=True)
	return {"deleted": True, "name": lab}


@frappe.whitelist()
def create_experiment(
	programming_lab: str,
	title: str,
	problem_statement: str,
	difficulty: str = "Beginner",
	instructions: str = "",
	sample_input: str = "",
	expected_output: str = "",
	sample_code: str = "",
	evaluation_mode: str = "Combined",
	total_marks: float = 20.0,
	automatic_marks: float = 10.0,
	manual_marks: float = 10.0,
	time_limit_seconds: float = 5.0,
	memory_limit_mb: int = 256,
	published: bool | int = 1,
	is_sql_exercise: bool | int = 0,
	sql_setup_script: str = "",
	sql_expected_query: str = "",
	allowed_languages: list[str] | str | None = None,
	test_cases: list[dict[str, Any]] | str | None = None,
	evaluation_criteria: list[dict[str, Any]] | str | None = None,
) -> dict[str, Any]:
	user = require_authenticated()
	if not can_manage_lab(programming_lab, user):
		frappe.throw(_("You do not have permission to add experiments to this lab."), frappe.PermissionError)

	doc = frappe.get_doc(
		{
			"doctype": "Lab Experiment",
			"programming_lab": programming_lab,
			"title": title,
			"problem_statement": problem_statement,
			"difficulty": difficulty,
			"instructions": instructions,
			"sample_input": sample_input,
			"expected_output": expected_output,
			"sample_code": sample_code,
			"evaluation_mode": evaluation_mode,
			"total_marks": float(total_marks or 20.0),
			"automatic_marks": float(automatic_marks or 0.0),
			"manual_marks": float(manual_marks or 0.0),
			"time_limit_seconds": float(time_limit_seconds or 5.0),
			"memory_limit_mb": int(memory_limit_mb or 256),
			"published": 1 if published else 0,
			"is_sql_exercise": 1 if is_sql_exercise else 0,
			"sql_setup_script": sql_setup_script,
			"sql_expected_query": sql_expected_query,
		}
	)
	for lang in _parse_json_arg(allowed_languages) or []:
		if is_supported_language(lang):
			doc.append("allowed_languages", {"language": lang})
	for crit in _parse_json_arg(evaluation_criteria) or []:
		if isinstance(crit, dict) and crit.get("criterion"):
			doc.append("evaluation_criteria", crit)
	doc.insert(ignore_permissions=True)

	for idx, tc in enumerate(_parse_json_arg(test_cases) or [], start=1):
		if isinstance(tc, dict) and tc.get("title"):
			tc_doc = frappe.get_doc(
				{
					"doctype": "Lab Test Case",
					"experiment": doc.name,
					"title": tc["title"],
					"is_hidden": 1 if tc.get("is_hidden") else 0,
					"input_data": tc.get("input_data", ""),
					"expected_output": tc.get("expected_output", ""),
					"marks": float(tc.get("marks") or 1.0),
					"compare_mode": tc.get("compare_mode") or "Trimmed",
					"sequence_order": idx,
				}
			)
			tc_doc.insert(ignore_permissions=True)

	return {"name": doc.name, "title": doc.title}


@frappe.whitelist()
def toggle_experiment_publish(experiment: str, published: bool | int) -> dict[str, Any]:
	user = require_authenticated()
	lab = frappe.db.get_value("Lab Experiment", experiment, "programming_lab")
	if not can_manage_lab(lab, user):
		frappe.throw(_("Not permitted."), frappe.PermissionError)
	frappe.db.set_value("Lab Experiment", experiment, "published", 1 if published else 0)
	return {"name": experiment, "published": 1 if published else 0}


@frappe.whitelist()
def create_lab_assignment(
	title: str,
	programming_lab: str,
	experiment: str,
	due_date: str | None = None,
	max_submissions: int = 0,
	instructions: str = "",
	batch: str | None = None,
) -> dict[str, Any]:
	user = require_authenticated()
	if not can_manage_lab(programming_lab, user):
		frappe.throw(_("Not permitted."), frappe.PermissionError)
	doc = frappe.get_doc(
		{
			"doctype": "Lab Assignment",
			"title": title,
			"programming_lab": programming_lab,
			"experiment": experiment,
			"batch": batch or None,
			"due_date": due_date or None,
			"max_submissions": int(max_submissions or 0),
			"instructions": instructions,
			"published": 1,
		}
	)
	doc.insert(ignore_permissions=True)
	return {"name": doc.name, "title": doc.title}


@frappe.whitelist()
def get_lab_submissions_for_review(
	lab: str | None = None,
	experiment: str | None = None,
	status: str | None = None,
) -> list[dict[str, Any]]:
	user = require_authenticated()
	managed_labs = get_managed_lab_names(user)
	if not managed_labs and not is_admin_user(user) and not is_supervisor_user(user):
		frappe.throw(_("Not permitted."), frappe.PermissionError)

	filters: dict[str, Any] = {}
	if not is_admin_user(user) and not is_supervisor_user(user):
		filters["programming_lab"] = ["in", managed_labs]
	if lab:
		filters["programming_lab"] = lab
	if experiment:
		filters["experiment"] = experiment
	if status:
		filters["evaluation_status"] = status

	rows = frappe.get_all(
		"Lab Submission",
		filters=filters,
		fields=[
			"name",
			"experiment",
			"programming_lab",
			"course",
			"student",
			"student_name",
			"language",
			"submitted_at",
			"attempt_number",
			"execution_status",
			"evaluation_status",
			"passed_test_cases",
			"total_test_cases",
			"automatic_marks",
			"manual_marks",
			"final_marks",
			"max_marks",
			"published",
		],
		order_by="submitted_at desc",
		limit=200,
	)
	for r in rows:
		r["experiment_title"] = frappe.db.get_value("Lab Experiment", r["experiment"], "title")
	return rows


@frappe.whitelist()
def evaluate_submission(
	submission: str,
	manual_marks: float,
	comments: str = "",
	status: str = "Published",
	rubric_scores: list[dict[str, Any]] | str | None = None,
	allow_override: bool | int = False,
) -> dict[str, Any]:
	user = require_authenticated()
	lab = frappe.db.get_value("Lab Submission", submission, "programming_lab")
	if not can_manage_lab(lab, user) and not is_admin_user(user):
		frappe.throw(_("You do not have permission to evaluate this submission."), frappe.PermissionError)

	return record_manual_evaluation(
		submission_name=submission,
		evaluator=user,
		manual_marks=float(manual_marks or 0),
		comments=comments,
		status=status,
		rubric_scores=_parse_json_arg(rubric_scores) or [],
		allow_override=bool(allow_override),
	)


@frappe.whitelist()
def publish_lab_results(submission: str | None = None, experiment: str | None = None) -> dict[str, Any]:
	user = require_authenticated()
	updated = 0
	if submission:
		lab = frappe.db.get_value("Lab Submission", submission, "programming_lab")
		if not can_manage_lab(lab, user) and not is_admin_user(user):
			frappe.throw(_("Not permitted."), frappe.PermissionError)
		frappe.db.set_value(
			"Lab Submission",
			submission,
			{"published": 1, "evaluation_status": "Published"},
		)
		updated = 1
	elif experiment:
		lab = frappe.db.get_value("Lab Experiment", experiment, "programming_lab")
		if not can_manage_lab(lab, user) and not is_admin_user(user):
			frappe.throw(_("Not permitted."), frappe.PermissionError)
		subs = frappe.get_all("Lab Submission", filters={"experiment": experiment, "published": 0}, pluck="name")
		for s in subs:
			frappe.db.set_value("Lab Submission", s, {"published": 1, "evaluation_status": "Published"})
			updated += 1
	return {"updated": updated}


@frappe.whitelist()
def re_evaluate_submission(submission: str) -> dict[str, Any]:
	user = require_authenticated()
	lab = frappe.db.get_value("Lab Submission", submission, "programming_lab")
	if not can_manage_lab(lab, user) and not is_admin_user(user):
		frappe.throw(_("Not permitted."), frappe.PermissionError)
	return run_auto_evaluation(submission)


@frappe.whitelist()
def get_lab_analytics(
	course: str | None = None,
	teacher: str | None = None,
	student: str | None = None,
	language: str | None = None,
	status: str | None = None,
	date_from: str | None = None,
	date_to: str | None = None,
) -> dict[str, Any]:
	user = require_authenticated()
	if not (is_admin_user(user) or is_supervisor_user(user) or is_teacher_user(user)):
		frappe.throw(_("Not permitted to view lab analytics."), frappe.PermissionError)

	sub_conditions = ["1=1"]
	params: dict[str, Any] = {}

	if not is_admin_user(user) and not is_supervisor_user(user):
		managed = get_managed_lab_names(user)
		if not managed:
			return {"summary": {}, "by_course": [], "by_language": [], "by_teacher": [], "provider_health": {}}
		sub_conditions.append("s.programming_lab IN %(managed_labs)s")
		params["managed_labs"] = tuple(managed)

	if course:
		sub_conditions.append("s.course = %(course)s")
		params["course"] = course
	if student:
		sub_conditions.append("s.student = %(student)s")
		params["student"] = student
	if language:
		sub_conditions.append("s.language = %(language)s")
		params["language"] = language
	if status:
		sub_conditions.append("s.evaluation_status = %(status)s")
		params["status"] = status
	if date_from:
		sub_conditions.append("DATE(s.submitted_at) >= %(date_from)s")
		params["date_from"] = date_from
	if date_to:
		sub_conditions.append("DATE(s.submitted_at) <= %(date_to)s")
		params["date_to"] = date_to
	if teacher:
		sub_conditions.append("l.instructor = %(teacher)s")
		params["teacher"] = teacher

	where_sql = " AND ".join(sub_conditions)

	summary_row = frappe.db.sql(
		f"""
		SELECT
			COUNT(DISTINCT s.name) AS total_submissions,
			COUNT(DISTINCT s.student) AS active_students,
			SUM(CASE WHEN s.execution_status = 'Completed' THEN 1 ELSE 0 END) AS successful_executions,
			SUM(CASE WHEN s.execution_status != 'Completed' THEN 1 ELSE 0 END) AS failed_executions,
			SUM(CASE WHEN s.evaluation_status IN ('Pending', 'Auto Evaluated', 'Under Review') THEN 1 ELSE 0 END) AS pending_evaluations,
			AVG(s.final_marks) AS avg_marks
		FROM `tabLab Submission` s
		LEFT JOIN `tabProgramming Lab` l ON l.name = s.programming_lab
		WHERE {where_sql}
		""",
		params,
		as_dict=True,
	)[0]

	by_course = frappe.db.sql(
		f"""
		SELECT
			COALESCE(s.course, 'Standalone') AS course,
			COUNT(*) AS submissions,
			AVG(s.final_marks) AS avg_marks
		FROM `tabLab Submission` s
		LEFT JOIN `tabProgramming Lab` l ON l.name = s.programming_lab
		WHERE {where_sql}
		GROUP BY COALESCE(s.course, 'Standalone')
		ORDER BY submissions DESC
		""",
		params,
		as_dict=True,
	)

	by_language = frappe.db.sql(
		f"""
		SELECT
			s.language AS language,
			COUNT(*) AS submissions,
			AVG(s.final_marks) AS avg_marks
		FROM `tabLab Submission` s
		LEFT JOIN `tabProgramming Lab` l ON l.name = s.programming_lab
		WHERE {where_sql}
		GROUP BY s.language
		ORDER BY submissions DESC
		""",
		params,
		as_dict=True,
	)

	by_teacher = frappe.db.sql(
		f"""
		SELECT
			COALESCE(l.instructor, l.owner) AS teacher,
			COUNT(DISTINCT l.name) AS labs,
			COUNT(DISTINCT s.name) AS submissions
		FROM `tabProgramming Lab` l
		LEFT JOIN `tabLab Submission` s ON s.programming_lab = l.name
		GROUP BY COALESCE(l.instructor, l.owner)
		ORDER BY submissions DESC
		""",
		as_dict=True,
	)

	return {
		"summary": {
			"total_labs": frappe.db.count("Programming Lab"),
			"total_experiments": frappe.db.count("Lab Experiment"),
			"published_experiments": frappe.db.count("Lab Experiment", {"published": 1}),
			"active_students": int(summary_row.get("active_students") or 0),
			"total_submissions": int(summary_row.get("total_submissions") or 0),
			"successful_executions": int(summary_row.get("successful_executions") or 0),
			"failed_executions": int(summary_row.get("failed_executions") or 0),
			"pending_evaluations": int(summary_row.get("pending_evaluations") or 0),
			"average_marks": round(float(summary_row.get("avg_marks") or 0), 2),
		},
		"by_course": by_course,
		"by_language": by_language,
		"by_teacher": by_teacher,
		"provider_health": execution_service.get_all_engine_health(),
	}


@frappe.whitelist()
def get_engine_health() -> dict[str, Any]:
	user = require_authenticated()
	if not (is_admin_user(user) or is_supervisor_user(user) or is_teacher_user(user)):
		frappe.throw(_("Not permitted."), frappe.PermissionError)
	return execution_service.get_all_engine_health()


@frappe.whitelist()
def compare_execution_engines() -> dict[str, Any]:
	user = require_authenticated()
	if not (is_admin_user(user) or is_supervisor_user(user)):
		frappe.throw(_("Only System Managers, Moderators, or Principals can view engine comparisons."), frappe.PermissionError)
	return execution_service.compare_execution_engines()


@frappe.whitelist()
def get_elab_settings_info() -> dict[str, Any]:
	user = require_authenticated()
	if not is_admin_user(user):
		frappe.throw(_("Only System Managers or Moderators can view e-Lab settings."), frappe.PermissionError)
	s = frappe.get_doc("e-Lab Settings")
	return {
		"default_provider": s.default_provider,
		"fallback_provider": s.fallback_provider,
		"enable_fallback": s.enable_fallback,
		"allow_fallback_on_evaluation": s.allow_fallback_on_evaluation,
		"judge0_base_url": s.judge0_base_url,
		"judge0_auth_header": s.judge0_auth_header,
		"judge0_has_key": bool(s.get_password("judge0_api_key", raise_exception=False)),
		"piston_base_url": s.piston_base_url,
		"piston_has_key": bool(s.get_password("piston_api_key", raise_exception=False)),
		"max_source_size_kb": s.max_source_size_kb,
		"max_output_size_kb": s.max_output_size_kb,
		"default_timeout_seconds": s.default_timeout_seconds,
		"default_memory_limit_mb": s.default_memory_limit_mb,
		"rate_limit_per_minute": s.rate_limit_per_minute,
		"sql_max_rows": s.sql_max_rows,
	}


@frappe.whitelist()
def save_elab_settings(data: dict[str, Any] | str) -> dict[str, Any]:
	user = require_authenticated()
	if not is_admin_user(user):
		frappe.throw(_("Only System Managers or Moderators can update e-Lab settings."), frappe.PermissionError)
	payload = _parse_json_arg(data) or {}
	s = frappe.get_doc("e-Lab Settings")
	allowed_fields = [
		"default_provider",
		"fallback_provider",
		"enable_fallback",
		"allow_fallback_on_evaluation",
		"judge0_base_url",
		"judge0_auth_header",
		"piston_base_url",
		"max_source_size_kb",
		"max_output_size_kb",
		"default_timeout_seconds",
		"default_memory_limit_mb",
		"rate_limit_per_minute",
		"sql_max_rows",
	]
	for field in allowed_fields:
		if field in payload:
			setattr(s, field, payload[field])
	if payload.get("judge0_api_key"):
		s.judge0_api_key = payload["judge0_api_key"]
	if payload.get("piston_api_key"):
		s.piston_api_key = payload["piston_api_key"]
	s.save(ignore_permissions=True)
	return {"saved": True}
