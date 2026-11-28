# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class QuestionPaperAuditLog(Document):
	def before_save(self):
		if not self.is_new():
			frappe.throw(
				_("Audit log records are immutable and cannot be modified."),
				frappe.PermissionError,
			)

	def on_trash(self):
		if not getattr(self.flags, "ignore_audit_immutability", False):
			frappe.throw(
				_("Audit log records are immutable and cannot be deleted."),
				frappe.PermissionError,
			)
