# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime


class LabEnrollment(Document):
	def validate(self):
		if not self.enrolled_on:
			self.enrolled_on = now_datetime()
		existing = frappe.db.exists(
			"Lab Enrollment",
			{
				"programming_lab": self.programming_lab,
				"student": self.student,
				"name": ["!=", self.name],
			},
		)
		if existing:
			frappe.throw(_("Student {0} is already enrolled in Programming Lab {1}.").format(self.student, self.programming_lab))
