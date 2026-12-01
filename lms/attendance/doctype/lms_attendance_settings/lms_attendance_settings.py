# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class LMSAttendanceSettings(Document):
	def validate(self):
		if self.minimum_attendance_percentage is not None and not (0 <= self.minimum_attendance_percentage <= 100):
			frappe.throw(_("Minimum Attendance Percentage must be between 0 and 100."))
		if self.minimum_live_class_attendance_percentage is not None and not (
			0 <= self.minimum_live_class_attendance_percentage <= 100
		):
			frappe.throw(_("Minimum Live Class Attendance Percentage must be between 0 and 100."))
		if self.late_weight_percentage is not None and not (0 <= self.late_weight_percentage <= 100):
			frappe.throw(_("Late Weight Percentage must be between 0 and 100."))
		if self.qr_token_validity is not None and self.qr_token_validity < 15:
			frappe.throw(_("QR Token Validity must be at least 15 seconds."))
		if self.qr_attendance_window is not None and self.qr_attendance_window < 0:
			frappe.throw(_("QR Attendance Window cannot be negative."))
