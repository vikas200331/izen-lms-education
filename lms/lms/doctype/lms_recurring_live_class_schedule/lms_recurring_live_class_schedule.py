# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

from __future__ import annotations

import calendar
import json
from datetime import date, datetime, time, timedelta

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, getdate, now_datetime, nowdate

from lms.rbac import (
	get_user_batches_managed,
	get_user_enrolled_batches,
	is_admin,
	is_instructor,
	is_principal,
	require_authenticated,
	sql_in_list,
)

WEEKDAY_MAP = {
	"mon": 0,
	"monday": 0,
	"tue": 1,
	"tuesday": 1,
	"wed": 2,
	"wednesday": 2,
	"thu": 3,
	"thursday": 3,
	"fri": 4,
	"friday": 4,
	"sat": 5,
	"saturday": 5,
	"sun": 6,
	"sunday": 6,
}

BACKGROUND_GENERATION_THRESHOLD = 25


def _parse_time_obj(val) -> time:
	if isinstance(val, time):
		return val
	if isinstance(val, timedelta):
		total = int(val.total_seconds())
		return time((total // 3600) % 24, (total % 3600) // 60, total % 60)
	s = str(val or "09:00:00").strip()
	parts = s.split(":")
	h = int(parts[0])
	m = int(parts[1]) if len(parts) > 1 else 0
	sec = int(float(parts[2])) if len(parts) > 2 else 0
	return time(h, m, sec)


def _compute_duration_minutes(start_time_val, end_time_val, explicit_duration=None) -> int:
	if explicit_duration and cint(explicit_duration) > 0:
		return cint(explicit_duration)
	st = _parse_time_obj(start_time_val)
	et = _parse_time_obj(end_time_val)
	dt1 = datetime.combine(date(2000, 1, 1), st)
	dt2 = datetime.combine(date(2000, 1, 1), et)
	diff = int((dt2 - dt1).total_seconds() // 60)
	if diff <= 0:
		frappe.throw(_("End Time must be after Start Time."))
	return diff


def _parse_holiday_exclusions(raw: str | list | None) -> set[date]:
	if not raw:
		return set()
	if isinstance(raw, list):
		items = raw
	else:
		items = [x.strip() for x in str(raw).replace("\n", ",").split(",") if x.strip()]
	excluded = set()
	for item in items:
		try:
			excluded.add(getdate(item))
		except Exception:
			pass
	return excluded


def _parse_weekdays(raw: str | list | None, fallback_date: date) -> set[int]:
	if not raw:
		return {fallback_date.weekday()}
	if isinstance(raw, list):
		tokens = raw
	else:
		s = str(raw).strip()
		if s.startswith("["):
			try:
				tokens = json.loads(s)
			except Exception:
				tokens = [x.strip() for x in s.split(",") if x.strip()]
		else:
			tokens = [x.strip() for x in s.split(",") if x.strip()]
	days = set()
	for t in tokens:
		key = str(t).strip().lower()
		if key in WEEKDAY_MAP:
			days.add(WEEKDAY_MAP[key])
		elif key.isdigit() and 0 <= int(key) <= 6:
			days.add(int(key))
	return days or {fallback_date.weekday()}


def compute_occurrences(
	*,
	recurrence_type: str,
	start_date_val,
	end_date_val,
	weekdays=None,
	monthly_day: int | None = None,
	holiday_exclusions=None,
	max_recurrence_days: int = 180,
) -> tuple[list[date], list[date]]:
	"""Compute valid occurrence dates and excluded holiday dates."""
	start_d = getdate(start_date_val)
	end_d = getdate(end_date_val)
	if end_d < start_d:
		frappe.throw(_("End Date cannot be before Start Date."))

	max_days = cint(max_recurrence_days) or 180
	if (end_d - start_d).days > max_days:
		frappe.throw(
			_("Recurrence period ({0} days) exceeds maximum allowed ({1} days).").format(
				(end_d - start_d).days, max_days
			)
		)

	holidays = _parse_holiday_exclusions(holiday_exclusions)
	selected_weekdays = _parse_weekdays(weekdays, start_d)
	target_dom = cint(monthly_day) or start_d.day

	occurrences: list[date] = []
	excluded_dates: list[date] = []

	if recurrence_type == "Daily":
		cur = start_d
		while cur <= end_d:
			if cur in holidays:
				excluded_dates.append(cur)
			else:
				occurrences.append(cur)
			cur += timedelta(days=1)

	elif recurrence_type == "Weekly":
		cur = start_d
		while cur <= end_d:
			if cur.weekday() == start_d.weekday():
				if cur in holidays:
					excluded_dates.append(cur)
				else:
					occurrences.append(cur)
			cur += timedelta(days=1)

	elif recurrence_type == "Custom Weekdays":
		cur = start_d
		while cur <= end_d:
			if cur.weekday() in selected_weekdays:
				if cur in holidays:
					excluded_dates.append(cur)
				else:
					occurrences.append(cur)
			cur += timedelta(days=1)

	elif recurrence_type == "Monthly":
		y, m = start_d.year, start_d.month
		while True:
			last_day = calendar.monthrange(y, m)[1]
			day = min(target_dom, last_day)
			candidate = date(y, m, day)
			if candidate > end_d:
				break
			if candidate >= start_d:
				if candidate in holidays:
					excluded_dates.append(candidate)
				else:
					occurrences.append(candidate)
			m += 1
			if m > 12:
				m = 1
				y += 1
	else:
		frappe.throw(_("Unsupported Recurrence Type: {0}").format(recurrence_type))

	return occurrences, excluded_dates


def find_instructor_conflicts(
	instructor: str,
	occurrences: list[date],
	start_time_val,
	duration_minutes: int,
	exclude_schedule: str | None = None,
	exclude_live_class: str | None = None,
) -> list[dict]:
	"""Detect overlapping non-cancelled LMS Live Class sessions for the same instructor."""
	if not instructor or not occurrences:
		return []

	date_strs = [d.isoformat() for d in occurrences]
	existing = frappe.get_all(
		"LMS Live Class",
		filters={
			"host": instructor,
			"date": ["in", date_strs],
			"status": ["!=", "Cancelled"],
		},
		fields=["name", "title", "batch_name", "date", "time", "duration", "recurrence_group"],
	)

	new_start_t = _parse_time_obj(start_time_val)
	conflicts = []
	for row in existing:
		if exclude_schedule and row.recurrence_group == exclude_schedule:
			continue
		if exclude_live_class and row.name == exclude_live_class:
			continue
		row_d = getdate(row.date)
		ns = datetime.combine(row_d, new_start_t)
		ne = ns + timedelta(minutes=cint(duration_minutes))

		es = datetime.combine(row_d, _parse_time_obj(row.time))
		ee = es + timedelta(minutes=cint(row.duration or 60))

		if ns < ee and es < ne:
			conflicts.append(
				{
					"live_class": row.name,
					"title": row.title,
					"batch": row.batch_name,
					"date": row_d.isoformat(),
					"time": str(row.time),
					"duration": row.duration,
				}
			)
	return conflicts


def _can_manage_schedule(batch: str | None = None, user: str | None = None) -> bool:
	user = require_authenticated(user)
	if is_admin(user) or is_principal(user):
		return True
	if is_instructor(user) and batch and batch in get_user_batches_managed(user):
		return True
	return False


def _notify_batch_participants(
	*,
	batch: str,
	instructor: str | None,
	subject: str,
	message: str,
	document_type: str = "LMS Live Class",
	document_name: str | None = None,
):
	"""Create Frappe Notification Log entries for batch students and instructor."""
	recipients = set(frappe.get_all("LMS Batch Enrollment", filters={"batch": batch}, pluck="member"))
	if instructor:
		recipients.add(instructor)
	recipients.discard(frappe.session.user)
	for user in recipients:
		if not user or user == "Guest":
			continue
		try:
			frappe.get_doc(
				{
					"doctype": "Notification Log",
					"for_user": user,
					"from_user": frappe.session.user,
					"subject": subject,
					"email_content": message,
					"type": "Alert",
					"document_type": document_type,
					"document_name": document_name,
				}
			).insert(ignore_permissions=True)
		except Exception:
			pass


class LMSRecurringLiveClassSchedule(Document):
	def validate(self):
		self.duration = _compute_duration_minutes(self.start_time, self.end_time, self.duration)
		if not self.timezone:
			self.timezone = "Asia/Kolkata"
		if not self.max_recurrence_days:
			self.max_recurrence_days = 180

	def append_history(self, action: str, details: str, commit: bool = False):
		try:
			entries = json.loads(self.history_log) if self.history_log else []
		except Exception:
			entries = []
		entries.append(
			{
				"timestamp": str(now_datetime()),
				"user": frappe.session.user,
				"action": action,
				"details": details,
			}
		)
		self.history_log = json.dumps(entries, indent=2)
		if self.name and not self.is_new():
			frappe.db.set_value(self.doctype, self.name, "history_log", self.history_log, update_modified=False)
			if commit:
				frappe.db.commit()

	def generate_sessions(self) -> dict:
		occurrences, excluded = compute_occurrences(
			recurrence_type=self.recurrence_type,
			start_date_val=self.start_date,
			end_date_val=self.end_date,
			weekdays=self.weekdays,
			monthly_day=self.monthly_day,
			holiday_exclusions=self.holiday_exclusions,
			max_recurrence_days=self.max_recurrence_days or 180,
		)
		duration = _compute_duration_minutes(self.start_time, self.end_time, self.duration)
		conflicts = find_instructor_conflicts(
			instructor=self.instructor,
			occurrences=occurrences,
			start_time_val=self.start_time,
			duration_minutes=duration,
			exclude_schedule=self.name,
		)
		if conflicts:
			first = conflicts[0]
			frappe.throw(
				_("Instructor conflict on {0} at {1} with existing session {2}.").format(
					first["date"], first["time"], first["title"]
				)
			)

		created = []
		skipped = []
		start_time_str = _parse_time_obj(self.start_time).strftime("%H:%M:%S")

		for idx, occ_date in enumerate(occurrences, start=1):
			date_str = occ_date.isoformat()
			# Prevent duplicate sessions for same schedule or same batch/date/time/host
			dup = frappe.db.exists(
				"LMS Live Class",
				{
					"batch_name": self.batch,
					"date": date_str,
					"time": start_time_str,
					"host": self.instructor,
					"status": ["!=", "Cancelled"],
				},
			)
			if dup:
				skipped.append(date_str)
				continue

			lc = frappe.new_doc("LMS Live Class")
			lc.title = f"{self.title} (#{idx})"
			lc.batch_name = self.batch
			lc.course = self.course
			lc.host = self.instructor
			lc.date = date_str
			lc.time = start_time_str
			lc.duration = duration
			lc.timezone = self.timezone or "Asia/Kolkata"
			lc.description = self.description or ""
			lc.recurrence_group = self.name
			lc.occurrence_index = idx
			lc.status = "Scheduled"
			if self.conferencing_provider:
				lc.conferencing_provider = self.conferencing_provider
				if self.conferencing_provider == "Zoom" and self.zoom_account:
					lc.zoom_account = self.zoom_account
				elif self.conferencing_provider == "Google Meet" and self.google_meet_account:
					lc.google_meet_account = self.google_meet_account
			else:
				lc.flags.skip_calendar_event = True

			lc.insert(ignore_permissions=True)
			created.append(lc.name)

		total = frappe.db.count("LMS Live Class", {"recurrence_group": self.name})
		frappe.db.set_value(self.doctype, self.name, "total_sessions", total, update_modified=False)
		self.total_sessions = total
		self.append_history(
			"Generated Sessions",
			f"Created {len(created)} sessions, skipped {len(skipped)} duplicates, excluded {len(excluded)} holidays.",
		)

		if created:
			_notify_batch_participants(
				batch=self.batch,
				instructor=self.instructor,
				subject=_("New Recurring Live Classes Scheduled: {0}").format(self.title),
				message=_("{0} recurring live class sessions have been scheduled starting {1}.").format(
					len(created), self.start_date
				),
				document_type="LMS Live Class",
				document_name=created[0],
			)

		return {
			"schedule": self.name,
			"created_count": len(created),
			"created": created,
			"skipped_count": len(skipped),
			"excluded_holidays": [d.isoformat() for d in excluded],
		}


def _run_background_generation(schedule_name: str):
	doc = frappe.get_doc("LMS Recurring Live Class Schedule", schedule_name)
	doc.generate_sessions()
	frappe.db.commit()


# ---------------------------------------------------------------------------
# Whitelisted APIs
# ---------------------------------------------------------------------------

@frappe.whitelist()
def preview_recurring_schedule(
	batch: str,
	instructor: str,
	recurrence_type: str,
	start_date: str,
	end_date: str,
	start_time: str,
	end_time: str,
	weekdays: str | None = None,
	monthly_day: int | None = None,
	holiday_exclusions: str | None = None,
	max_recurrence_days: int = 180,
) -> dict:
	require_authenticated()
	if not _can_manage_schedule(batch):
		frappe.throw(_("You do not have permission to schedule live classes for this batch."), frappe.PermissionError)

	duration = _compute_duration_minutes(start_time, end_time)
	occurrences, excluded = compute_occurrences(
		recurrence_type=recurrence_type,
		start_date_val=start_date,
		end_date_val=end_date,
		weekdays=weekdays,
		monthly_day=monthly_day,
		holiday_exclusions=holiday_exclusions,
		max_recurrence_days=max_recurrence_days,
	)
	conflicts = find_instructor_conflicts(
		instructor=instructor,
		occurrences=occurrences,
		start_time_val=start_time,
		duration_minutes=duration,
	)
	return {
		"duration_minutes": duration,
		"total_occurrences": len(occurrences),
		"occurrences": [d.isoformat() for d in occurrences],
		"excluded_holidays": [d.isoformat() for d in excluded],
		"conflicts": conflicts,
		"uses_background_job": len(occurrences) > BACKGROUND_GENERATION_THRESHOLD,
	}


@frappe.whitelist()
def create_and_generate_schedule(
	title: str,
	batch: str,
	instructor: str,
	recurrence_type: str,
	start_date: str,
	end_date: str,
	start_time: str,
	end_time: str,
	course: str | None = None,
	weekdays: str | None = None,
	monthly_day: int | None = None,
	timezone: str = "Asia/Kolkata",
	holiday_exclusions: str | None = None,
	max_recurrence_days: int = 180,
	conferencing_provider: str | None = None,
	zoom_account: str | None = None,
	google_meet_account: str | None = None,
	description: str | None = None,
	use_background: int | bool = 0,
) -> dict:
	user = require_authenticated()
	if not (is_admin(user) or is_principal(user)):
		frappe.throw(_("Only System Managers, Moderators, or Principals can create recurring schedules."), frappe.PermissionError)

	doc = frappe.get_doc(
		{
			"doctype": "LMS Recurring Live Class Schedule",
			"title": title,
			"batch": batch,
			"course": course,
			"instructor": instructor,
			"recurrence_type": recurrence_type,
			"weekdays": weekdays,
			"monthly_day": cint(monthly_day) if monthly_day else None,
			"start_date": start_date,
			"end_date": end_date,
			"start_time": start_time,
			"end_time": end_time,
			"timezone": timezone or "Asia/Kolkata",
			"holiday_exclusions": holiday_exclusions,
			"max_recurrence_days": cint(max_recurrence_days) or 180,
			"conferencing_provider": conferencing_provider or "",
			"zoom_account": zoom_account,
			"google_meet_account": google_meet_account,
			"description": description,
		}
	)
	doc.insert(ignore_permissions=True)

	occurrences, _excluded = compute_occurrences(
		recurrence_type=doc.recurrence_type,
		start_date_val=doc.start_date,
		end_date_val=doc.end_date,
		weekdays=doc.weekdays,
		monthly_day=doc.monthly_day,
		holiday_exclusions=doc.holiday_exclusions,
		max_recurrence_days=doc.max_recurrence_days or 180,
	)

	if cint(use_background) or len(occurrences) > BACKGROUND_GENERATION_THRESHOLD:
		frappe.enqueue(
			_run_background_generation,
			schedule_name=doc.name,
			queue="default",
			enqueue_after_commit=True,
		)
		frappe.db.commit()
		return {
			"schedule": doc.name,
			"queued": True,
			"expected_sessions": len(occurrences),
		}

	res = doc.generate_sessions()
	frappe.db.commit()
	res["queued"] = False
	return res


@frappe.whitelist()
def edit_recurring_session(live_class: str, scope: str = "one", updates: str | dict | None = None) -> dict:
	"""Edit one session, future sessions, or all non-completed sessions in a recurring series."""
	user = require_authenticated()
	lc = frappe.get_doc("LMS Live Class", live_class)
	if not _can_manage_schedule(lc.batch_name, user):
		frappe.throw(_("You do not have permission to edit this live class."), frappe.PermissionError)

	if isinstance(updates, str):
		updates = json.loads(updates) if updates.strip() else {}
	updates = updates or {}

	allowed_fields = {"title", "description", "time", "duration", "host", "course", "timezone"}
	clean_updates = {k: v for k, v in updates.items() if k in allowed_fields and v is not None}

	if scope == "one" or not lc.recurrence_group:
		if lc.status == "Completed":
			frappe.throw(_("Completed live class sessions cannot be overwritten."))
		old_host = lc.host
		for k, v in clean_updates.items():
			setattr(lc, k, v)
		lc.save(ignore_permissions=True)
		if "host" in clean_updates and clean_updates["host"] != old_host:
			_notify_batch_participants(
				batch=lc.batch_name,
				instructor=lc.host,
				subject=_("Instructor Updated for {0}").format(lc.title),
				message=_("Instructor for {0} on {1} has been changed to {2}.").format(lc.title, lc.date, lc.host),
				document_name=lc.name,
			)
		frappe.db.commit()
		return {"updated": [lc.name]}

	filters: dict = {"recurrence_group": lc.recurrence_group, "status": ["!=", "Completed"]}
	if scope == "future":
		filters["date"] = [">=", lc.date]

	targets = frappe.get_all("LMS Live Class", filters=filters, pluck="name")
	updated = []
	for name in targets:
		doc = frappe.get_doc("LMS Live Class", name)
		for k, v in clean_updates.items():
			if k == "title" and doc.occurrence_index:
				doc.title = f"{v} (#{doc.occurrence_index})"
			else:
				setattr(doc, k, v)
		doc.save(ignore_permissions=True)
		updated.append(name)

	sched = frappe.get_doc("LMS Recurring Live Class Schedule", lc.recurrence_group)
	sched.append_history(f"Edit ({scope})", f"Updated {len(updated)} sessions: {list(clean_updates.keys())}", commit=False)
	frappe.db.commit()
	return {"updated": updated}


@frappe.whitelist()
def cancel_recurring_session(live_class: str, scope: str = "one", reason: str = "") -> dict:
	"""Cancel one session or future non-completed sessions."""
	user = require_authenticated()
	lc = frappe.get_doc("LMS Live Class", live_class)
	if not (is_admin(user) or is_principal(user) or _can_manage_schedule(lc.batch_name, user)):
		frappe.throw(_("You do not have permission to cancel this live class."), frappe.PermissionError)

	if scope == "one" or not lc.recurrence_group:
		if lc.status == "Completed":
			frappe.throw(_("Completed live class sessions cannot be cancelled."))
		lc.status = "Cancelled"
		lc.cancellation_reason = reason
		lc.save(ignore_permissions=True)
		_notify_batch_participants(
			batch=lc.batch_name,
			instructor=lc.host,
			subject=_("Live Class Cancelled: {0}").format(lc.title),
			message=_("The live class {0} scheduled for {1} has been cancelled. {2}").format(
				lc.title, lc.date, reason
			),
			document_name=lc.name,
		)
		frappe.db.commit()
		return {"cancelled": [lc.name]}

	filters: dict = {"recurrence_group": lc.recurrence_group, "status": ["not in", ["Completed", "Cancelled"]]}
	if scope == "future":
		filters["date"] = [">=", lc.date]

	targets = frappe.get_all("LMS Live Class", filters=filters, pluck="name")
	for name in targets:
		frappe.db.set_value("LMS Live Class", name, {"status": "Cancelled", "cancellation_reason": reason})

	sched = frappe.get_doc("LMS Recurring Live Class Schedule", lc.recurrence_group)
	sched.append_history(f"Cancel ({scope})", f"Cancelled {len(targets)} sessions. Reason: {reason}", commit=False)
	_notify_batch_participants(
		batch=lc.batch_name,
		instructor=lc.host,
		subject=_("Recurring Live Classes Cancelled: {0}").format(sched.title),
		message=_("{0} upcoming sessions in {1} have been cancelled. {2}").format(len(targets), sched.title, reason),
		document_name=lc.name,
	)
	frappe.db.commit()
	return {"cancelled": targets}


@frappe.whitelist()
def reschedule_session(
	live_class: str,
	new_date: str,
	new_time: str,
	new_end_time: str | None = None,
) -> dict:
	"""Reschedule an individual live class session with conflict check."""
	user = require_authenticated()
	lc = frappe.get_doc("LMS Live Class", live_class)
	if not _can_manage_schedule(lc.batch_name, user):
		frappe.throw(_("You do not have permission to reschedule this live class."), frappe.PermissionError)
	if lc.status == "Completed":
		frappe.throw(_("Completed live class sessions cannot be rescheduled."))

	duration = _compute_duration_minutes(new_time, new_end_time, lc.duration if not new_end_time else None)
	conflicts = find_instructor_conflicts(
		instructor=lc.host,
		occurrences=[getdate(new_date)],
		start_time_val=new_time,
		duration_minutes=duration,
		exclude_live_class=lc.name,
	)
	if conflicts:
		frappe.throw(_("Instructor has a conflicting session on {0} at {1}.").format(new_date, new_time))

	old_date, old_time = lc.date, lc.time
	lc.date = getdate(new_date).isoformat()
	lc.time = _parse_time_obj(new_time).strftime("%H:%M:%S")
	lc.duration = duration
	lc.status = "Rescheduled"
	lc.save(ignore_permissions=True)

	if lc.recurrence_group:
		sched = frappe.get_doc("LMS Recurring Live Class Schedule", lc.recurrence_group)
		sched.append_history(
			"Rescheduled",
			f"Session {lc.name} moved from {old_date} {old_time} to {lc.date} {lc.time}",
			commit=False,
		)

	_notify_batch_participants(
		batch=lc.batch_name,
		instructor=lc.host,
		subject=_("Live Class Rescheduled: {0}").format(lc.title),
		message=_("{0} has been rescheduled to {1} at {2}.").format(lc.title, lc.date, lc.time),
		document_name=lc.name,
	)
	frappe.db.commit()
	return {"name": lc.name, "date": lc.date, "time": lc.time, "status": lc.status}


@frappe.whitelist()
def get_schedule_history(schedule_name: str) -> list[dict]:
	user = require_authenticated()
	sched = frappe.get_doc("LMS Recurring Live Class Schedule", schedule_name)
	if not _can_manage_schedule(sched.batch, user):
		frappe.throw(_("You do not have permission to view this schedule's history."), frappe.PermissionError)
	try:
		return json.loads(sched.history_log) if sched.history_log else []
	except Exception:
		return []


@frappe.whitelist()
def get_live_class_calendar(
	view: str = "month",
	start_date: str | None = None,
	end_date: str | None = None,
	batch: str | None = None,
	status_filter: str | None = None,
) -> dict:
	"""Return role-scoped live class sessions for Student & Instructor calendar dashboards."""
	user = require_authenticated()
	filters: dict = {}

	if start_date and end_date:
		filters["date"] = ["between", [start_date, end_date]]
	elif start_date:
		filters["date"] = [">=", start_date]

	if batch:
		filters["batch_name"] = batch

	if status_filter == "Upcoming":
		filters["date"] = [">=", nowdate()]
		filters["status"] = ["in", ["Scheduled", "Rescheduled", ""]]
	elif status_filter in ("Scheduled", "Completed", "Cancelled", "Rescheduled"):
		filters["status"] = status_filter

	is_privileged = is_admin(user) or is_principal(user)
	can_host = is_privileged or is_instructor(user)

	sessions = frappe.get_list(
		"LMS Live Class",
		filters=filters,
		fields=[
			"name",
			"title",
			"batch_name",
			"course",
			"host",
			"date",
			"time",
			"duration",
			"timezone",
			"status",
			"recurrence_group",
			"occurrence_index",
			"join_url",
			"start_url",
			"cancellation_reason",
		],
		order_by="date asc, time asc",
		limit_page_length=500,
	)

	# Strip host-only start_url for non-host users (Students)
	for s in sessions:
		if not can_host and s.get("host") != user:
			s["start_url"] = None

	return {"view": view, "sessions": sessions}


def send_upcoming_live_class_reminders():
	"""Scheduled job: notify batch participants about today's upcoming live classes."""
	today = nowdate()
	classes = frappe.get_all(
		"LMS Live Class",
		filters={"date": today, "status": ["in", ["Scheduled", "Rescheduled", ""]]},
		fields=["name", "title", "batch_name", "host", "date", "time"],
	)
	for cls in classes:
		if not cls.batch_name:
			continue
		_notify_batch_participants(
			batch=cls.batch_name,
			instructor=cls.host,
			subject=_("Upcoming Live Class Today: {0}").format(cls.title),
			message=_("Reminder: {0} is scheduled today ({1}) at {2}.").format(cls.title, cls.date, cls.time),
			document_name=cls.name,
		)


# ---------------------------------------------------------------------------
# Permission Hooks
# ---------------------------------------------------------------------------

def get_permission_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if not user or user == "Guest":
		return "1=0"
	if is_admin(user) or is_principal(user):
		return ""
	esc = frappe.db.escape(user)
	clauses = [f"`tabLMS Recurring Live Class Schedule`.`instructor` = {esc}"]
	managed = get_user_batches_managed(user)
	if managed:
		clauses.append(f"`tabLMS Recurring Live Class Schedule`.`batch` IN ({sql_in_list(managed)})")
	enrolled = get_user_enrolled_batches(user)
	if enrolled:
		clauses.append(f"`tabLMS Recurring Live Class Schedule`.`batch` IN ({sql_in_list(enrolled)})")
	return "(" + " OR ".join(clauses) + ")"


def has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	user = user or frappe.session.user
	if not user or user == "Guest":
		return False
	if is_admin(user) or is_principal(user):
		return True
	if ptype in ("write", "create", "delete"):
		if ptype == "create":
			return False
		return _can_manage_schedule(getattr(doc, "batch", None), user)
	batch = getattr(doc, "batch", None)
	if getattr(doc, "instructor", None) == user:
		return True
	if batch and (batch in get_user_batches_managed(user) or batch in get_user_enrolled_batches(user)):
		return True
	return False
