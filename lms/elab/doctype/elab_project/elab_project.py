# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import json
import frappe
from frappe import _
from frappe.model.document import Document

from lms.elab.permissions import can_access_ide_project


class ELabProject(Document):
	def validate(self):
		if not self.owner_user:
			self.owner_user = frappe.session.user
		if self.files_json:
			try:
				parsed = json.loads(self.files_json)
				if not isinstance(parsed, dict):
					frappe.throw(_("files_json must be a JSON object mapping filenames to contents."))
			except json.JSONDecodeError as exc:
				frappe.throw(_("Invalid JSON in files_json: {0}").format(str(exc)))


def has_permission(doc, ptype="read", user=None):
	return can_access_ide_project(doc, user=user)
