# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

from __future__ import annotations

import csv
import io
from typing import Any

import frappe
from frappe import _

from lms.elab.permissions import (
	get_managed_lab_names,
	is_admin_user,
	is_supervisor_user,
	is_teacher_user,
	require_authenticated,
)

REPORT_TYPES = {
	"student_practical",
	"course_lab",
	"experiment_marks",
	"teacher_evaluation",
	"pending_evaluation",
	"language_usage",
	"submission_history",
	"failed_execution",
}


def _scope_filter(user: str) -> tuple[str, dict[str, Any]]:
	if is_admin_user(user) or is_supervisor_user(user):
		return "1=1", {}
	if is_teacher_user(user):
		managed = get_managed_lab_names(user)
		if not managed:
			return "1=0", {}
		return "s.programming_lab IN %(managed_labs)s", {"managed_labs": tuple(managed)}
	return "s.student = %(student)s", {"student": user}


@frappe.whitelist()
def get_elab_report(
	report_type: str,
	course: str | None = None,
	lab: str | None = None,
	date_from: str | None = None,
	date_to: str | None = None,
) -> dict[str, Any]:
	user = require_authenticated()
	if report_type not in REPORT_TYPES:
		frappe.throw(_("Invalid report type: {0}").format(report_type))

	scope_sql, params = _scope_filter(user)
	clauses = [scope_sql]
	if course:
		clauses.append("s.course = %(course)s")
		params["course"] = course
	if lab:
		clauses.append("s.programming_lab = %(lab)s")
		params["lab"] = lab
	if date_from:
		clauses.append("DATE(s.submitted_at) >= %(date_from)s")
		params["date_from"] = date_from
	if date_to:
		clauses.append("DATE(s.submitted_at) <= %(date_to)s")
		params["date_to"] = date_to

	where_sql = " AND ".join(clauses)

	if report_type == "student_practical":
		columns = ["Student", "Student Name", "Submissions", "Avg Marks", "Published"]
		rows = frappe.db.sql(
			f"""
			SELECT s.student, MAX(s.student_name) AS student_name, COUNT(*) AS submissions,
				ROUND(AVG(s.final_marks), 2) AS avg_marks,
				SUM(CASE WHEN s.published = 1 THEN 1 ELSE 0 END) AS published_count
			FROM `tabLab Submission` s
			WHERE {where_sql}
			GROUP BY s.student
			ORDER BY avg_marks DESC
			""",
			params,
			as_dict=True,
		)
	elif report_type == "course_lab":
		columns = ["Course", "Labs", "Submissions", "Avg Marks"]
		rows = frappe.db.sql(
			f"""
			SELECT COALESCE(s.course, 'Standalone') AS course,
				COUNT(DISTINCT s.programming_lab) AS labs,
				COUNT(*) AS submissions,
				ROUND(AVG(s.final_marks), 2) AS avg_marks
			FROM `tabLab Submission` s
			WHERE {where_sql}
			GROUP BY COALESCE(s.course, 'Standalone')
			ORDER BY submissions DESC
			""",
			params,
			as_dict=True,
		)
	elif report_type == "experiment_marks":
		columns = ["Experiment", "Submissions", "Avg Auto Marks", "Avg Manual Marks", "Avg Final Marks"]
		rows = frappe.db.sql(
			f"""
			SELECT s.experiment, COUNT(*) AS submissions,
				ROUND(AVG(s.automatic_marks), 2) AS avg_auto,
				ROUND(AVG(s.manual_marks), 2) AS avg_manual,
				ROUND(AVG(s.final_marks), 2) AS avg_final
			FROM `tabLab Submission` s
			WHERE {where_sql}
			GROUP BY s.experiment
			ORDER BY submissions DESC
			""",
			params,
			as_dict=True,
		)
	elif report_type == "teacher_evaluation":
		if not (is_admin_user(user) or is_supervisor_user(user) or is_teacher_user(user)):
			frappe.throw(_("Not permitted."), frappe.PermissionError)
		columns = ["Evaluator", "Evaluations", "Avg Final Marks", "Published"]
		rows = frappe.db.sql(
			"""
			SELECT e.evaluator, COUNT(*) AS evaluations,
				ROUND(AVG(e.final_marks), 2) AS avg_final,
				SUM(CASE WHEN e.status = 'Published' THEN 1 ELSE 0 END) AS published_count
			FROM `tabLab Evaluation` e
			GROUP BY e.evaluator
			ORDER BY evaluations DESC
			""",
			as_dict=True,
		)
	elif report_type == "pending_evaluation":
		columns = ["Submission", "Student", "Experiment", "Language", "Submitted At", "Auto Marks", "Status"]
		rows = frappe.db.sql(
			f"""
			SELECT s.name, s.student_name, s.experiment, s.language, s.submitted_at,
				s.automatic_marks, s.evaluation_status
			FROM `tabLab Submission` s
			WHERE {where_sql} AND s.evaluation_status IN ('Pending', 'Auto Evaluated', 'Under Review')
			ORDER BY s.submitted_at ASC
			""",
			params,
			as_dict=True,
		)
	elif report_type == "language_usage":
		columns = ["Language", "Submissions", "Completed", "Avg Marks"]
		rows = frappe.db.sql(
			f"""
			SELECT s.language, COUNT(*) AS submissions,
				SUM(CASE WHEN s.execution_status = 'Completed' THEN 1 ELSE 0 END) AS completed,
				ROUND(AVG(s.final_marks), 2) AS avg_marks
			FROM `tabLab Submission` s
			WHERE {where_sql}
			GROUP BY s.language
			ORDER BY submissions DESC
			""",
			params,
			as_dict=True,
		)
	elif report_type == "failed_execution":
		columns = ["Submission", "Student", "Experiment", "Language", "Execution Status", "Provider", "Submitted At"]
		rows = frappe.db.sql(
			f"""
			SELECT s.name, s.student_name, s.experiment, s.language, s.execution_status,
				s.provider_used, s.submitted_at
			FROM `tabLab Submission` s
			WHERE {where_sql} AND s.execution_status != 'Completed'
			ORDER BY s.submitted_at DESC
			""",
			params,
			as_dict=True,
		)
	else:  # submission_history
		columns = ["Submission", "Student", "Experiment", "Language", "Attempt", "Exec Status", "Eval Status", "Final Marks", "Submitted At"]
		rows = frappe.db.sql(
			f"""
			SELECT s.name, s.student_name, s.experiment, s.language, s.attempt_number,
				s.execution_status, s.evaluation_status, s.final_marks, s.submitted_at
			FROM `tabLab Submission` s
			WHERE {where_sql}
			ORDER BY s.submitted_at DESC
			LIMIT 500
			""",
			params,
			as_dict=True,
		)

	return {"report_type": report_type, "columns": columns, "rows": rows}


@frappe.whitelist()
def export_elab_report_csv(
	report_type: str,
	course: str | None = None,
	lab: str | None = None,
	date_from: str | None = None,
	date_to: str | None = None,
) -> dict[str, Any]:
	data = get_elab_report(
		report_type=report_type,
		course=course,
		lab=lab,
		date_from=date_from,
		date_to=date_to,
	)
	output = io.StringIO()
	writer = csv.writer(output)
	writer.writerow(data["columns"])
	for row in data["rows"]:
		writer.writerow([row.get(k) for k in row.keys()])

	return {
		"filename": f"elab_{report_type}_report.csv",
		"csv": output.getvalue(),
	}
