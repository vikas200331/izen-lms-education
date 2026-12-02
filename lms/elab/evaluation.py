# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

from __future__ import annotations

import json
from typing import Any

import frappe
from frappe import _
from frappe.utils import now_datetime

from lms.elab.execution import execution_service, sql_execution_adapter


def compare_output(actual: str | None, expected: str | None, mode: str = "Trimmed") -> bool:
	act = actual or ""
	exp = expected or ""
	if mode == "Exact":
		return act == exp
	if mode == "Case Insensitive":
		return act.strip().lower() == exp.strip().lower()
	if mode == "JSON / Row Set":
		try:
			return json.loads(act) == json.loads(exp)
		except Exception:
			pass
	# Default: Trimmed (normalize line endings and trailing whitespace per line)
	act_norm = "\n".join(line.rstrip() for line in act.replace("\r\n", "\n").strip().splitlines())
	exp_norm = "\n".join(line.rstrip() for line in exp.replace("\r\n", "\n").strip().splitlines())
	return act_norm == exp_norm


def evaluate_submission(submission_name: str) -> dict[str, Any]:
	"""Run automatic test-case evaluation for a Lab Submission."""
	sub = frappe.get_doc("Lab Submission", submission_name)
	exp = frappe.get_doc("Lab Experiment", sub.experiment)

	test_cases = frappe.get_all(
		"Lab Test Case",
		filters={"experiment": exp.name},
		fields=["name", "title", "is_hidden", "input_data", "expected_output", "marks", "compare_mode"],
		order_by="sequence_order asc, creation asc",
	)

	additional_files = [
		{"filename": row.filename, "content": row.content}
		for row in (sub.additional_files or [])
	]

	sub.test_case_results = []
	total_tc = len(test_cases)
	passed_tc = 0
	raw_marks_earned = 0.0
	raw_marks_total = sum(float(tc.get("marks") or 0) for tc in test_cases)

	overall_exec_status = "Completed"
	provider_used = ""
	runtime_version = ""
	compilation_failed = False
	compile_err_msg = ""

	for tc in test_cases:
		if compilation_failed:
			sub.append(
				"test_case_results",
				{
					"test_case": tc["name"],
					"test_case_title": tc["title"],
					"is_hidden": tc["is_hidden"],
					"passed": 0,
					"marks_awarded": 0,
					"max_marks": tc["marks"],
					"status": "Compilation Error",
					"actual_output": "",
					"expected_output": tc["expected_output"],
					"error_output": compile_err_msg,
					"execution_time_ms": 0,
					"memory_kb": 0,
				},
			)
			continue

		if sub.language == "SQL" or exp.is_sql_exercise:
			matched, res, expected_str = sql_execution_adapter.evaluate_sql_query(
				student_sql=sub.source_code,
				setup_script=exp.sql_setup_script or "",
				expected_query=tc.get("input_data") or exp.sql_expected_query or "",
				expected_output=tc.get("expected_output") or "",
				time_limit=float(exp.time_limit_seconds or 5.0),
			)
			provider_used = res.get("provider") or "SQLite"
			runtime_version = res.get("runtime_version") or ""
		else:
			res = execution_service.execute_program(
				experiment=exp.name,
				student=sub.student,
				language=sub.language,
				source_code=sub.source_code,
				stdin=tc.get("input_data") or "",
				time_limit=float(exp.time_limit_seconds or 5.0),
				memory_limit_mb=int(exp.memory_limit_mb or 256),
				additional_files=additional_files,
				is_evaluation=True,
				submission=sub.name,
			)
			provider_used = res.get("provider") or provider_used
			runtime_version = res.get("runtime_version") or runtime_version
			expected_str = tc.get("expected_output") or ""
			if res.get("status") == "Accepted":
				matched = compare_output(
					res.get("stdout"),
					expected_str,
					tc.get("compare_mode") or "Trimmed",
				)
			else:
				matched = False

		res_status = res.get("status") or "Internal Error"
		if res_status == "Compilation Error":
			compilation_failed = True
			overall_exec_status = "Compilation Error"
			compile_err_msg = res.get("compile_output") or res.get("stderr") or "Compilation failed"
		elif res_status in ("Runtime Error", "Time Limit Exceeded", "Memory Limit Exceeded"):
			if overall_exec_status == "Completed":
				overall_exec_status = res_status
		elif res_status == "Internal Error":
			overall_exec_status = "Failed"

		tc_status = "Passed" if matched else ("Wrong Answer" if res_status == "Accepted" else res_status)
		marks_awarded = float(tc["marks"] or 0) if matched else 0.0
		if matched:
			passed_tc += 1
			raw_marks_earned += marks_awarded

		sub.append(
			"test_case_results",
			{
				"test_case": tc["name"],
				"test_case_title": tc["title"],
				"is_hidden": tc["is_hidden"],
				"passed": 1 if matched else 0,
				"marks_awarded": marks_awarded,
				"max_marks": tc["marks"],
				"status": tc_status,
				"actual_output": (res.get("stdout") or "")[:2000],
				"expected_output": (expected_str or "")[:2000],
				"error_output": (res.get("compile_output") or res.get("stderr") or "")[:2000],
				"execution_time_ms": float(res.get("execution_time_ms") or 0),
				"memory_kb": float(res.get("memory_kb") or 0),
			},
		)

	# Calculate automatic marks scaled to experiment's automatic_marks budget
	exp_auto_max = float(exp.automatic_marks or 0)
	if exp.evaluation_mode == "Manual":
		auto_marks = 0.0
	elif total_tc > 0 and raw_marks_total > 0:
		auto_marks = round((raw_marks_earned / raw_marks_total) * exp_auto_max, 2)
	else:
		auto_marks = 0.0

	sub.total_test_cases = total_tc
	sub.passed_test_cases = passed_tc
	sub.automatic_marks = auto_marks
	sub.max_marks = float(exp.total_marks or 0)
	sub.final_marks = round(auto_marks + float(sub.manual_marks or 0), 2)
	sub.provider_used = provider_used
	sub.runtime_version = runtime_version
	sub.execution_status = overall_exec_status

	if exp.evaluation_mode == "Automatic":
		sub.evaluation_status = "Published"
		sub.published = 1
		sub.evaluated_at = now_datetime()
	elif exp.evaluation_mode == "Manual":
		sub.evaluation_status = "Under Review"
	else:
		sub.evaluation_status = "Auto Evaluated"

	sub.save(ignore_permissions=True)
	frappe.db.commit()
	return {"submission": sub.name, "automatic_marks": auto_marks, "passed": passed_tc, "total": total_tc}


def sanitize_test_results_for_student(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
	"""Strip hidden test case inputs, expected outputs, and actual outputs for student view."""
	sanitized = []
	for row in rows:
		item = dict(row)
		if item.get("is_hidden"):
			item["expected_output"] = "[Hidden]"
			item["actual_output"] = "[Hidden]"
			item["error_output"] = "Hidden test case" if item.get("error_output") else ""
		sanitized.append(item)
	return sanitized


def record_manual_evaluation(
	submission_name: str,
	evaluator: str,
	manual_marks: float,
	comments: str = "",
	status: str = "Published",
	rubric_scores: list[dict[str, Any]] | None = None,
	allow_override: bool = False,
) -> dict[str, Any]:
	sub = frappe.get_doc("Lab Submission", submission_name)
	exp = frappe.get_doc("Lab Experiment", sub.experiment)

	manual_marks = float(manual_marks or 0)
	if manual_marks < 0:
		frappe.throw(_("Manual marks cannot be negative."))

	max_manual = float(exp.total_marks or 0) if allow_override else float(exp.manual_marks or 0)
	if exp.evaluation_mode == "Automatic" and not allow_override:
		frappe.throw(_("This experiment is configured for Automatic evaluation only. Enable override to award manual marks."))
	if manual_marks > max_manual + 0.01:
		frappe.throw(
			_("Manual marks ({0}) cannot exceed allowed limit ({1}).").format(manual_marks, max_manual)
		)

	prev_final = float(sub.final_marks or 0)
	new_final = round(float(sub.automatic_marks or 0) + manual_marks, 2)
	if float(exp.total_marks or 0) > 0 and new_final > float(exp.total_marks) + 0.01 and not allow_override:
		frappe.throw(
			_("Final marks ({0}) cannot exceed experiment total marks ({1}).").format(new_final, exp.total_marks)
		)

	eval_doc = frappe.get_doc(
		{
			"doctype": "Lab Evaluation",
			"submission": sub.name,
			"evaluator": evaluator,
			"evaluated_at": now_datetime(),
			"automatic_marks": float(sub.automatic_marks or 0),
			"manual_marks": manual_marks,
			"final_marks": new_final,
			"previous_final_marks": prev_final,
			"status": status,
			"comments": comments,
		}
	)
	for r in rubric_scores or []:
		eval_doc.append(
			"rubric_scores",
			{
				"criterion": r.get("criterion"),
				"max_marks": float(r.get("max_marks") or 0),
				"awarded_marks": float(r.get("awarded_marks") or 0),
				"remarks": r.get("remarks") or "",
			},
		)
	eval_doc.insert(ignore_permissions=True)

	sub.manual_marks = manual_marks
	sub.final_marks = new_final
	sub.teacher_comments = comments
	sub.evaluated_by = evaluator
	sub.evaluated_at = now_datetime()
	if status == "Published":
		sub.evaluation_status = "Published"
		sub.published = 1
	elif status == "Resubmission Requested":
		sub.evaluation_status = "Resubmission Requested"
		sub.published = 0
	else:
		sub.evaluation_status = "Evaluated"

	sub.save(ignore_permissions=True)
	return {
		"evaluation": eval_doc.name,
		"submission": sub.name,
		"automatic_marks": sub.automatic_marks,
		"manual_marks": sub.manual_marks,
		"final_marks": sub.final_marks,
		"evaluation_status": sub.evaluation_status,
		"published": sub.published,
	}
