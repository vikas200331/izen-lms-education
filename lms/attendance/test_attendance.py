# Copyright (c) 2026, Izensphere and Contributors
# See license.txt

from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.utils import add_days, now_datetime, nowdate

from lms.attendance.api import (
	get_correction_requests,
	get_daily_attendance_sheet,
	get_student_dashboard,
	get_supervisor_dashboard,
	review_correction_request,
	save_class_attendance,
	save_daily_attendance,
	submit_correction_request,
)
from lms.attendance.calculator import calculate_attendance_stats
from lms.attendance.live_class_sync import (
	sync_live_class_attendance,
	verify_class_attendance,
)
from lms.attendance.qr import (
	deactivate_qr_token,
	generate_qr_token,
	scan_qr_attendance,
)
from lms.attendance.reports import export_attendance_report, get_attendance_report
from lms.lms.test_helpers import BaseTestUtils


class TestAttendanceManagement(BaseTestUtils):
	"""Comprehensive tests for Izensphere LMS Attendance Management."""

	def setUp(self):
		frappe.set_user("Administrator")
		super().setUp()
		self._setup_course_flow()
		self._setup_batch_flow()
		self.outside_student = self._create_user("outside_att@example.com", "Outside", "Student", ["LMS Student"])
		self.supervisor = self._create_user("supervisor_att@example.com", "Supervisor", "User", ["Principal"])
		self.teacher = self._create_user("teacher_att@example.com", "Teacher", "User", ["Instructor"])
		# Assign teacher to self.batch
		batch_doc = frappe.get_doc("LMS Batch", self.batch.name)
		batch_doc.append("instructors", {"instructor": self.teacher.name})
		batch_doc.save(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	# --- 1. Daily Attendance ---

	def test_daily_attendance_bulk_duplicate_and_enrollment(self):
		frappe.set_user(self.teacher.name)
		att_date = add_days(nowdate(), -1)
		sheet = get_daily_attendance_sheet(self.batch.name, att_date, "2026-27")
		self.assertEqual(len(sheet["students"]), 2)

		saved = save_daily_attendance(
			batch=self.batch.name,
			attendance_date=att_date,
			academic_year="2026-27",
			records=[
				{"student": self.student1.email, "status": "Present"},
				{"student": self.student2.email, "status": "Absent"},
			],
		)
		self.cleanup_items.append(("LMS Daily Attendance", saved["name"]))
		self.assertEqual(saved["present_count"], 1)
		self.assertEqual(saved["absent_count"], 1)

		# Duplicate batch + date via direct DocType insert must fail
		dup = frappe.get_doc(
			{
				"doctype": "LMS Daily Attendance",
				"batch": self.batch.name,
				"attendance_date": att_date,
				"teacher": self.teacher.name,
				"records": [{"student": self.student1.email, "status": "Present"}],
			}
		)
		with self.assertRaises(frappe.ValidationError):
			dup.insert(ignore_permissions=True)

		# Non-enrolled student must be rejected
		with self.assertRaises(frappe.ValidationError):
			save_daily_attendance(
				batch=self.batch.name,
				attendance_date=add_days(nowdate(), -2),
				records=[{"student": self.outside_student.email, "status": "Present"}],
			)
		frappe.set_user("Administrator")

	# --- 2. Class Attendance & Recurring Occurrences & Calculation ---

	def test_class_attendance_recurring_and_calculation_rules(self):
		frappe.set_user(self.teacher.name)
		d1 = save_class_attendance(
			batch=self.batch.name,
			course=self.course.name,
			session_date=add_days(nowdate(), -3),
			records=[
				{"student": self.student1.email, "attendance_status": "Present"},
				{"student": self.student2.email, "attendance_status": "Late"},
			],
		)
		d2 = save_class_attendance(
			batch=self.batch.name,
			course=self.course.name,
			session_date=add_days(nowdate(), -2),
			records=[
				{"student": self.student1.email, "attendance_status": "Excused"},
				{"student": self.student2.email, "attendance_status": "Absent"},
			],
		)
		d3 = save_class_attendance(
			batch=self.batch.name,
			course=self.course.name,
			session_date=add_days(nowdate(), -1),
			status="Cancelled",
			records=[
				{"student": self.student1.email, "attendance_status": "Absent"},
			],
		)
		self.cleanup_items.extend(
			[
				("LMS Class Attendance", d1["name"]),
				("LMS Class Attendance", d2["name"]),
				("LMS Class Attendance", d3["name"]),
			]
		)

		# Cancelled session must NOT count as absence
		stats = calculate_attendance_stats(
			[
				{"status": "Present", "session_status": "Submitted"},
				{"status": "Excused", "session_status": "Submitted"},
				{"status": "Absent", "session_status": "Cancelled"},
			]
		)
		self.assertEqual(stats["cancelled"], 1)
		self.assertEqual(stats["eligible_sessions"], 2)
		self.assertEqual(stats["excused"], 1)
		self.assertEqual(stats["percentage"], 100.0)
		frappe.set_user("Administrator")

	# --- 3. QR Attendance Security ---

	def test_qr_attendance_lifecycle_and_security(self):
		frappe.set_user(self.teacher.name)
		ca = save_class_attendance(
			batch=self.batch.name,
			course=self.course.name,
			session_date=nowdate(),
			records=[],
		)
		self.cleanup_items.append(("LMS Class Attendance", ca["name"]))

		qr_info = generate_qr_token("Class Attendance", ca["name"])
		self.cleanup_items.append(("LMS Attendance QR Token", qr_info["token_name"]))
		raw_token = qr_info["raw_token"]

		# Stored hash must NOT equal raw token
		stored_hash = frappe.db.get_value(
			"LMS Attendance QR Token", qr_info["token_name"], "secure_token_hash"
		)
		self.assertNotEqual(stored_hash, raw_token)

		# Unauthenticated scan rejected
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			scan_qr_attendance(raw_token)

		# Non-enrolled student rejected
		frappe.set_user(self.outside_student.email)
		with self.assertRaises(frappe.PermissionError):
			scan_qr_attendance(raw_token)

		# Enrolled student succeeds
		frappe.set_user(self.student1.email)
		scan_res = scan_qr_attendance(raw_token)
		self.assertEqual(scan_res["status"], "Success")

		# Duplicate scan prevented
		with self.assertRaises(frappe.ValidationError):
			scan_qr_attendance(raw_token)

		# Invalid token rejected
		with self.assertRaises(frappe.ValidationError):
			scan_qr_attendance("invalid-random-token-xyz")

		# Expired token rejected
		frappe.set_user("Administrator")
		frappe.db.set_value(
			"LMS Attendance QR Token",
			qr_info["token_name"],
			"expires_at",
			now_datetime() - timedelta(minutes=5),
		)
		frappe.set_user(self.student2.email)
		with self.assertRaises(frappe.ValidationError):
			scan_qr_attendance(raw_token)

		# Deactivated token rejected
		frappe.set_user(self.teacher.name)
		qr2 = generate_qr_token("Class Attendance", ca["name"])
		self.cleanup_items.append(("LMS Attendance QR Token", qr2["token_name"]))
		deactivate_qr_token(qr2["token_name"])
		frappe.set_user(self.student2.email)
		with self.assertRaises(frappe.ValidationError):
			scan_qr_attendance(qr2["raw_token"])

		frappe.set_user("Administrator")

	# --- 4. Live Class Attendance Sync (Zoom multi-interval & Google Meet review) ---

	def test_live_class_sync_zoom_multi_interval_and_meet_review(self):
		zoom_settings = frappe.get_doc(
			{
				"doctype": "LMS Zoom Settings",
				"account_name": f"Test Zoom {frappe.generate_hash(length=5)}",
				"member": "Administrator",
				"account_id": "acc-id",
				"client_id": "cli-id",
				"client_secret": "cli-sec",
				"enabled": 1,
			}
		)
		zoom_settings.insert(ignore_permissions=True)
		self.cleanup_items.append(("LMS Zoom Settings", zoom_settings.name))

		# Zoom live class with multiple join/leave intervals
		zoom_lc = frappe.get_doc(
			{
				"doctype": "LMS Live Class",
				"title": f"Zoom Sync {frappe.generate_hash(length=5)}",
				"host": self.teacher.name,
				"date": nowdate(),
				"time": "10:00:00",
				"duration": 60,
				"timezone": "Asia/Kolkata",
				"batch_name": self.batch.name,
				"conferencing_provider": "Zoom",
				"uuid": "zoom-uuid-sync-1",
				"zoom_account": zoom_settings.name,
			}
		)
		with patch.object(zoom_lc, "create_calendar_event"):
			zoom_lc.insert(ignore_permissions=True)
		self.cleanup_items.append(("LMS Live Class", zoom_lc.name))

		frappe.set_user(self.teacher.name)
		# Student 1 joined twice (20 min + 25 min = 45 min = 75% >= 60% -> Present)
		with patch(
			"lms.attendance.live_class_sync.fetch_zoom_participants",
			return_value=[
				{
					"user_email": self.student1.email,
					"join_time": f"{nowdate()} 10:00:00",
					"leave_time": f"{nowdate()} 10:20:00",
					"duration": 1200,
				},
				{
					"user_email": self.student1.email,
					"join_time": f"{nowdate()} 10:30:00",
					"leave_time": f"{nowdate()} 10:55:00",
					"duration": 1500,
				},
			],
		):
			sync1 = sync_live_class_attendance(zoom_lc.name)
			self.cleanup_items.append(("LMS Class Attendance", sync1["class_attendance"]))
			self.assertTrue(sync1["provider_data_available"])
			self.assertEqual(sync1["present_count"], 1)

			# Retry sync is idempotent (same Class Attendance record, no duplicates)
			sync2 = sync_live_class_attendance(zoom_lc.name)
			self.assertEqual(sync2["class_attendance"], sync1["class_attendance"])

		verified = verify_class_attendance(sync1["class_attendance"])
		self.assertEqual(verified["status"], "Verified")

		# Google Meet with no participant data -> Pending Review (not fabricated!)
		meet_lc = frappe.get_doc(
			{
				"doctype": "LMS Live Class",
				"title": f"Meet Review {frappe.generate_hash(length=5)}",
				"host": self.teacher.name,
				"date": nowdate(),
				"time": "12:00:00",
				"duration": 60,
				"timezone": "Asia/Kolkata",
				"batch_name": self.batch.name,
				"conferencing_provider": "Google Meet",
			}
		)
		with patch.object(meet_lc, "create_calendar_event"):
			meet_lc.insert(ignore_permissions=True)
		self.cleanup_items.append(("LMS Live Class", meet_lc.name))

		meet_sync = sync_live_class_attendance(meet_lc.name)
		self.cleanup_items.append(("LMS Class Attendance", meet_sync["class_attendance"]))
		self.assertFalse(meet_sync["provider_data_available"])
		self.assertEqual(meet_sync["status"], "Pending Review")
		frappe.set_user("Administrator")

	# --- 5. Permissions, Correction Approval, Audit Log, Reports & Export ---

	def test_correction_workflow_permissions_and_reports(self):
		frappe.set_user(self.teacher.name)
		da = save_daily_attendance(
			batch=self.batch.name,
			attendance_date=add_days(nowdate(), -4),
			academic_year="2026-27",
			records=[
				{"student": self.student1.email, "status": "Absent"},
				{"student": self.student2.email, "status": "Present"},
			],
		)
		self.cleanup_items.append(("LMS Daily Attendance", da["name"]))

		# Student submits correction request
		frappe.set_user(self.student1.email)
		req = submit_correction_request(
			attendance_type="Daily Attendance",
			attendance_reference=da["name"],
			requested_status="Excused",
			correction_reason="Medical appointment",
		)
		self.cleanup_items.append(("LMS Attendance Correction Request", req["name"]))
		self.assertEqual(req["approval_status"], "Pending")

		# Student cannot approve their own request
		with self.assertRaises(frappe.PermissionError):
			review_correction_request(req["name"], "Approved")

		# Student cannot view supervisor dashboard or other students' reports
		with self.assertRaises(frappe.PermissionError):
			get_supervisor_dashboard()

		stu_dash = get_student_dashboard()
		self.assertEqual(stu_dash["student"], self.student1.email)
		for row in stu_dash["daily_history"]:
			self.assertEqual(row["student"], self.student1.email)

		# Supervisor approves correction request -> updates attendance + creates Audit Log
		frappe.set_user(self.supervisor.name)
		approved = review_correction_request(req["name"], "Approved", "Verified note")
		self.assertEqual(approved["approval_status"], "Approved")

		updated_da = frappe.get_doc("LMS Daily Attendance", da["name"])
		s1_rec = next(r for r in updated_da.records if r.student == self.student1.email)
		self.assertEqual(s1_rec.status, "Excused")

		audit_logs = frappe.get_all(
			"LMS Attendance Audit Log",
			filters={"approval_reference": req["name"]},
			pluck="name",
		)
		self.assertTrue(audit_logs)
		for log_name in audit_logs:
			self.cleanup_items.append(("LMS Attendance Audit Log", log_name))

		# Reports & Excel export
		rep = get_attendance_report("batch_wise", {"batch": self.batch.name})
		self.assertTrue(len(rep["rows"]) >= 1)

		export_attendance_report("batch_wise", {"batch": self.batch.name}, "xlsx")
		self.assertEqual(frappe.response["type"], "binary")
		self.assertTrue(frappe.response["filename"].endswith(".xlsx"))

		# Audit log immutability
		log_doc = frappe.get_doc("LMS Attendance Audit Log", audit_logs[0])
		log_doc.reason = "Tampered"
		with self.assertRaises(frappe.PermissionError):
			log_doc.save(ignore_permissions=True)

		frappe.set_user("Administrator")
