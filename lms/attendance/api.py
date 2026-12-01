# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import json

import frappe
from frappe import _
from frappe.utils import cint, flt, now_datetime, nowdate

from lms.attendance.calculator import (
	calculate_attendance_stats,
	get_attendance_settings as _get_settings_dict,
	get_low_attendance_students,
	get_student_class_rows,
	get_student_daily_rows,
)
from lms.attendance.notifications import (
	notify_absent_students,
	notify_attendance_marked,
	notify_correction_decision,
	notify_correction_submitted,
	notify_low_attendance,
)
from lms.attendance.permissions import (
	can_manage_batch,
	get_student_batches,
	get_teacher_batches,
	get_teacher_courses,
	is_admin_user,
	is_supervisor_user,
	is_teacher_user,
	require_admin,
	require_authenticated,
	require_supervisor_or_admin,
	require_teacher_or_admin,
)


def _parse_json(val):
	if isinstance(val, str):
		return json.loads(val)
	return val


@frappe.whitelist()
def get_attendance_context():
	"""Return current user's attendance role capabilities and settings."""
	user = require_authenticated()
	return {
		"user": user,
		"is_admin": is_admin_user(user),
		"is_supervisor": is_supervisor_user(user),
		"is_teacher": is_teacher_user(user),
		"settings": _get_settings_dict(),
	}


@frappe.whitelist()
def get_attendance_settings():
	require_authenticated()
	return _get_settings_dict()


@frappe.whitelist()
def save_attendance_settings(settings: str | dict):
	require_admin()
	data = _parse_json(settings)
	doc = frappe.get_doc("LMS Attendance Settings")
	for key, val in data.items():
		if hasattr(doc, key):
			setattr(doc, key, val)
	doc.save(ignore_permissions=True)
	frappe.clear_document_cache("LMS Attendance Settings", "LMS Attendance Settings")
	return _get_settings_dict()


@frappe.whitelist()
def get_attendance_filter_options():
	"""Return batches, courses, and teachers visible to the current user."""
	user = require_authenticated()
	if is_admin_user(user) or is_supervisor_user(user):
		batches = frappe.get_all("LMS Batch", fields=["name", "title", "start_date", "end_date"], order_by="modified desc", limit=200)
		courses = frappe.get_all("LMS Course", fields=["name", "title"], order_by="modified desc", limit=200)
		teachers = frappe.get_all(
			"Has Role",
			filters={"role": ["in", ["Instructor", "Batch Evaluator", "Moderator"]], "parenttype": "User"},
			pluck="parent",
		)
		return {"batches": batches, "courses": courses, "teachers": sorted(set(teachers))}

	if is_teacher_user(user):
		t_batches = get_teacher_batches(user)
		t_courses = get_teacher_courses(user)
		batches = frappe.get_all("LMS Batch", filters={"name": ["in", t_batches]}, fields=["name", "title", "start_date", "end_date"]) if t_batches else []
		courses = frappe.get_all("LMS Course", filters={"name": ["in", t_courses]}, fields=["name", "title"]) if t_courses else []
		return {"batches": batches, "courses": courses, "teachers": [user]}

	s_batches = get_student_batches(user)
	batches = frappe.get_all("LMS Batch", filters={"name": ["in", s_batches]}, fields=["name", "title"]) if s_batches else []
	return {"batches": batches, "courses": [], "teachers": []}


# --- Daily Attendance ---

@frappe.whitelist()
def get_daily_attendance_sheet(batch: str, attendance_date: str, academic_year: str | None = None):
	require_teacher_or_admin(batch=batch)
	settings = _get_settings_dict()
	if not settings.enable_daily_attendance:
		frappe.throw(_("Daily Attendance is disabled in Attendance Settings."))

	enrolled = frappe.get_all(
		"LMS Batch Enrollment",
		filters={"batch": batch},
		fields=["member", "member_name"],
		order_by="member_name asc",
	)
	existing_name = frappe.db.get_value(
		"LMS Daily Attendance", {"batch": batch, "attendance_date": attendance_date}, "name"
	)
	existing_doc = frappe.get_doc("LMS Daily Attendance", existing_name) if existing_name else None
	existing_map = {r.student: r for r in (existing_doc.records or [])} if existing_doc else {}

	rows = []
	for stu in enrolled:
		rec = existing_map.get(stu.member)
		rows.append(
			{
				"student": stu.member,
				"student_name": stu.member_name or stu.member,
				"status": rec.status if rec else "Present",
				"attendance_method": rec.attendance_method if rec else "Manual",
				"check_in_time": str(rec.check_in_time) if rec and rec.check_in_time else "",
				"check_out_time": str(rec.check_out_time) if rec and rec.check_out_time else "",
				"remarks": rec.remarks if rec else "",
			}
		)

	return {
		"existing_name": existing_name,
		"status": existing_doc.status if existing_doc else "New",
		"academic_year": existing_doc.academic_year if existing_doc else (academic_year or ""),
		"remarks": existing_doc.remarks if existing_doc else "",
		"batch": batch,
		"attendance_date": attendance_date,
		"students": rows,
	}


@frappe.whitelist()
def save_daily_attendance(
	batch: str,
	attendance_date: str,
	records: str | list,
	academic_year: str | None = None,
	status: str = "Submitted",
	remarks: str | None = None,
):
	user = require_authenticated()
	require_teacher_or_admin(batch=batch, user=user)
	settings = _get_settings_dict()
	if not settings.enable_daily_attendance:
		frappe.throw(_("Daily Attendance is disabled in Attendance Settings."))

	parsed_records = _parse_json(records) or []
	enrolled_set = set(
		frappe.get_all("LMS Batch Enrollment", filters={"batch": batch}, pluck="member")
	)

	existing_name = frappe.db.get_value(
		"LMS Daily Attendance", {"batch": batch, "attendance_date": attendance_date}, "name"
	)
	if existing_name:
		if not settings.allow_teacher_corrections and not is_admin_user(user):
			frappe.throw(_("Editing submitted daily attendance is disabled in Attendance Settings."), frappe.PermissionError)
		doc = frappe.get_doc("LMS Daily Attendance", existing_name)
		prev_map = {r.student: r.status for r in doc.records}
		doc.set("records", [])
	else:
		doc = frappe.new_doc("LMS Daily Attendance")
		doc.batch = batch
		doc.attendance_date = attendance_date
		doc.teacher = user
		prev_map = {}

	doc.academic_year = academic_year or doc.academic_year
	doc.status = status or "Submitted"
	doc.remarks = remarks

	absent_students = []
	now = now_datetime()
	audit_entries = []

	for row in parsed_records:
		student = row.get("student")
		if student not in enrolled_set:
			frappe.throw(_("Student {0} is not enrolled in batch {1}.").format(student, batch))
		new_status = row.get("status") or "Present"
		doc.append(
			"records",
			{
				"student": student,
				"user": student,
				"status": new_status,
				"attendance_method": row.get("attendance_method") or "Manual",
				"check_in_time": row.get("check_in_time") or None,
				"check_out_time": row.get("check_out_time") or None,
				"remarks": row.get("remarks") or "",
				"marked_by": user,
			},
		)
		if new_status == "Absent":
			absent_students.append(student)
		if student in prev_map and prev_map[student] != new_status:
			audit_entries.append((student, prev_map[student], new_status))

	doc.save(ignore_permissions=True)

	for student, prev_st, new_st in audit_entries:
		frappe.get_doc(
			{
				"doctype": "LMS Attendance Audit Log",
				"attendance_doctype": "LMS Daily Attendance",
				"attendance_reference": doc.name,
				"student": student,
				"previous_status": prev_st,
				"new_status": new_st,
				"changed_by": user,
				"change_timestamp": now,
				"reason": "Daily Attendance Update",
				"attendance_source": "Manual",
			}
		).insert(ignore_permissions=True)

	notify_attendance_marked(doc, "Daily Attendance")
	notify_absent_students(doc, absent_students, str(attendance_date))

	return doc.as_dict()


# --- Course / Class Attendance ---

@frappe.whitelist()
def get_class_attendance_sessions(
	batch: str | None = None,
	course: str | None = None,
	from_date: str | None = None,
	to_date: str | None = None,
):
	user = require_authenticated()
	if batch:
		require_teacher_or_admin(batch=batch, user=user)
	elif not (is_admin_user(user) or is_supervisor_user(user) or is_teacher_user(user)):
		frappe.throw(_("Permission denied."), frappe.PermissionError)

	lc_filters = {"status": ["!=", "Cancelled"]}
	if batch:
		lc_filters["batch_name"] = batch
	elif is_teacher_user(user) and not (is_admin_user(user) or is_supervisor_user(user)):
		t_batches = get_teacher_batches(user)
		if not t_batches:
			return {"live_classes": [], "class_attendances": []}
		lc_filters["batch_name"] = ["in", t_batches]

	if from_date and to_date:
		lc_filters["date"] = ["between", [from_date, to_date]]

	live_classes = frappe.get_all(
		"LMS Live Class",
		filters=lc_filters,
		fields=["name", "title", "batch_name", "date", "time", "duration", "conferencing_provider", "recurrence_group", "occurrence_index", "status"],
		order_by="date desc, time desc",
		limit=100,
	)

	ca_filters = {}
	if batch:
		ca_filters["batch"] = batch
	if course:
		ca_filters["course"] = course
	class_attendances = frappe.get_all(
		"LMS Class Attendance",
		filters=ca_filters,
		fields=["name", "course", "batch", "live_class_reference", "session_date", "start_time", "status", "attendance_method", "sync_source", "present_count", "absent_count", "total_enrolled_students"],
		order_by="session_date desc",
		limit=100,
	)

	return {"live_classes": live_classes, "class_attendances": class_attendances}


@frappe.whitelist()
def get_class_attendance_sheet(
	class_attendance: str | None = None,
	live_class: str | None = None,
	batch: str | None = None,
	course: str | None = None,
	session_date: str | None = None,
):
	existing_doc = None
	if class_attendance:
		existing_doc = frappe.get_doc("LMS Class Attendance", class_attendance)
		batch = existing_doc.batch
		course = existing_doc.course
		live_class = existing_doc.live_class_reference
		session_date = str(existing_doc.session_date)
	elif live_class:
		lc = frappe.get_doc("LMS Live Class", live_class)
		batch = lc.batch_name
		session_date = str(lc.date)
		existing_name = frappe.db.get_value(
			"LMS Class Attendance", {"live_class_reference": live_class}, "name"
		)
		if existing_name:
			existing_doc = frappe.get_doc("LMS Class Attendance", existing_name)

	if not batch and not course:
		frappe.throw(_("Either Batch or Course is required."))
	require_teacher_or_admin(batch=batch, course=course)

	if batch:
		enrolled = frappe.get_all(
			"LMS Batch Enrollment",
			filters={"batch": batch},
			fields=["member", "member_name"],
			order_by="member_name asc",
		)
	else:
		enrolled = frappe.get_all(
			"LMS Enrollment",
			filters={"course": course},
			fields=["member", "member_name"],
			order_by="member_name asc",
		)
	existing_map = {r.student: r for r in (existing_doc.records or [])} if existing_doc else {}

	rows = []
	for stu in enrolled:
		rec = existing_map.get(stu.member)
		rows.append(
			{
				"student": stu.member,
				"student_name": stu.member_name or stu.member,
				"attendance_status": rec.attendance_status if rec else "Present",
				"attendance_method": rec.attendance_method if rec else "Manual",
				"total_attended_minutes": rec.total_attended_minutes if rec else 0,
				"attendance_percentage": rec.attendance_percentage if rec else 0,
				"remarks": rec.remarks if rec else "",
			}
		)

	return {
		"existing_name": existing_doc.name if existing_doc else None,
		"status": existing_doc.status if existing_doc else "New",
		"batch": batch,
		"course": course or (existing_doc.course if existing_doc else None),
		"live_class_reference": live_class,
		"session_date": session_date or nowdate(),
		"students": rows,
	}


@frappe.whitelist()
def save_class_attendance(
	records: str | list,
	session_date: str,
	batch: str | None = None,
	class_attendance: str | None = None,
	live_class_reference: str | None = None,
	course: str | None = None,
	start_time: str | None = None,
	end_time: str | None = None,
	status: str = "Submitted",
):
	user = require_authenticated()
	if not batch and not course:
		frappe.throw(_("Either Batch or Course is required."))
	require_teacher_or_admin(batch=batch, course=course, user=user)
	settings = _get_settings_dict()
	if not settings.enable_course_attendance:
		frappe.throw(_("Course Attendance is disabled in Attendance Settings."))

	parsed_records = _parse_json(records) or []
	if batch:
		enrolled_set = set(
			frappe.get_all("LMS Batch Enrollment", filters={"batch": batch}, pluck="member")
		)
	else:
		enrolled_set = set(
			frappe.get_all("LMS Enrollment", filters={"course": course}, pluck="member")
		)

	existing_name = class_attendance or (
		frappe.db.get_value("LMS Class Attendance", {"live_class_reference": live_class_reference}, "name")
		if live_class_reference
		else None
	)

	if existing_name:
		doc = frappe.get_doc("LMS Class Attendance", existing_name)
		prev_map = {r.student: r.attendance_status for r in doc.records}
		doc.set("records", [])
	else:
		doc = frappe.new_doc("LMS Class Attendance")
		doc.batch = batch
		doc.course = course
		doc.live_class_reference = live_class_reference
		doc.class_session_id = live_class_reference or f"{batch or course}-{session_date}"
		doc.session_date = session_date
		doc.start_time = start_time
		doc.end_time = end_time
		doc.teacher = user
		doc.attendance_method = "Manual"
		prev_map = {}

	doc.status = status or "Submitted"
	now = now_datetime()
	absent_students = []
	audit_entries = []

	for row in parsed_records:
		student = row.get("student")
		if student not in enrolled_set:
			target_label = f"batch {batch}" if batch else f"course {course}"
			frappe.throw(_("Student {0} is not enrolled in {1}.").format(student, target_label))
		new_status = row.get("attendance_status") or "Present"
		doc.append(
			"records",
			{
				"student": student,
				"user": student,
				"attendance_status": new_status,
				"attendance_method": row.get("attendance_method") or "Manual",
				"total_attended_minutes": cint(row.get("total_attended_minutes") or 0),
				"attendance_percentage": flt(row.get("attendance_percentage") or 0),
				"remarks": row.get("remarks") or "",
			},
		)
		if new_status == "Absent":
			absent_students.append(student)
		if student in prev_map and prev_map[student] != new_status:
			audit_entries.append((student, prev_map[student], new_status))

	doc.save(ignore_permissions=True)

	for student, prev_st, new_st in audit_entries:
		frappe.get_doc(
			{
				"doctype": "LMS Attendance Audit Log",
				"attendance_doctype": "LMS Class Attendance",
				"attendance_reference": doc.name,
				"student": student,
				"previous_status": prev_st,
				"new_status": new_st,
				"changed_by": user,
				"change_timestamp": now,
				"reason": "Class Attendance Update",
				"attendance_source": "Manual",
			}
		).insert(ignore_permissions=True)

	notify_attendance_marked(doc, "Class Attendance")
	notify_absent_students(doc, absent_students, str(session_date))

	return doc.as_dict()


# --- Correction Requests ---

@frappe.whitelist()
def submit_correction_request(
	attendance_type: str,
	attendance_reference: str,
	requested_status: str,
	correction_reason: str,
	supporting_attachment: str | None = None,
	student: str | None = None,
):
	user = require_authenticated()
	settings = _get_settings_dict()

	if is_admin_user(user) or is_teacher_user(user):
		target_student = student or user
	else:
		if not settings.allow_student_correction_requests:
			frappe.throw(_("Student correction requests are disabled in Attendance Settings."), frappe.PermissionError)
		target_student = user  # Never trust client-submitted student ID from students

	att_doctype = "LMS Daily Attendance" if attendance_type == "Daily Attendance" else "LMS Class Attendance"
	att_doc = frappe.get_doc(att_doctype, attendance_reference)

	if attendance_type == "Daily Attendance":
		rec = next((r for r in att_doc.records if r.student == target_student), None)
		orig_status = rec.status if rec else "Unmarked"
	else:
		rec = next((r for r in att_doc.records if r.student == target_student), None)
		orig_status = rec.attendance_status if rec else "Unmarked"

	req = frappe.get_doc(
		{
			"doctype": "LMS Attendance Correction Request",
			"student": target_student,
			"attendance_type": attendance_type,
			"attendance_doctype": att_doctype,
			"attendance_reference": attendance_reference,
			"original_status": orig_status,
			"requested_status": requested_status,
			"correction_reason": correction_reason,
			"supporting_attachment": supporting_attachment,
			"requested_by": user,
			"approval_status": "Pending",
		}
	)
	req.insert(ignore_permissions=True)
	notify_correction_submitted(req)
	return req.as_dict()


@frappe.whitelist()
def review_correction_request(request_name: str, decision: str, approval_remarks: str | None = None):
	user = require_authenticated()
	require_supervisor_or_admin(user)

	if decision not in ("Approved", "Rejected"):
		frappe.throw(_("Decision must be Approved or Rejected."))

	req = frappe.get_doc("LMS Attendance Correction Request", request_name)
	if req.approval_status != "Pending":
		frappe.throw(_("This correction request has already been {0}.").format(req.approval_status))

	req.approval_status = decision
	req.approved_by = user
	req.approval_remarks = approval_remarks
	req.save(ignore_permissions=True)

	if decision == "Approved":
		att_doc = frappe.get_doc(req.attendance_doctype, req.attendance_reference)
		if req.attendance_type == "Daily Attendance":
			rec = next((r for r in att_doc.records if r.student == req.student), None)
			if rec:
				rec.status = req.requested_status
				rec.verified_by = user
			else:
				att_doc.append(
					"records",
					{"student": req.student, "user": req.student, "status": req.requested_status, "verified_by": user},
				)
		else:
			rec = next((r for r in att_doc.records if r.student == req.student), None)
			if rec:
				rec.attendance_status = req.requested_status
				rec.verified_by = user
			else:
				att_doc.append(
					"records",
					{"student": req.student, "user": req.student, "attendance_status": req.requested_status, "verified_by": user},
				)
		att_doc.save(ignore_permissions=True)

		frappe.get_doc(
			{
				"doctype": "LMS Attendance Audit Log",
				"attendance_doctype": req.attendance_doctype,
				"attendance_reference": req.attendance_reference,
				"student": req.student,
				"previous_status": req.original_status,
				"new_status": req.requested_status,
				"changed_by": user,
				"change_timestamp": now_datetime(),
				"reason": approval_remarks or req.correction_reason,
				"approval_reference": req.name,
				"attendance_source": "Correction Approval",
			}
		).insert(ignore_permissions=True)

	notify_correction_decision(req)
	return req.as_dict()


@frappe.whitelist()
def get_correction_requests(status: str | None = None, page: int = 1, page_length: int = 20):
	user = require_authenticated()
	filters = {}
	if status:
		filters["approval_status"] = status

	if not (is_admin_user(user) or is_supervisor_user(user)):
		filters["student"] = user

	start = max((cint(page) - 1) * cint(page_length), 0)
	rows = frappe.get_all(
		"LMS Attendance Correction Request",
		filters=filters,
		fields=[
			"name",
			"student",
			"student_name",
			"attendance_type",
			"attendance_reference",
			"original_status",
			"requested_status",
			"correction_reason",
			"supporting_attachment",
			"approval_status",
			"approved_by",
			"approval_remarks",
			"creation",
		],
		order_by="creation desc",
		start=start,
		page_length=cint(page_length),
	)
	total = frappe.db.count("LMS Attendance Correction Request", filters=filters)
	return {"rows": rows, "total": total, "page": cint(page), "page_length": cint(page_length)}


# --- Dashboards ---

@frappe.whitelist()
def get_supervisor_dashboard(
	academic_year: str | None = None,
	batch: str | None = None,
	course: str | None = None,
	teacher: str | None = None,
	from_date: str | None = None,
	to_date: str | None = None,
):
	require_supervisor_or_admin()
	settings = _get_settings_dict()
	today = nowdate()

	enrollment_filters = {"batch": batch} if batch else {}
	total_enrolled = frappe.db.count("LMS Batch Enrollment", filters=enrollment_filters)

	today_rows = get_student_daily_rows(
		batch=batch, academic_year=academic_year, from_date=today, to_date=today
	)
	if teacher:
		today_rows = [r for r in today_rows if r.teacher == teacher]
	today_stats = calculate_attendance_stats(today_rows, settings)

	all_daily = get_student_daily_rows(
		batch=batch, academic_year=academic_year, from_date=from_date, to_date=to_date
	)
	if teacher:
		all_daily = [r for r in all_daily if r.teacher == teacher]
	daily_stats = calculate_attendance_stats(all_daily, settings)

	all_class = get_student_class_rows(
		batch=batch, course=course, from_date=from_date, to_date=to_date
	)
	if teacher:
		all_class = [r for r in all_class if r.teacher == teacher]

	# Course-wise & Batch-wise breakdown
	by_course: dict[str, list] = {}
	for r in all_class:
		by_course.setdefault(r.course or "General", []).append(r)
	course_wise = [
		{"course": c, **calculate_attendance_stats(grp, settings)}
		for c, grp in sorted(by_course.items())
	]

	by_batch: dict[str, list] = {}
	for r in all_daily:
		by_batch.setdefault(r.batch, []).append(r)
	batch_wise = [
		{"batch": b, **calculate_attendance_stats(grp, settings)}
		for b, grp in sorted(by_batch.items())
	]

	low_students = get_low_attendance_students(
		batch=batch, course=course, academic_year=academic_year, from_date=from_date, to_date=to_date
	)
	pending_corrections = frappe.db.count(
		"LMS Attendance Correction Request", {"approval_status": "Pending"}
	)

	return {
		"total_enrolled_students": total_enrolled,
		"present_today": today_stats["present"],
		"absent_today": today_stats["absent"],
		"late_today": today_stats["late"],
		"excused_today": today_stats["excused"],
		"daily_attendance_percentage": daily_stats["percentage"],
		"course_wise": course_wise,
		"batch_wise": batch_wise,
		"low_attendance_students": low_students[:25],
		"pending_correction_requests": pending_corrections,
	}


@frappe.whitelist()
def get_teacher_dashboard():
	user = require_authenticated()
	if not (is_admin_user(user) or is_teacher_user(user)):
		frappe.throw(_("Only teachers or administrators can view the teacher dashboard."), frappe.PermissionError)

	t_batches = get_teacher_batches(user) if not is_admin_user(user) else frappe.get_all("LMS Batch", pluck="name", limit=50)
	batches = frappe.get_all("LMS Batch", filters={"name": ["in", t_batches]}, fields=["name", "title", "start_date", "end_date"]) if t_batches else []

	today = nowdate()
	today_daily = frappe.get_all(
		"LMS Daily Attendance",
		filters={"batch": ["in", t_batches], "attendance_date": today} if t_batches else {"name": ""},
		fields=["name", "batch", "present_count", "absent_count", "late_count", "excused_count", "total_students", "status"],
	)

	# Pending attendance sessions (live classes up to today without verified/submitted attendance)
	pending_sessions = []
	if t_batches:
		lcs = frappe.get_all(
			"LMS Live Class",
			filters={"batch_name": ["in", t_batches], "date": ["<=", today], "status": ["!=", "Cancelled"]},
			fields=["name", "title", "batch_name", "date", "time"],
			order_by="date desc",
			limit=30,
		)
		for lc in lcs:
			att_status = frappe.db.get_value("LMS Class Attendance", {"live_class_reference": lc.name}, "status")
			if not att_status or att_status in ("Draft", "Pending Review"):
				pending_sessions.append({**lc, "attendance_status": att_status or "Unmarked"})

	qr_tokens = frappe.get_all(
		"LMS Attendance QR Token",
		filters={"generated_by": user, "active_status": 1},
		fields=["name", "session_type", "attendance_session", "batch", "expires_at", "scan_count"],
		order_by="generated_at desc",
		limit=10,
	)

	low_students = []
	for b in t_batches[:10]:
		low_students.extend(get_low_attendance_students(batch=b))

	return {
		"assigned_batches": batches,
		"today_attendance": today_daily,
		"pending_sessions": pending_sessions,
		"qr_sessions": qr_tokens,
		"low_attendance_students": low_students[:25],
	}


@frappe.whitelist()
def get_student_dashboard(from_date: str | None = None, to_date: str | None = None):
	student = require_authenticated()
	settings = _get_settings_dict()

	daily_rows = get_student_daily_rows(student=student, from_date=from_date, to_date=to_date)
	class_rows = get_student_class_rows(student=student, from_date=from_date, to_date=to_date)

	daily_stats = calculate_attendance_stats(daily_rows, settings)
	class_stats = calculate_attendance_stats(class_rows, settings)

	s_batches = get_student_batches(student)
	upcoming_classes = (
		frappe.get_all(
			"LMS Live Class",
			filters={"batch_name": ["in", s_batches], "date": [">=", nowdate()], "status": ["!=", "Cancelled"]},
			fields=["name", "title", "batch_name", "date", "time", "duration", "timezone", "join_url"],
			order_by="date asc, time asc",
			limit=20,
		)
		if s_batches
		else []
	)

	correction_requests = frappe.get_all(
		"LMS Attendance Correction Request",
		filters={"student": student},
		fields=["name", "attendance_type", "attendance_reference", "original_status", "requested_status", "approval_status", "creation"],
		order_by="creation desc",
		limit=20,
	)

	return {
		"student": student,
		"daily_summary": daily_stats,
		"course_summary": class_stats,
		"daily_history": daily_rows[:100],
		"class_history": class_rows[:100],
		"upcoming_classes": upcoming_classes,
		"correction_requests": correction_requests,
		"minimum_attendance_percentage": settings.minimum_attendance_percentage,
	}
