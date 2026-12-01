# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import base64
import hashlib
import io
import secrets
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import frappe
import pyqrcode
from frappe import _
from frappe.utils import cint, get_datetime, now_datetime

from lms.attendance.calculator import get_attendance_settings
from lms.attendance.permissions import (
	get_teacher_batches,
	is_admin_user,
	require_authenticated,
	require_teacher_or_admin,
)


@frappe.whitelist()
def get_qr_eligible_sessions(session_type: str = "Class Attendance"):
	"""Return recent non-cancelled Daily or Class Attendance sessions for QR generation."""
	user = require_authenticated()
	require_teacher_or_admin(user=user)

	batch_filter = {}
	if not is_admin_user(user):
		batches = get_teacher_batches(user)
		if not batches:
			return []
		batch_filter = {"batch": ["in", batches]}

	if session_type == "Daily Attendance":
		rows = frappe.get_all(
			"LMS Daily Attendance",
			filters=batch_filter,
			fields=["name", "batch", "attendance_date", "status"],
			order_by="attendance_date desc, creation desc",
			limit=50,
		)
		return [
			{
				"label": f"{r.name} — {r.batch} ({r.attendance_date})",
				"value": r.name,
			}
			for r in rows
		]

	rows = frappe.get_all(
		"LMS Class Attendance",
		filters={**batch_filter, "status": ["!=", "Cancelled"]},
		fields=["name", "batch", "course", "session_date", "status"],
		order_by="session_date desc, creation desc",
		limit=50,
	)
	return [
		{
			"label": f"{r.name} — {r.batch}{f' / {r.course}' if r.course else ''} ({r.session_date})",
			"value": r.name,
		}
		for r in rows
	]


def _extract_raw_token(token_or_url: str) -> str:
	val = token_or_url.strip()
	if "qr_token=" in val:
		parsed = urlparse(val)
		qs = parse_qs(parsed.query)
		if qs.get("qr_token"):
			return qs["qr_token"][0].strip()
	return val


def _hash_token(raw_token: str) -> str:
	return hashlib.sha256(_extract_raw_token(raw_token).upper().encode("utf-8")).hexdigest()


_QR_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def _generate_short_token(length: int = 6) -> str:
	return "".join(secrets.choice(_QR_ALPHABET) for _ in range(length))


def _build_qr_svg_data_uri(payload: str) -> str:
	qr = pyqrcode.create(payload)
	buf = io.BytesIO()
	qr.svg(buf, scale=5, background="#ffffff", module_color="#0f172a")
	encoded = base64.b64encode(buf.getvalue()).decode("ascii")
	return f"data:image/svg+xml;base64,{encoded}"


def _resolve_session_context(session_type: str, attendance_session: str) -> tuple[str, object]:
	if session_type == "Daily Attendance":
		doc = frappe.get_doc("LMS Daily Attendance", attendance_session)
		return doc.batch, doc
	doc = frappe.get_doc("LMS Class Attendance", attendance_session)
	return doc.batch, doc


@frappe.whitelist()
def generate_qr_token(session_type: str, attendance_session: str):
	"""Generate a short-lived cryptographic QR token for an attendance session."""
	settings = get_attendance_settings()
	if not settings.enable_qr_attendance:
		frappe.throw(_("QR Attendance is currently disabled in Attendance Settings."))

	batch, session_doc = _resolve_session_context(session_type, attendance_session)
	require_teacher_or_admin(batch=batch, course=getattr(session_doc, "course", None))

	if getattr(session_doc, "status", None) == "Cancelled":
		frappe.throw(_("Cannot generate QR code for a cancelled session."))

	# Deactivate previous active tokens for this session
	active_tokens = frappe.get_all(
		"LMS Attendance QR Token",
		filters={
			"session_type": session_type,
			"attendance_session": attendance_session,
			"active_status": 1,
		},
		pluck="name",
	)
	for token_name in active_tokens:
		frappe.db.set_value(
			"LMS Attendance QR Token",
			token_name,
			{"active_status": 0, "used_invalidated_status": "Invalidated"},
		)

	raw_token = _generate_short_token(6)
	token_hash = _hash_token(raw_token)
	validity_seconds = max(cint(settings.qr_token_validity or 120), 15)
	now = now_datetime()
	expires_at = now + timedelta(seconds=validity_seconds)

	token_doc = frappe.get_doc(
		{
			"doctype": "LMS Attendance QR Token",
			"session_type": session_type,
			"attendance_session": attendance_session,
			"batch": batch,
			"secure_token_hash": token_hash,
			"generated_by": frappe.session.user,
			"generated_at": now,
			"expires_at": expires_at,
			"active_status": 1,
			"used_invalidated_status": "Active",
			"scan_count": 0,
		}
	)
	token_doc.insert(ignore_permissions=True)

	qr_url = frappe.utils.get_url(f"/lms/attendance?qr_token={raw_token}")
	qr_svg = _build_qr_svg_data_uri(qr_url)
	return {
		"token_name": token_doc.name,
		"raw_token": raw_token,
		"qr_url": qr_url,
		"qr_svg": qr_svg,
		"expires_at": str(expires_at),
		"validity_seconds": validity_seconds,
		"session_type": session_type,
		"attendance_session": attendance_session,
		"batch": batch,
	}


@frappe.whitelist()
def deactivate_qr_token(token_name: str):
	"""Deactivate an active QR token."""
	token_doc = frappe.get_doc("LMS Attendance QR Token", token_name)
	require_teacher_or_admin(batch=token_doc.batch)
	token_doc.active_status = 0
	token_doc.used_invalidated_status = "Invalidated"
	token_doc.save(ignore_permissions=True)
	return {"status": "Invalidated", "token_name": token_doc.name}


@frappe.whitelist()
def get_qr_session_status(token_name: str):
	"""Return live scan count and recent QR check-in audit entries for a token."""
	token_doc = frappe.get_doc("LMS Attendance QR Token", token_name)
	require_teacher_or_admin(batch=token_doc.batch)
	recent = frappe.get_all(
		"LMS Attendance Audit Log",
		filters={"reason": f"QR Check-in ({token_doc.name})"},
		fields=["student", "change_timestamp"],
		order_by="change_timestamp desc",
		limit=15,
	)
	return {
		"token_name": token_doc.name,
		"scan_count": cint(token_doc.scan_count or 0),
		"active_status": cint(token_doc.active_status),
		"used_invalidated_status": token_doc.used_invalidated_status,
		"expires_at": str(token_doc.expires_at),
		"recent_checkins": recent,
	}


def _check_scan_rate_limit(user: str):
	cache_key = f"qr_scan_rl:{user}"
	count = cint(frappe.cache().get_value(cache_key) or 0)
	if count >= 15:
		frappe.throw(_("Too many QR scan attempts. Please wait a minute and try again."), frappe.RateLimitExceededError)
	frappe.cache().set_value(cache_key, count + 1, expires_in_sec=60)


@frappe.whitelist()
def scan_qr_attendance(token: str):
	"""Validate a scanned QR token and record server-verified student check-in."""
	student = require_authenticated()
	settings = get_attendance_settings()
	if not settings.enable_qr_attendance:
		frappe.throw(_("QR Attendance is currently disabled."))

	_check_scan_rate_limit(student)

	if not token or not isinstance(token, str):
		frappe.throw(_("Invalid QR token."))

	token_hash = _hash_token(token)
	token_row = frappe.db.get_value(
		"LMS Attendance QR Token",
		{"secure_token_hash": token_hash},
		[
			"name",
			"session_type",
			"attendance_session",
			"batch",
			"expires_at",
			"active_status",
			"used_invalidated_status",
		],
		as_dict=True,
	)

	if not token_row:
		frappe.throw(_("Invalid or unrecognized QR code."))

	if not token_row.active_status or token_row.used_invalidated_status != "Active":
		frappe.throw(_("This QR code is no longer active."))

	now = now_datetime()
	if now > get_datetime(token_row.expires_at):
		frappe.db.set_value(
			"LMS Attendance QR Token",
			token_row.name,
			{"active_status": 0, "used_invalidated_status": "Expired"},
		)
		frappe.throw(_("This QR code has expired."))

	# Verify batch or course enrollment on backend
	batch, session_doc = _resolve_session_context(
		token_row.session_type, token_row.attendance_session
	)
	if batch:
		if not frappe.db.exists("LMS Batch Enrollment", {"batch": batch, "member": student}):
			frappe.throw(_("You are not enrolled in the batch for this attendance session."), frappe.PermissionError)
	elif getattr(session_doc, "course", None):
		if not frappe.db.exists("LMS Enrollment", {"course": session_doc.course, "member": student}):
			frappe.throw(_("You are not enrolled in the course for this attendance session."), frappe.PermissionError)

	# Record attendance atomically inside transaction
	if getattr(session_doc, "status", None) == "Cancelled":
		frappe.throw(_("This attendance session has been cancelled."))

	if token_row.session_type == "Daily Attendance":
		existing_row = next((r for r in session_doc.records if r.student == student), None)
		if existing_row and existing_row.attendance_method == "QR" and existing_row.check_in_time:
			frappe.throw(_("Attendance already recorded via QR for this session."))

		prev_status = existing_row.status if existing_row else None
		if existing_row:
			existing_row.status = "Present"
			existing_row.attendance_method = "QR"
			existing_row.check_in_time = now
			existing_row.marked_by = student
		else:
			session_doc.append(
				"records",
				{
					"student": student,
					"user": student,
					"status": "Present",
					"attendance_method": "QR",
					"check_in_time": now,
					"marked_by": student,
				},
			)
		session_doc.save(ignore_permissions=True)
	else:
		# Check QR attendance window if start_time is set
		if session_doc.session_date and session_doc.start_time and settings.qr_attendance_window:
			session_start = get_datetime(f"{session_doc.session_date} {session_doc.start_time}")
			window_mins = cint(settings.qr_attendance_window)
			if now < session_start - timedelta(minutes=window_mins):
				frappe.throw(_("QR check-in window for this session has not opened yet."))

		existing_row = next((r for r in session_doc.records if r.student == student), None)
		if existing_row and existing_row.attendance_method == "QR" and existing_row.join_time:
			frappe.throw(_("Attendance already recorded via QR for this session."))

		prev_status = existing_row.attendance_status if existing_row else None
		if existing_row:
			existing_row.attendance_status = "Present"
			existing_row.attendance_method = "QR"
			existing_row.join_time = now
			existing_row.attendance_percentage = 100.0
		else:
			session_doc.append(
				"records",
				{
					"student": student,
					"user": student,
					"attendance_status": "Present",
					"attendance_method": "QR",
					"join_time": now,
					"attendance_percentage": 100.0,
				},
			)
		session_doc.save(ignore_permissions=True)

	# Increment scan_count and write audit log
	frappe.db.sql(
		"UPDATE `tabLMS Attendance QR Token` SET scan_count = COALESCE(scan_count, 0) + 1 WHERE name = %s",
		(token_row.name,),
	)
	frappe.get_doc(
		{
			"doctype": "LMS Attendance Audit Log",
			"attendance_doctype": session_doc.doctype,
			"attendance_reference": session_doc.name,
			"student": student,
			"previous_status": prev_status or "Unmarked",
			"new_status": "Present",
			"changed_by": student,
			"change_timestamp": now,
			"reason": f"QR Check-in ({token_row.name})",
			"attendance_source": "QR",
		}
	).insert(ignore_permissions=True)

	return {
		"status": "Success",
		"message": _("Attendance recorded successfully."),
		"session": session_doc.name,
		"session_type": token_row.session_type,
		"batch": batch,
		"checked_in_at": str(now),
	}
