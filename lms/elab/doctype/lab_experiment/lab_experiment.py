# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class LabExperiment(Document):
	def validate(self):
		if (self.total_marks or 0) < 0:
			frappe.throw(_("Total Marks cannot be negative."))
		if (self.time_limit_seconds or 0) <= 0:
			self.time_limit_seconds = 5.0
		if (self.memory_limit_mb or 0) <= 0:
			self.memory_limit_mb = 256

		mode = self.evaluation_mode or "Combined"
		total = float(self.total_marks or 0)
		auto_m = float(self.automatic_marks or 0)
		man_m = float(self.manual_marks or 0)

		if mode == "Automatic":
			self.automatic_marks = total
			self.manual_marks = 0
		elif mode == "Manual":
			self.automatic_marks = 0
			self.manual_marks = total
		else:
			if auto_m < 0 or man_m < 0:
				frappe.throw(_("Automatic and Manual marks cannot be negative."))
			if abs((auto_m + man_m) - total) > 0.01:
				frappe.throw(
					_("For Combined evaluation, Automatic Marks ({0}) + Manual Marks ({1}) must equal Total Marks ({2}).").format(
						auto_m, man_m, total
					)
				)
