# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import cint, flt, get_datetime, now_datetime

from lms.attendance.calculator import get_attendance_settings
from lms.attendance.permissions import require_teacher_or_admin
from lms.lms.doctype.lms_live_class.lms_live_class import get_attendance as fetch_zoom_participants


def _aggregate_participant_intervals(participants: list[dict]) -> dict[str, dict]:
	"""Aggregate multiple join/leave intervals per registered LMS User email."""
	aggregated: dict[str, dict] = {}
	for p in participants or []:
		email = (p.get("user_email") or p.get("member") or "").strip().lower()
		if not email:
			continue

		# Match to a registered LMS User
		user_name = frappe.db.get_value("User", {"email": email}, "name") or (
			email if frappe.db.exists("User", email) else None
		)
		if not user_name:
			continue

		join_dt = get_datetime(p.get("join_time") or p.get("joined_at")) if (p.get("join_time") or p.get("joined_at")) else None
		leave_dt = get_datetime(p.get("leave_time") or p.get("left_at")) if (p.get("leave_time") or p.get("left_at")) else None

		# Duration from Zoom is in seconds; from LMS Live Class Participant is in minutes
		if "join_time" in p:
			mins = cint(p.get("duration") or 0) // 60
		else:
			mins = cint(p.get("duration") or 0)

		entry = aggregated.setdefault(
			user_name,
			{
				"student": user_name,
				"join_time": join_dt,
				"leave_time": leave_dt,
				"total_minutes": 0,
			},
		)
		entry["total_minutes"] += max(mins, 0)
		if join_dt and (entry["join_time"] is None or join_dt < entry["join_time"]):
			entry["join_time"] = join_dt
		if leave_dt and (entry["leave_time"] is None or leave_dt > entry["leave_time"]):
			entry["leave_time"] = leave_dt

	return aggregated


@frappe.whitelist()
def sync_live_class_attendance(live_class_name: str):
	"""Synchronize attendance for an LMS Live Class occurrence into LMS Class Attendance.

	- For Zoom: aggregates participant join/leave intervals, computes attended minutes
	  and percentage against configurable threshold.
	- For Google Meet (or when provider data is unavailable): creates/updates a
	  Pending Review session so teachers can review and verify rather than faking data.
	"""
	settings = get_attendance_settings()
	if not settings.enable_live_class_attendance:
		frappe.throw(_("Live Class Attendance synchronization is disabled in Attendance Settings."))

	lc = frappe.get_doc("LMS Live Class", live_class_name)
	require_teacher_or_admin(batch=lc.batch_name)

	if getattr(lc, "status", "Scheduled") == "Cancelled":
		frappe.throw(_("Cannot synchronize attendance for a cancelled live class."))

	enrolled_students = frappe.get_all(
		"LMS Batch Enrollment",
		filters={"batch": lc.batch_name},
		pluck="member",
	)
	course = frappe.db.get_value(
		"Batch Course", {"parenttype": "LMS Batch", "parent": lc.batch_name}, "course"
	)

	existing_name = frappe.db.get_value(
		"LMS Class Attendance", {"live_class_reference": lc.name}, "name"
	)
	if existing_name:
		att_doc = frappe.get_doc("LMS Class Attendance", existing_name)
	else:
		att_doc = frappe.new_doc("LMS Class Attendance")
		att_doc.update(
			{
				"course": course,
				"batch": lc.batch_name,
				"live_class_reference": lc.name,
				"class_session_id": lc.name,
				"session_date": lc.date,
				"start_time": lc.time,
				"teacher": lc.host or frappe.session.user,
				"attendance_method": "Live Class Sync",
			}
		)

	provider = lc.conferencing_provider or "Zoom"
	participant_map: dict[str, dict] = {}
	provider_data_available = False
	sync_source = f"{provider} Sync"

	if provider == "Zoom" and lc.uuid and lc.zoom_account:
		try:
			raw_participants = fetch_zoom_participants(lc)
			participant_map = _aggregate_participant_intervals(raw_participants)
			provider_data_available = True
			sync_source = "Zoom API"
		except Exception as exc:
			frappe.logger("lms.attendance").warning(f"Zoom sync fallback for {lc.name}: {exc}")
			# Fallback to existing LMS Live Class Participant rows if already synced
			existing_parts = frappe.get_all(
				"LMS Live Class Participant",
				filters={"live_class": lc.name},
				fields=["member", "joined_at", "left_at", "duration"],
			)
			if existing_parts:
				participant_map = _aggregate_participant_intervals(existing_parts)
				provider_data_available = True
				sync_source = "LMS Live Class Participant"
	else:
		# Google Meet or missing Zoom UUID: check LMS Live Class Participant, else Pending Review
		existing_parts = frappe.get_all(
			"LMS Live Class Participant",
			filters={"live_class": lc.name},
			fields=["member", "joined_at", "left_at", "duration"],
		)
		if existing_parts:
			participant_map = _aggregate_participant_intervals(existing_parts)
			provider_data_available = True
			sync_source = "LMS Live Class Participant"
		else:
			sync_source = f"{provider} (Teacher Review Required)"

	min_pct = flt(settings.minimum_live_class_attendance_percentage or 60.0)
	class_duration = max(cint(lc.duration or 60), 1)
	now = now_datetime()

	existing_rows_by_student = {r.student: r for r in (att_doc.records or [])}
	all_students = list(dict.fromkeys(list(enrolled_students) + list(participant_map.keys())))

	for student in all_students:
		pdata = participant_map.get(student)
		row = existing_rows_by_student.get(student)
		prev_status = row.attendance_status if row else None

		if provider_data_available:
			if pdata:
				mins = pdata["total_minutes"]
				pct = min(100.0, round((mins / class_duration) * 100.0, 2))
				new_status = "Present" if pct >= min_pct else ("Partial" if mins > 0 else "Absent")
				method = "Zoom Sync" if provider == "Zoom" else "Google Meet Review"
				join_time = pdata["join_time"]
				leave_time = pdata["leave_time"]
			else:
				mins = 0
				pct = 0.0
				new_status = "Absent"
				method = "Zoom Sync" if provider == "Zoom" else "Google Meet Review"
				join_time = None
				leave_time = None
		else:
			# Do not fabricate attendance when provider data is unavailable
			mins = row.total_attended_minutes if row else 0
			pct = row.attendance_percentage if row else 0.0
			new_status = row.attendance_status if row else "Absent"
			method = "Google Meet Review"
			join_time = row.join_time if row else None
			leave_time = row.leave_time if row else None

		if row:
			row.attendance_status = new_status
			row.attendance_method = method
			row.join_time = join_time
			row.leave_time = leave_time
			row.total_attended_minutes = mins
			row.attendance_percentage = pct
		else:
			att_doc.append(
				"records",
				{
					"student": student,
					"user": student,
					"attendance_status": new_status,
					"attendance_method": method,
					"join_time": join_time,
					"leave_time": leave_time,
					"total_attended_minutes": mins,
					"attendance_percentage": pct,
				},
			)

		if prev_status and prev_status != new_status:
			frappe.get_doc(
				{
					"doctype": "LMS Attendance Audit Log",
					"attendance_doctype": "LMS Class Attendance",
					"attendance_reference": att_doc.name or lc.name,
					"student": student,
					"previous_status": prev_status,
					"new_status": new_status,
					"changed_by": frappe.session.user,
					"change_timestamp": now,
					"reason": f"Live Class Sync ({sync_source})",
					"attendance_source": sync_source,
				}
			).insert(ignore_permissions=True)

	att_doc.sync_source = sync_source
	att_doc.last_synced_at = now
	att_doc.status = "Submitted" if provider_data_available else "Pending Review"
	att_doc.save(ignore_permissions=True)

	return {
		"class_attendance": att_doc.name,
		"status": att_doc.status,
		"sync_source": sync_source,
		"provider_data_available": provider_data_available,
		"total_students": att_doc.total_enrolled_students,
		"present_count": att_doc.present_count,
	}


@frappe.whitelist()
def verify_class_attendance(class_attendance_name: str):
	"""Allow an authorized teacher/admin to verify synced or reviewed class attendance."""
	doc = frappe.get_doc("LMS Class Attendance", class_attendance_name)
	require_teacher_or_admin(batch=doc.batch, course=doc.course)
	doc.status = "Verified"
	for row in doc.records or []:
		row.verified_by = frappe.session.user
	doc.save(ignore_permissions=True)
	return {"name": doc.name, "status": doc.status, "verified_by": frappe.session.user}


def sync_all_pending_live_classes():
	"""Scheduled background job (idempotent) to sync completed live classes."""
	settings = get_attendance_settings()
	if not settings.enable_live_class_attendance:
		return

	classes = frappe.get_all(
		"LMS Live Class",
		filters={"status": ["!=", "Cancelled"], "date": ["<=", frappe.utils.nowdate()]},
		pluck="name",
		limit=50,
	)
	for lc_name in classes:
		existing_status = frappe.db.get_value(
			"LMS Class Attendance", {"live_class_reference": lc_name}, "status"
		)
		if existing_status == "Verified":
			continue
		try:
			sync_live_class_attendance(lc_name)
		except Exception as exc:
			frappe.logger("lms.attendance").warning(f"Scheduled sync failed for {lc_name}: {exc}")
