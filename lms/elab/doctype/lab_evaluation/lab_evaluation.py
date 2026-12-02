# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime


class LabEvaluation(Document):
	def validate(self):
		if not self.evaluated_at:
			self.evaluated_at = now_datetime()
		if (self.automatic_marks or 0) < 0 or (self.manual_marks or 0) < 0:
			frappe.throw(_("Marks cannot be negative."))
		self.final_marks = float(self.automatic_marks or 0) + float(self.manual_marks or 0)
