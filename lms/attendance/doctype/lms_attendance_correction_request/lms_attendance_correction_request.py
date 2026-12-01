# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class LMSAttendanceCorrectionRequest(Document):
	def validate(self):
		self.attendance_doctype = (
			"LMS Daily Attendance"
			if self.attendance_type == "Daily Attendance"
			else "LMS Class Attendance"
		)
		if not self.requested_by:
			self.requested_by = frappe.session.user
