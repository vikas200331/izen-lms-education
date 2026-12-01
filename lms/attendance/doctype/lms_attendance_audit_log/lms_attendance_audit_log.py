# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class LMSAttendanceAuditLog(Document):
	def before_save(self):
		if not self.is_new():
			frappe.throw(_("Attendance Audit Log records are immutable and cannot be modified."), frappe.PermissionError)

	def on_trash(self):
		if frappe.session.user != "Administrator":
			frappe.throw(_("Attendance Audit Log records cannot be deleted."), frappe.PermissionError)
