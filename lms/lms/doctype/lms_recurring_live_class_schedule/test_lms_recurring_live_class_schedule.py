# Copyright (c) 2026, Izensphere and Contributors
# See license.txt

from datetime import date
from unittest.mock import patch

import frappe
from frappe.utils import add_days, nowdate

from lms.attendance.api import save_class_attendance
from lms.lms.doctype.lms_recurring_live_class_schedule.lms_recurring_live_class_schedule import (
	cancel_recurring_session,
	compute_occurrences,
	create_and_generate_schedule,
	edit_recurring_session,
	get_live_class_calendar,
	preview_recurring_schedule,
	reschedule_session,
)
from lms.lms.test_helpers import BaseTestUtils


class TestLMSRecurringLiveClassSchedule(BaseTestUtils):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		self.principal = self._create_user("rls-principal@example.com", "RLS", "Principal", ["Principal"])
		self.instructor = self._create_user("rls-inst@example.com", "RLS", "Instructor", ["Instructor"])
		self.creator = self._create_user("rls-creator@example.com", "RLS", "Creator", ["Course Creator"])
		self.student = self._create_user("rls-student@example.com", "RLS", "Student", ["LMS Student"])
		self.outsider = self._create_user("rls-outsider@example.com", "RLS", "Outsider", ["LMS Student"])

		self.course = self._create_course(title="RLS Test Course", instructor=self.instructor.name)
		self._create_evaluator(evaluator_email=self.instructor.name)
		self.batch = self._create_batch(
			self.course.name,
			instructor=self.instructor.name,
			title="RLS Test Batch",
			evaluator=self.instructor.name,
		)
		enr = frappe.get_doc({"doctype": "LMS Batch Enrollment", "member": self.student.name, "batch": self.batch.name})
		enr.insert(ignore_permissions=True)
		self.cleanup_items.append(("LMS Batch Enrollment", enr.name))

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def test_daily_weekly_monthly_weekdays_and_holidays(self):
		# Daily with 1 holiday excluded
		occ_d, excl_d = compute_occurrences(
			recurrence_type="Daily",
			start_date_val="2026-12-07",
			end_date_val="2026-12-10",
			holiday_exclusions="2026-12-08",
		)
		self.assertEqual([d.isoformat() for d in occ_d], ["2026-12-07", "2026-12-09", "2026-12-10"])
		self.assertEqual([d.isoformat() for d in excl_d], ["2026-12-08"])

		# Weekly
		occ_w, _ = compute_occurrences(
			recurrence_type="Weekly",
			start_date_val="2026-12-07",
			end_date_val="2026-12-21",
		)
		self.assertEqual([d.isoformat() for d in occ_w], ["2026-12-07", "2026-12-14", "2026-12-21"])

		# Monthly
		occ_m, _ = compute_occurrences(
			recurrence_type="Monthly",
			start_date_val="2026-12-15",
			end_date_val="2027-02-20",
			monthly_day=15,
		)
		self.assertEqual([d.isoformat() for d in occ_m], ["2026-12-15", "2027-01-15", "2027-02-15"])

		# Custom Weekdays (Mon, Wed, Fri)
		occ_cw, _ = compute_occurrences(
			recurrence_type="Custom Weekdays",
			start_date_val="2026-12-07",
			end_date_val="2026-12-13",
			weekdays="Mon,Wed,Fri",
		)
		self.assertEqual([d.isoformat() for d in occ_cw], ["2026-12-07", "2026-12-09", "2026-12-11"])

	def test_generation_duplicate_prevention_and_instructor_conflict(self):
		frappe.set_user(self.principal.name)
		res = create_and_generate_schedule(
			title="RLS Python Series",
			batch=self.batch.name,
			course=self.course.name,
			instructor=self.instructor.name,
			recurrence_type="Weekly",
			start_date="2026-12-14",
			end_date="2026-12-28",
			start_time="10:00:00",
			end_time="11:00:00",
			timezone="America/New_York",
		)
		self.cleanup_items.append(("LMS Recurring Live Class Schedule", res["schedule"]))
		for lc_name in res["created"]:
			self.cleanup_items.append(("LMS Live Class", lc_name))

		self.assertEqual(res["created_count"], 3)
		self.assertEqual(frappe.db.get_value("LMS Live Class", res["created"][0], "timezone"), "America/New_York")

		# Re-running generate_sessions on same schedule skips duplicates
		sched = frappe.get_doc("LMS Recurring Live Class Schedule", res["schedule"])
		dup_res = sched.generate_sessions()
		self.assertEqual(dup_res["created_count"], 0)
		self.assertEqual(dup_res["skipped_count"], 3)

		# Previewing an overlapping schedule for same instructor detects conflict
		prev = preview_recurring_schedule(
			batch=self.batch.name,
			instructor=self.instructor.name,
			recurrence_type="Weekly",
			start_date="2026-12-14",
			end_date="2026-12-21",
			start_time="10:30:00",
			end_time="11:30:00",
		)
		self.assertGreaterEqual(len(prev["conflicts"]), 1)

	def test_edit_cancel_reschedule_and_preserve_completed(self):
		frappe.set_user(self.principal.name)
		res = create_and_generate_schedule(
			title="RLS Edit Series",
			batch=self.batch.name,
			course=self.course.name,
			instructor=self.instructor.name,
			recurrence_type="Weekly",
			start_date="2026-12-14",
			end_date="2026-12-28",
			start_time="14:00:00",
			end_time="15:00:00",
		)
		self.cleanup_items.append(("LMS Recurring Live Class Schedule", res["schedule"]))
		for lc_name in res["created"]:
			self.cleanup_items.append(("LMS Live Class", lc_name))

		s1, s2, s3 = res["created"]
		# Mark s1 Completed
		frappe.db.set_value("LMS Live Class", s1, "status", "Completed")

		# Edit future from s2: s1 must NOT be overwritten
		edit_recurring_session(s2, scope="future", updates={"title": "RLS Updated"})
		self.assertEqual(frappe.db.get_value("LMS Live Class", s1, "title"), "RLS Edit Series (#1)")
		self.assertEqual(frappe.db.get_value("LMS Live Class", s2, "title"), "RLS Updated (#2)")
		self.assertEqual(frappe.db.get_value("LMS Live Class", s3, "title"), "RLS Updated (#3)")

		# Reschedule s2
		resched = reschedule_session(s2, "2026-12-22", "16:00:00", "17:00:00")
		self.assertEqual(resched["status"], "Rescheduled")

		# Cancel s3 individually
		canc = cancel_recurring_session(s3, scope="one", reason="Holiday")
		self.assertEqual(canc["cancelled"], [s3])
		self.assertEqual(frappe.db.get_value("LMS Live Class", s3, "status"), "Cancelled")

	def test_permissions_attendance_and_background_enqueue(self):
		frappe.set_user(self.principal.name)
		res = create_and_generate_schedule(
			title="RLS Perm & Att",
			batch=self.batch.name,
			course=self.course.name,
			instructor=self.instructor.name,
			recurrence_type="Weekly",
			start_date="2026-12-14",
			end_date="2026-12-21",
			start_time="08:00:00",
			end_time="09:00:00",
		)
		self.cleanup_items.append(("LMS Recurring Live Class Schedule", res["schedule"]))
		for lc_name in res["created"]:
			self.cleanup_items.append(("LMS Live Class", lc_name))

		s1, s2 = res["created"]

		# Content Creator has no scheduling permissions
		frappe.set_user(self.creator.name)
		with self.assertRaises(frappe.PermissionError):
			create_and_generate_schedule(
				title="Unauth",
				batch=self.batch.name,
				instructor=self.instructor.name,
				recurrence_type="Daily",
				start_date="2026-12-14",
				end_date="2026-12-15",
				start_time="08:00:00",
				end_time="09:00:00",
			)

		# Enrolled student sees sessions in calendar with start_url stripped
		frappe.set_user(self.student.name)
		cal = get_live_class_calendar(view="month")
		names = [s["name"] for s in cal["sessions"]]
		self.assertIn(s1, names)
		self.assertIsNone(next(s for s in cal["sessions"] if s["name"] == s1)["start_url"])

		# Outsider sees none of these sessions
		frappe.set_user(self.outsider.name)
		cal_out = get_live_class_calendar(view="month")
		self.assertNotIn(s1, [s["name"] for s in cal_out["sessions"]])

		# Separate attendance per occurrence
		frappe.set_user(self.instructor.name)
		a1 = save_class_attendance(
			batch=self.batch.name,
			course=self.course.name,
			live_class_reference=s1,
			session_date="2026-12-14",
			records=[{"student": self.student.email, "attendance_status": "Present"}],
		)
		a2 = save_class_attendance(
			batch=self.batch.name,
			course=self.course.name,
			live_class_reference=s2,
			session_date="2026-12-21",
			records=[{"student": self.student.email, "attendance_status": "Absent"}],
		)
		self.cleanup_items.extend([("LMS Class Attendance", a1["name"]), ("LMS Class Attendance", a2["name"])])
		self.assertNotEqual(a1["name"], a2["name"])

		# Background job enqueue path
		frappe.set_user(self.principal.name)
		with patch("frappe.enqueue") as mock_enq:
			bg_res = create_and_generate_schedule(
				title="RLS BG Series",
				batch=self.batch.name,
				instructor=self.instructor.name,
				recurrence_type="Daily",
				start_date="2027-01-01",
				end_date="2027-01-03",
				start_time="11:00:00",
				end_time="12:00:00",
				use_background=1,
			)
			self.cleanup_items.append(("LMS Recurring Live Class Schedule", bg_res["schedule"]))
			self.assertTrue(bg_res["queued"])
			mock_enq.assert_called_once()
