# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import cint, flt


def get_attendance_settings() -> frappe._dict:
	"""Return LMS Attendance Settings as a dict with safe defaults."""
	if frappe.db.exists("DocType", "LMS Attendance Settings"):
		doc = frappe.get_cached_doc("LMS Attendance Settings")
		return frappe._dict(
			{
				"enable_daily_attendance": cint(doc.enable_daily_attendance if doc.enable_daily_attendance is not None else 1),
				"enable_course_attendance": cint(doc.enable_course_attendance if doc.enable_course_attendance is not None else 1),
				"enable_qr_attendance": cint(doc.enable_qr_attendance if doc.enable_qr_attendance is not None else 1),
				"enable_live_class_attendance": cint(doc.enable_live_class_attendance if doc.enable_live_class_attendance is not None else 1),
				"minimum_attendance_percentage": flt(doc.minimum_attendance_percentage if doc.minimum_attendance_percentage is not None else 75.0),
				"minimum_live_class_attendance_percentage": flt(
					doc.minimum_live_class_attendance_percentage
					if doc.minimum_live_class_attendance_percentage is not None
					else 60.0
				),
				"qr_token_validity": cint(doc.qr_token_validity or 120),
				"qr_attendance_window": cint(doc.qr_attendance_window if doc.qr_attendance_window is not None else 15),
				"allow_teacher_corrections": cint(doc.allow_teacher_corrections if doc.allow_teacher_corrections is not None else 1),
				"require_supervisor_approval": cint(doc.require_supervisor_approval if doc.require_supervisor_approval is not None else 1),
				"allow_student_correction_requests": cint(doc.allow_student_correction_requests if doc.allow_student_correction_requests is not None else 1),
				"count_late_as_present": cint(doc.count_late_as_present if doc.count_late_as_present is not None else 1),
				"late_weight_percentage": flt(doc.late_weight_percentage if doc.late_weight_percentage is not None else 100.0),
				"count_excused_as_present": cint(doc.count_excused_as_present if doc.count_excused_as_present is not None else 1),
				"count_partial_as_present": cint(doc.count_partial_as_present or 0),
				"exclude_cancelled_classes": cint(doc.exclude_cancelled_classes if doc.exclude_cancelled_classes is not None else 1),
				"time_zone": doc.time_zone or "Asia/Kolkata",
				"send_email_notifications": cint(doc.send_email_notifications if doc.send_email_notifications is not None else 1),
				"send_in_app_notifications": cint(doc.send_in_app_notifications if doc.send_in_app_notifications is not None else 1),
				"notify_on_attendance_marked": cint(doc.notify_on_attendance_marked if doc.notify_on_attendance_marked is not None else 1),
				"notify_on_absent": cint(doc.notify_on_absent if doc.notify_on_absent is not None else 1),
				"notify_on_low_attendance": cint(doc.notify_on_low_attendance if doc.notify_on_low_attendance is not None else 1),
				"notify_on_correction_request": cint(doc.notify_on_correction_request if doc.notify_on_correction_request is not None else 1),
				"notify_on_correction_decision": cint(doc.notify_on_correction_decision if doc.notify_on_correction_decision is not None else 1),
				"notify_on_unmarked_session": cint(doc.notify_on_unmarked_session if doc.notify_on_unmarked_session is not None else 1),
			}
		)

	return frappe._dict(
		{
			"enable_daily_attendance": 1,
			"enable_course_attendance": 1,
			"enable_qr_attendance": 1,
			"enable_live_class_attendance": 1,
			"minimum_attendance_percentage": 75.0,
			"minimum_live_class_attendance_percentage": 60.0,
			"qr_token_validity": 120,
			"qr_attendance_window": 15,
			"allow_teacher_corrections": 1,
			"require_supervisor_approval": 1,
			"allow_student_correction_requests": 1,
			"count_late_as_present": 1,
			"late_weight_percentage": 100.0,
			"count_excused_as_present": 1,
			"count_partial_as_present": 0,
			"exclude_cancelled_classes": 1,
			"time_zone": "Asia/Kolkata",
			"send_email_notifications": 1,
			"send_in_app_notifications": 1,
			"notify_on_attendance_marked": 1,
			"notify_on_absent": 1,
			"notify_on_low_attendance": 1,
			"notify_on_correction_request": 1,
			"notify_on_correction_decision": 1,
			"notify_on_unmarked_session": 1,
		}
	)


def calculate_attendance_stats(
	rows: list[dict],
	settings: frappe._dict | None = None,
	status_key: str = "status",
	session_status_key: str = "session_status",
) -> dict:
	"""Compute consistent attendance metrics from a list of attendance rows.

	Cancelled sessions are excluded from eligible sessions and never counted as absences.
	Excused records remain separately identifiable in `excused`.
	"""
	settings = settings or get_attendance_settings()
	exclude_cancelled = bool(settings.exclude_cancelled_classes)

	total = len(rows)
	present = 0
	absent = 0
	late = 0
	excused = 0
	partial = 0
	cancelled = 0

	for row in rows:
		sess_status = row.get(session_status_key)
		if exclude_cancelled and sess_status == "Cancelled":
			cancelled += 1
			continue

		st = row.get(status_key)
		if st == "Present":
			present += 1
		elif st == "Absent":
			absent += 1
		elif st == "Late":
			late += 1
		elif st == "Excused":
			excused += 1
		elif st == "Partial":
			partial += 1

	eligible = present + absent + late + excused + partial
	attended_points = float(present)
	if settings.count_late_as_present:
		attended_points += late * (flt(settings.late_weight_percentage) / 100.0)
	if settings.count_excused_as_present:
		attended_points += float(excused)
	if settings.count_partial_as_present:
		attended_points += float(partial)

	percentage = round((attended_points / eligible) * 100.0, 2) if eligible > 0 else 0.0

	return {
		"total_sessions": total,
		"eligible_sessions": eligible,
		"present": present,
		"absent": absent,
		"late": late,
		"excused": excused,
		"partial": partial,
		"cancelled": cancelled,
		"attended_points": round(attended_points, 2),
		"percentage": percentage,
	}


def get_student_daily_rows(
	student: str | None = None,
	batch: str | None = None,
	academic_year: str | None = None,
	from_date: str | None = None,
	to_date: str | None = None,
) -> list[dict]:
	"""Fetch daily attendance rows with a single SQL join (no N+1 queries)."""
	conditions = ["1=1"]
	values = {}

	if student:
		conditions.append("r.student = %(student)s")
		values["student"] = student
	if batch:
		conditions.append("p.batch = %(batch)s")
		values["batch"] = batch
	if academic_year:
		conditions.append("p.academic_year = %(academic_year)s")
		values["academic_year"] = academic_year
	if from_date:
		conditions.append("p.attendance_date >= %(from_date)s")
		values["from_date"] = from_date
	if to_date:
		conditions.append("p.attendance_date <= %(to_date)s")
		values["to_date"] = to_date

	where_sql = " AND ".join(conditions)
	return frappe.db.sql(
		f"""
		SELECT
			p.name AS attendance_name,
			p.attendance_id,
			p.academic_year,
			p.batch,
			p.attendance_date,
			p.teacher,
			p.status AS session_status,
			r.student,
			r.student_name,
			r.status,
			r.check_in_time,
			r.check_out_time,
			r.attendance_method,
			r.remarks
		FROM `tabLMS Daily Attendance Record` r
		INNER JOIN `tabLMS Daily Attendance` p ON p.name = r.parent
		WHERE {where_sql}
		ORDER BY p.attendance_date DESC, r.student ASC
		""",
		values,
		as_dict=True,
	)


def get_student_class_rows(
	student: str | None = None,
	batch: str | None = None,
	course: str | None = None,
	from_date: str | None = None,
	to_date: str | None = None,
) -> list[dict]:
	"""Fetch class attendance rows with a single SQL join (no N+1 queries)."""
	conditions = ["1=1"]
	values = {}

	if student:
		conditions.append("r.student = %(student)s")
		values["student"] = student
	if batch:
		conditions.append("p.batch = %(batch)s")
		values["batch"] = batch
	if course:
		conditions.append("p.course = %(course)s")
		values["course"] = course
	if from_date:
		conditions.append("p.session_date >= %(from_date)s")
		values["from_date"] = from_date
	if to_date:
		conditions.append("p.session_date <= %(to_date)s")
		values["to_date"] = to_date

	where_sql = " AND ".join(conditions)
	return frappe.db.sql(
		f"""
		SELECT
			p.name AS attendance_name,
			p.course,
			p.batch,
			p.live_class_reference,
			p.class_session_id,
			p.session_date,
			p.start_time,
			p.end_time,
			p.teacher,
			p.attendance_method AS session_method,
			p.status AS session_status,
			p.sync_source,
			r.student,
			r.student_name,
			r.attendance_status AS status,
			r.join_time,
			r.leave_time,
			r.total_attended_minutes,
			r.attendance_percentage,
			r.attendance_method,
			r.remarks,
			r.verified_by
		FROM `tabLMS Class Attendance Record` r
		INNER JOIN `tabLMS Class Attendance` p ON p.name = r.parent
		WHERE {where_sql}
		ORDER BY p.session_date DESC, p.start_time DESC, r.student ASC
		""",
		values,
		as_dict=True,
	)


def get_low_attendance_students(
	batch: str | None = None,
	course: str | None = None,
	academic_year: str | None = None,
	from_date: str | None = None,
	to_date: str | None = None,
	threshold: float | None = None,
) -> list[dict]:
	"""Identify students below the configured minimum attendance percentage."""
	settings = get_attendance_settings()
	min_pct = flt(threshold if threshold is not None else settings.minimum_attendance_percentage)

	daily_rows = get_student_daily_rows(
		batch=batch, academic_year=academic_year, from_date=from_date, to_date=to_date
	)
	class_rows = get_student_class_rows(
		batch=batch, course=course, from_date=from_date, to_date=to_date
	)

	by_student: dict[str, dict] = {}
	for r in daily_rows:
		entry = by_student.setdefault(
			r.student,
			{"student": r.student, "student_name": r.student_name, "daily": [], "class": []},
		)
		entry["daily"].append(r)
	for r in class_rows:
		entry = by_student.setdefault(
			r.student,
			{"student": r.student, "student_name": r.student_name, "daily": [], "class": []},
		)
		entry["class"].append(r)

	results = []
	for student_id, data in by_student.items():
		daily_stats = calculate_attendance_stats(data["daily"], settings)
		class_stats = calculate_attendance_stats(data["class"], settings)

		daily_pct = daily_stats["percentage"] if daily_stats["eligible_sessions"] > 0 else None
		class_pct = class_stats["percentage"] if class_stats["eligible_sessions"] > 0 else None

		is_low = (daily_pct is not None and daily_pct < min_pct) or (
			class_pct is not None and class_pct < min_pct
		)
		if is_low:
			results.append(
				{
					"student": student_id,
					"student_name": data["student_name"] or student_id,
					"daily_percentage": daily_pct,
					"class_percentage": class_pct,
					"daily_eligible": daily_stats["eligible_sessions"],
					"class_eligible": class_stats["eligible_sessions"],
					"threshold": min_pct,
				}
			)

	results.sort(
		key=lambda x: min(
			x["daily_percentage"] if x["daily_percentage"] is not None else 100.0,
			x["class_percentage"] if x["class_percentage"] is not None else 100.0,
		)
	)
	return results
