# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class LMSClassAttendance(Document):
	def validate(self):
		if not self.batch and not self.course:
			frappe.throw(_("Either Batch or Course is required for Class Attendance."))
		self._validate_unique_live_class()
		self._validate_records()
		self._compute_summary()

	def _validate_unique_live_class(self):
		if not self.live_class_reference:
			return
		existing = frappe.db.exists(
			"LMS Class Attendance",
			{
				"live_class_reference": self.live_class_reference,
				"name": ["!=", self.name],
			},
		)
		if existing:
			frappe.throw(
				_("Class attendance for Live Class {0} already exists ({1}).").format(
					self.live_class_reference, existing
				)
			)

	def _validate_records(self):
		seen = set()
		for row in self.records or []:
			if not row.student:
				frappe.throw(_("Student is required in every class attendance row."))
			if row.student in seen:
				frappe.throw(
					_("Duplicate class attendance entry for student {0}.").format(row.student)
				)
			seen.add(row.student)
			row.user = row.student

	def _compute_summary(self):
		records = self.records or []
		self.total_enrolled_students = len(records)
		self.present_count = sum(1 for r in records if r.attendance_status == "Present")
		self.absent_count = sum(1 for r in records if r.attendance_status == "Absent")
		self.late_count = sum(1 for r in records if r.attendance_status == "Late")
		self.excused_count = sum(1 for r in records if r.attendance_status == "Excused")
