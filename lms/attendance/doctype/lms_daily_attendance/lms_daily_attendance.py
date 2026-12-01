# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class LMSDailyAttendance(Document):
	def validate(self):
		self._validate_unique_batch_date()
		self._validate_records()
		self._compute_summary()

	def after_insert(self):
		if self.attendance_id != self.name:
			frappe.db.set_value(self.doctype, self.name, "attendance_id", self.name, update_modified=False)
			self.attendance_id = self.name

	def _validate_unique_batch_date(self):
		existing = frappe.db.exists(
			"LMS Daily Attendance",
			{
				"batch": self.batch,
				"attendance_date": self.attendance_date,
				"name": ["!=", self.name],
			},
		)
		if existing:
			frappe.throw(
				_("Daily attendance for batch {0} on {1} already exists ({2}).").format(
					self.batch, self.attendance_date, existing
				)
			)

	def _validate_records(self):
		seen = set()
		for row in self.records or []:
			if not row.student:
				frappe.throw(_("Student is required in every attendance row."))
			if row.student in seen:
				frappe.throw(
					_("Duplicate daily attendance entry for student {0} on {1}.").format(
						row.student, self.attendance_date
					)
				)
			seen.add(row.student)
			row.user = row.student
			if not row.marked_by:
				row.marked_by = frappe.session.user

	def _compute_summary(self):
		records = self.records or []
		self.total_students = len(records)
		self.present_count = sum(1 for r in records if r.status == "Present")
		self.absent_count = sum(1 for r in records if r.status == "Absent")
		self.late_count = sum(1 for r in records if r.status == "Late")
		self.excused_count = sum(1 for r in records if r.status == "Excused")
