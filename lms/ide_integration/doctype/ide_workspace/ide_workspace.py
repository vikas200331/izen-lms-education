import frappe
from frappe.model.document import Document


class IDEWorkspace(Document):
	def validate(self):
		if not self.workspace_key:
			batch_part = self.batch or "course-only"
			self.workspace_key = f"{self.user}::{self.course}::{batch_part}"
