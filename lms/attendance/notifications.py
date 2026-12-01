# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_days, nowdate

from lms.attendance.calculator import get_attendance_settings


def _already_notified(dedup_key: str) -> bool:
	cache_key = f"lms_att_notif:{dedup_key}"
	if frappe.cache().get_value(cache_key):
		return True
	frappe.cache().set_value(cache_key, 1, expires_in_sec=86400)
	return False


def _send_notification(
	recipient: str,
	subject: str,
	message: str,
	doctype: str | None = None,
	docname: str | None = None,
	dedup_key: str | None = None,
	settings: frappe._dict | None = None,
):
	if not recipient or recipient in ("Guest", "Administrator"):
		return
	settings = settings or get_attendance_settings()
	if dedup_key and _already_notified(f"{recipient}:{dedup_key}"):
		return

	if settings.send_in_app_notifications:
		try:
			notif = frappe.new_doc("Notification Log")
			notif.update(
				{
					"for_user": recipient,
					"type": "Alert",
					"document_type": doctype,
					"document_name": docname,
					"subject": subject,
					"email_content": message,
				}
			)
			notif.insert(ignore_permissions=True)
		except Exception as exc:
			frappe.logger("lms.attendance").warning(f"Notification Log failed: {exc}")

	if settings.send_email_notifications and "@" in str(recipient):
		try:
			frappe.sendmail(
				recipients=[recipient],
				subject=subject,
				message=message,
				now=False,
			)
		except Exception as exc:
			frappe.logger("lms.attendance").warning(f"Attendance email failed: {exc}")


def notify_attendance_marked(doc, attendance_label: str = "Attendance"):
	settings = get_attendance_settings()
	if not settings.notify_on_attendance_marked or not getattr(doc, "teacher", None):
		return

	subject = _("{0} marked for {1}").format(attendance_label, doc.batch)
	message = _("{0} ({1}) has been saved with {2} records.").format(
		attendance_label, doc.name, len(doc.records or [])
	)
	_send_notification(
		recipient=doc.teacher,
		subject=subject,
		message=message,
		doctype=doc.doctype,
		docname=doc.name,
		dedup_key=f"marked:{doc.doctype}:{doc.name}",
		settings=settings,
	)


def notify_absent_students(doc, absent_students: list[str], date_str: str):
	settings = get_attendance_settings()
	if not settings.notify_on_absent or not absent_students:
		return

	subject = _("Marked Absent on {0}").format(date_str)
	message = _("You were marked Absent for {0} ({1}) on {2}. If this is an error, you can submit a correction request.").format(
		doc.batch, doc.name, date_str
	)
	for student in absent_students:
		_send_notification(
			recipient=student,
			subject=subject,
			message=message,
			doctype=doc.doctype,
			docname=doc.name,
			dedup_key=f"absent:{doc.doctype}:{doc.name}:{student}",
			settings=settings,
		)


def notify_low_attendance(student: str, percentage: float, threshold: float, context_label: str):
	settings = get_attendance_settings()
	if not settings.notify_on_low_attendance:
		return

	subject = _("Low Attendance Alert ({0}%)").format(percentage)
	message = _("Your attendance for {0} is {1}%, which is below the required minimum of {2}%.").format(
		context_label, percentage, threshold
	)
	_send_notification(
		recipient=student,
		subject=subject,
		message=message,
		dedup_key=f"low:{context_label}:{nowdate()}",
		settings=settings,
	)


def notify_correction_submitted(req_doc):
	settings = get_attendance_settings()
	if not settings.notify_on_correction_request:
		return

	supervisors = frappe.get_all(
		"Has Role",
		filters={"role": ["in", ["Principal", "Moderator"]], "parenttype": "User"},
		pluck="parent",
	)
	subject = _("Attendance Correction Request: {0}").format(req_doc.name)
	message = _("{0} requested a status change from {1} to {2} for {3}.").format(
		req_doc.student, req_doc.original_status, req_doc.requested_status, req_doc.attendance_reference
	)
	for sup in set(supervisors):
		_send_notification(
			recipient=sup,
			subject=subject,
			message=message,
			doctype=req_doc.doctype,
			docname=req_doc.name,
			dedup_key=f"corr_sub:{req_doc.name}",
			settings=settings,
		)


def notify_correction_decision(req_doc):
	settings = get_attendance_settings()
	if not settings.notify_on_correction_decision:
		return

	subject = _("Attendance Correction {0}: {1}").format(req_doc.approval_status, req_doc.name)
	message = _("Your attendance correction request ({0}) has been {1}.").format(
		req_doc.name, req_doc.approval_status
	)
	for recipient in {req_doc.student, req_doc.requested_by}:
		if recipient:
			_send_notification(
				recipient=recipient,
				subject=subject,
				message=message,
				doctype=req_doc.doctype,
				docname=req_doc.name,
				dedup_key=f"corr_dec:{req_doc.name}:{req_doc.approval_status}",
				settings=settings,
			)


def send_unmarked_session_reminders():
	"""Daily scheduled job (idempotent) to remind teachers of yesterday's unmarked live classes."""
	settings = get_attendance_settings()
	if not settings.notify_on_unmarked_session:
		return

	yesterday = add_days(nowdate(), -1)
	live_classes = frappe.get_all(
		"LMS Live Class",
		filters={"date": yesterday, "status": ["!=", "Cancelled"]},
		fields=["name", "title", "batch_name", "host", "date"],
	)
	for lc in live_classes:
		if frappe.db.exists("LMS Class Attendance", {"live_class_reference": lc.name}):
			continue
		if lc.host:
			_send_notification(
				recipient=lc.host,
				subject=_("Attendance Not Completed: {0}").format(lc.title),
				message=_("Attendance for live class '{0}' ({1}) on {2} has not been submitted yet.").format(
					lc.title, lc.batch_name, lc.date
				),
				doctype="LMS Live Class",
				docname=lc.name,
				dedup_key=f"unmarked:{lc.name}:{yesterday}",
				settings=settings,
			)
