# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import io
import json

import frappe
import openpyxl
from frappe import _
from frappe.utils import cint, nowdate
from frappe.utils.pdf import get_pdf

from lms.attendance.calculator import (
	calculate_attendance_stats,
	get_attendance_settings,
	get_low_attendance_students,
	get_student_class_rows,
	get_student_daily_rows,
)
from lms.attendance.permissions import (
	get_student_batches,
	get_teacher_batches,
	get_teacher_courses,
	is_admin_user,
	is_supervisor_user,
	is_teacher_user,
	require_authenticated,
)

REPORT_TYPES = {
	"daily_attendance": "Daily Attendance Report",
	"monthly_attendance": "Monthly Attendance Report",
	"student_history": "Student Attendance History",
	"course_wise": "Course-wise Attendance Report",
	"batch_wise": "Batch-wise Attendance Report",
	"low_attendance": "Low Attendance Report",
	"teacher_attendance": "Teacher Attendance Report",
	"qr_attendance": "QR Attendance Report",
	"live_class_participation": "Live Class Participation Report",
	"correction_audit": "Attendance Correction Audit Report",
}


def _parse_filters(filters) -> dict:
	if not filters:
		return {}
	if isinstance(filters, str):
		return json.loads(filters)
	return dict(filters)


def _apply_role_scope(filters: dict, user: str) -> dict:
	"""Enforce role-based visibility on all report queries."""
	scoped = dict(filters)
	if is_admin_user(user) or is_supervisor_user(user):
		return scoped

	if is_teacher_user(user):
		t_batches = get_teacher_batches(user)
		t_courses = get_teacher_courses(user)
		if scoped.get("batch") and scoped["batch"] not in t_batches:
			frappe.throw(_("You do not have permission to view this batch's report."), frappe.PermissionError)
		if scoped.get("course") and scoped["course"] not in t_courses:
			frappe.throw(_("You do not have permission to view this course's report."), frappe.PermissionError)
		scoped["_allowed_batches"] = t_batches
		scoped["_allowed_courses"] = t_courses
		return scoped

	# Student: strictly own records only
	scoped["student"] = user
	scoped["_allowed_batches"] = get_student_batches(user)
	return scoped


def _filter_by_allowed(rows: list[dict], scoped: dict, batch_key="batch", course_key="course") -> list[dict]:
	allowed_batches = scoped.get("_allowed_batches")
	allowed_courses = scoped.get("_allowed_courses")
	if allowed_batches is None and allowed_courses is None:
		return rows
	out = []
	for r in rows:
		b_ok = allowed_batches is None or r.get(batch_key) in allowed_batches
		c_ok = allowed_courses is None or (r.get(course_key) in allowed_courses if r.get(course_key) else True)
		if b_ok and c_ok:
			out.append(r)
	return out


def _paginate(rows: list[dict], page: int, page_length: int) -> dict:
	total = len(rows)
	start = max((cint(page) - 1) * cint(page_length), 0)
	end = start + cint(page_length)
	return {
		"rows": rows[start:end],
		"total": total,
		"page": cint(page),
		"page_length": cint(page_length),
	}


@frappe.whitelist()
def get_attendance_report(
	report_type: str,
	filters: str | dict | None = None,
	page: int = 1,
	page_length: int = 50,
):
	user = require_authenticated()
	if report_type not in REPORT_TYPES:
		frappe.throw(_("Unknown report type: {0}").format(report_type))

	raw_filters = _parse_filters(filters)
	scoped = _apply_role_scope(raw_filters, user)
	settings = get_attendance_settings()

	columns: list[dict] = []
	rows: list[dict] = []

	if report_type == "daily_attendance":
		columns = [
			{"label": "Date", "fieldname": "attendance_date"},
			{"label": "Batch", "fieldname": "batch"},
			{"label": "Academic Year", "fieldname": "academic_year"},
			{"label": "Student", "fieldname": "student_name"},
			{"label": "Status", "fieldname": "status"},
			{"label": "Method", "fieldname": "attendance_method"},
		]
		rows = get_student_daily_rows(
			student=scoped.get("student"),
			batch=scoped.get("batch"),
			academic_year=scoped.get("academic_year"),
			from_date=scoped.get("from_date"),
			to_date=scoped.get("to_date"),
		)
		rows = _filter_by_allowed(rows, scoped)

	elif report_type == "monthly_attendance":
		columns = [
			{"label": "Month", "fieldname": "month"},
			{"label": "Batch", "fieldname": "batch"},
			{"label": "Total Records", "fieldname": "total_sessions"},
			{"label": "Present", "fieldname": "present"},
			{"label": "Absent", "fieldname": "absent"},
			{"label": "Late", "fieldname": "late"},
			{"label": "Excused", "fieldname": "excused"},
			{"label": "Attendance %", "fieldname": "percentage"},
		]
		daily = _filter_by_allowed(
			get_student_daily_rows(
				student=scoped.get("student"),
				batch=scoped.get("batch"),
				academic_year=scoped.get("academic_year"),
				from_date=scoped.get("from_date"),
				to_date=scoped.get("to_date"),
			),
			scoped,
		)
		grouped: dict[tuple, list] = {}
		for r in daily:
			month_key = str(r.attendance_date)[:7]
			grouped.setdefault((month_key, r.batch), []).append(r)
		for (month_key, batch_name), grp_rows in sorted(grouped.items(), reverse=True):
			stats = calculate_attendance_stats(grp_rows, settings)
			rows.append({"month": month_key, "batch": batch_name, **stats})

	elif report_type == "student_history":
		columns = [
			{"label": "Type", "fieldname": "type"},
			{"label": "Date", "fieldname": "date"},
			{"label": "Batch", "fieldname": "batch"},
			{"label": "Course", "fieldname": "course"},
			{"label": "Student", "fieldname": "student_name"},
			{"label": "Status", "fieldname": "status"},
			{"label": "Method", "fieldname": "attendance_method"},
		]
		daily = _filter_by_allowed(
			get_student_daily_rows(
				student=scoped.get("student"),
				batch=scoped.get("batch"),
				academic_year=scoped.get("academic_year"),
				from_date=scoped.get("from_date"),
				to_date=scoped.get("to_date"),
			),
			scoped,
		)
		cls_rows = _filter_by_allowed(
			get_student_class_rows(
				student=scoped.get("student"),
				batch=scoped.get("batch"),
				course=scoped.get("course"),
				from_date=scoped.get("from_date"),
				to_date=scoped.get("to_date"),
			),
			scoped,
		)
		for r in daily:
			rows.append(
				{
					"type": "Daily",
					"date": str(r.attendance_date),
					"batch": r.batch,
					"course": "-",
					"student_name": r.student_name or r.student,
					"status": r.status,
					"attendance_method": r.attendance_method,
				}
			)
		for r in cls_rows:
			rows.append(
				{
					"type": "Class",
					"date": str(r.session_date),
					"batch": r.batch,
					"course": r.course or "-",
					"student_name": r.student_name or r.student,
					"status": r.status,
					"attendance_method": r.attendance_method,
				}
			)
		rows.sort(key=lambda x: x["date"], reverse=True)

	elif report_type == "course_wise":
		columns = [
			{"label": "Course", "fieldname": "course"},
			{"label": "Eligible Sessions", "fieldname": "eligible_sessions"},
			{"label": "Present", "fieldname": "present"},
			{"label": "Absent", "fieldname": "absent"},
			{"label": "Late", "fieldname": "late"},
			{"label": "Excused", "fieldname": "excused"},
			{"label": "Attendance %", "fieldname": "percentage"},
		]
		cls_rows = _filter_by_allowed(
			get_student_class_rows(
				student=scoped.get("student"),
				batch=scoped.get("batch"),
				course=scoped.get("course"),
				from_date=scoped.get("from_date"),
				to_date=scoped.get("to_date"),
			),
			scoped,
		)
		grouped_c: dict[str, list] = {}
		for r in cls_rows:
			grouped_c.setdefault(r.course or "Unassigned", []).append(r)
		for course_name, grp in sorted(grouped_c.items()):
			stats = calculate_attendance_stats(grp, settings)
			rows.append({"course": course_name, **stats})

	elif report_type == "batch_wise":
		columns = [
			{"label": "Batch", "fieldname": "batch"},
			{"label": "Eligible Sessions", "fieldname": "eligible_sessions"},
			{"label": "Present", "fieldname": "present"},
			{"label": "Absent", "fieldname": "absent"},
			{"label": "Late", "fieldname": "late"},
			{"label": "Excused", "fieldname": "excused"},
			{"label": "Attendance %", "fieldname": "percentage"},
		]
		daily = _filter_by_allowed(
			get_student_daily_rows(
				student=scoped.get("student"),
				batch=scoped.get("batch"),
				academic_year=scoped.get("academic_year"),
				from_date=scoped.get("from_date"),
				to_date=scoped.get("to_date"),
			),
			scoped,
		)
		grouped_b: dict[str, list] = {}
		for r in daily:
			grouped_b.setdefault(r.batch, []).append(r)
		for batch_name, grp in sorted(grouped_b.items()):
			stats = calculate_attendance_stats(grp, settings)
			rows.append({"batch": batch_name, **stats})

	elif report_type == "low_attendance":
		columns = [
			{"label": "Student", "fieldname": "student_name"},
			{"label": "Email / ID", "fieldname": "student"},
			{"label": "Daily %", "fieldname": "daily_percentage"},
			{"label": "Class %", "fieldname": "class_percentage"},
			{"label": "Threshold %", "fieldname": "threshold"},
		]
		all_low = get_low_attendance_students(
			batch=scoped.get("batch"),
			course=scoped.get("course"),
			academic_year=scoped.get("academic_year"),
			from_date=scoped.get("from_date"),
			to_date=scoped.get("to_date"),
		)
		if scoped.get("student"):
			rows = [r for r in all_low if r["student"] == scoped["student"]]
		else:
			rows = all_low

	elif report_type == "teacher_attendance":
		columns = [
			{"label": "Teacher", "fieldname": "teacher"},
			{"label": "Daily Sessions Marked", "fieldname": "daily_sessions"},
			{"label": "Class Sessions Marked", "fieldname": "class_sessions"},
			{"label": "Total Sessions", "fieldname": "total_sessions"},
		]
		if not (is_admin_user(user) or is_supervisor_user(user) or is_teacher_user(user)):
			frappe.throw(_("Students cannot access Teacher Attendance Report."), frappe.PermissionError)
		daily_docs = frappe.get_all(
			"LMS Daily Attendance",
			filters={k: v for k, v in {"batch": scoped.get("batch"), "academic_year": scoped.get("academic_year")}.items() if v},
			fields=["teacher", "batch"],
		)
		class_docs = frappe.get_all(
			"LMS Class Attendance",
			filters={k: v for k, v in {"batch": scoped.get("batch"), "course": scoped.get("course")}.items() if v},
			fields=["teacher", "batch", "course"],
		)
		t_counts: dict[str, dict] = {}
		for d in _filter_by_allowed(daily_docs, scoped):
			e = t_counts.setdefault(d.teacher, {"teacher": d.teacher, "daily_sessions": 0, "class_sessions": 0})
			e["daily_sessions"] += 1
		for c in _filter_by_allowed(class_docs, scoped):
			e = t_counts.setdefault(c.teacher, {"teacher": c.teacher, "daily_sessions": 0, "class_sessions": 0})
			e["class_sessions"] += 1
		for e in t_counts.values():
			e["total_sessions"] = e["daily_sessions"] + e["class_sessions"]
			rows.append(e)

	elif report_type == "qr_attendance":
		columns = [
			{"label": "Date", "fieldname": "date"},
			{"label": "Batch", "fieldname": "batch"},
			{"label": "Student", "fieldname": "student_name"},
			{"label": "Type", "fieldname": "type"},
			{"label": "Check-in Time", "fieldname": "check_in"},
		]
		daily = _filter_by_allowed(
			get_student_daily_rows(
				student=scoped.get("student"),
				batch=scoped.get("batch"),
				from_date=scoped.get("from_date"),
				to_date=scoped.get("to_date"),
			),
			scoped,
		)
		cls_rows = _filter_by_allowed(
			get_student_class_rows(
				student=scoped.get("student"),
				batch=scoped.get("batch"),
				course=scoped.get("course"),
				from_date=scoped.get("from_date"),
				to_date=scoped.get("to_date"),
			),
			scoped,
		)
		for r in daily:
			if r.attendance_method == "QR":
				rows.append(
					{
						"date": str(r.attendance_date),
						"batch": r.batch,
						"student_name": r.student_name or r.student,
						"type": "Daily",
						"check_in": str(r.check_in_time or ""),
					}
				)
		for r in cls_rows:
			if r.attendance_method == "QR":
				rows.append(
					{
						"date": str(r.session_date),
						"batch": r.batch,
						"student_name": r.student_name or r.student,
						"type": "Class",
						"check_in": str(r.join_time or ""),
					}
				)

	elif report_type == "live_class_participation":
		columns = [
			{"label": "Session Date", "fieldname": "session_date"},
			{"label": "Batch", "fieldname": "batch"},
			{"label": "Live Class", "fieldname": "live_class_reference"},
			{"label": "Student", "fieldname": "student_name"},
			{"label": "Status", "fieldname": "status"},
			{"label": "Minutes", "fieldname": "total_attended_minutes"},
			{"label": "Percentage", "fieldname": "attendance_percentage"},
			{"label": "Sync Source", "fieldname": "sync_source"},
		]
		cls_rows = _filter_by_allowed(
			get_student_class_rows(
				student=scoped.get("student"),
				batch=scoped.get("batch"),
				course=scoped.get("course"),
				from_date=scoped.get("from_date"),
				to_date=scoped.get("to_date"),
			),
			scoped,
		)
		rows = [r for r in cls_rows if r.get("live_class_reference")]

	elif report_type == "correction_audit":
		columns = [
			{"label": "Timestamp", "fieldname": "change_timestamp"},
			{"label": "Student", "fieldname": "student"},
			{"label": "Reference", "fieldname": "attendance_reference"},
			{"label": "Previous", "fieldname": "previous_status"},
			{"label": "New", "fieldname": "new_status"},
			{"label": "Changed By", "fieldname": "changed_by"},
			{"label": "Source", "fieldname": "attendance_source"},
			{"label": "Reason", "fieldname": "reason"},
		]
		audit_filters = {}
		if scoped.get("student"):
			audit_filters["student"] = scoped["student"]
		rows = frappe.get_all(
			"LMS Attendance Audit Log",
			filters=audit_filters,
			fields=[
				"change_timestamp",
				"student",
				"attendance_reference",
				"previous_status",
				"new_status",
				"changed_by",
				"attendance_source",
				"reason",
			],
			order_by="change_timestamp desc",
			limit_page_length=500,
		)

	paginated = _paginate(rows, page, page_length)
	return {
		"report_type": report_type,
		"title": REPORT_TYPES[report_type],
		"columns": columns,
		**paginated,
	}


@frappe.whitelist()
def export_attendance_report(
	report_type: str,
	filters: str | dict | None = None,
	file_format: str = "xlsx",
):
	"""Export an attendance report as Excel (.xlsx) or PDF (.pdf) with role-based filtering."""
	result = get_attendance_report(report_type=report_type, filters=filters, page=1, page_length=2000)
	columns = result["columns"]
	rows = result["rows"]
	title = result["title"]

	if file_format == "xlsx":
		wb = openpyxl.Workbook()
		ws = wb.active
		ws.title = title[:31]
		ws.append([c["label"] for c in columns])
		for r in rows:
			ws.append([r.get(c["fieldname"], "") for c in columns])
		buf = io.BytesIO()
		wb.save(buf)
		frappe.response["filename"] = f"{report_type}_{nowdate()}.xlsx"
		frappe.response["filecontent"] = buf.getvalue()
		frappe.response["type"] = "binary"
		return

	if file_format == "pdf":
		headers_html = "".join(f"<th style='border:1px solid #cbd5e1;padding:6px;text-align:left;background:#f8fafc;'>{c['label']}</th>" for c in columns)
		body_html = ""
		for r in rows:
			cells = "".join(f"<td style='border:1px solid #e2e8f0;padding:6px;'>{frappe.utils.escape_html(str(r.get(c['fieldname'], '') or ''))}</td>" for c in columns)
			body_html += f"<tr>{cells}</tr>"
		html = f"""
		<html><body style="font-family:sans-serif;font-size:12px;">
			<h2>{frappe.utils.escape_html(title)}</h2>
			<p>Generated on {nowdate()}</p>
			<table style="border-collapse:collapse;width:100%;">
				<thead><tr>{headers_html}</tr></thead>
				<tbody>{body_html}</tbody>
			</table>
		</body></html>
		"""
		pdf_bytes = get_pdf(html)
		frappe.response["filename"] = f"{report_type}_{nowdate()}.pdf"
		frappe.response["filecontent"] = pdf_bytes
		frappe.response["type"] = "pdf"
		return

	frappe.throw(_("Unsupported export format: {0}").format(file_format))
