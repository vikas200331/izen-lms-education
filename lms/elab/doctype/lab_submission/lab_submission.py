# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime


class LabSubmission(Document):
	def validate(self):
		if not self.submitted_at:
			self.submitted_at = now_datetime()

		if (self.automatic_marks or 0) < 0 or (self.manual_marks or 0) < 0:
			frappe.throw(_("Marks cannot be negative."))

		self.final_marks = float(self.automatic_marks or 0) + float(self.manual_marks or 0)

		if self.max_marks and self.final_marks > float(self.max_marks) + 0.01:
			frappe.throw(
				_("Final marks ({0}) cannot exceed maximum marks ({1}).").format(
					self.final_marks, self.max_marks
				)
			)

		# Prevent students from tampering with evaluation fields if updating an existing doc directly
		if (
			not self.is_new()
			and not self.flags.ignore_permissions
			and not frappe.flags.get("in_elab_evaluation")
			and frappe.session.user == self.student
		):
			roles = set(frappe.get_roles(frappe.session.user))
			if not (roles & {"System Manager", "Moderator", "Instructor", "Course Creator", "Batch Evaluator", "Principal"}):
				prev = self.get_doc_before_save()
				if prev and (
					prev.published != self.published
					or float(prev.manual_marks or 0) != float(self.manual_marks or 0)
					or float(prev.final_marks or 0) != float(self.final_marks or 0)
					or prev.evaluation_status != self.evaluation_status
				):
					frappe.throw(_("Students are not permitted to modify evaluation marks or status."), frappe.PermissionError)
