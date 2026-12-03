# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import json
import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from lms.lms.ai.paper_audit import PRIVILEGED_PAPER_ROLES, record_paper_audit


class AIQuestionPaper(Document):
	def validate(self):
		self.validate_total_marks()
		self.validate_difficulty_distribution()
		self.validate_student_access()
		self.bump_version_if_modified()

	def bump_version_if_modified(self):
		if self.is_new():
			if not self.version:
				self.version = 1
			return
		prev = self.get_doc_before_save()
		if not prev:
			return
		watched = ("title", "paper_json", "instructions", "total_marks", "approval_status", "is_archived")
		if any(self.get(f) != prev.get(f) for f in watched) or len(self.sections or []) != len(prev.sections or []):
			self.version = cint(prev.version or self.version or 1) + 1

	def on_trash(self):
		if not getattr(self.flags, "audit_already_logged", False):
			record_paper_audit(
				"Deleted",
				paper=self,
				document_type="AI Question Paper",
				status="Success",
				details=f"Question paper {self.name} deleted.",
				commit=False,
			)

	def validate_total_marks(self):
		if not self.total_marks or cint(self.total_marks) <= 0:
			frappe.throw(_("Total Marks must be a positive number."))

		if self.sections:
			calculated_marks = sum(cint(sec.total_marks) for sec in self.sections)
			if calculated_marks != cint(self.total_marks):
				frappe.throw(
					_(
						"Total marks validation failed: Section marks sum to {0}, but paper total marks is set to {1}. Total marks must match exactly."
					).format(calculated_marks, self.total_marks),
					frappe.ValidationError,
				)

	def validate_difficulty_distribution(self):
		easy = cint(self.difficulty_easy_pct or 0)
		medium = cint(self.difficulty_medium_pct or 0)
		hard = cint(self.difficulty_hard_pct or 0)
		total_pct = easy + medium + hard
		if total_pct > 0 and total_pct != 100:
			frappe.throw(
				_("Difficulty distribution must sum to 100%. Currently: Easy ({0}%) + Medium ({1}%) + Hard ({2}%) = {3}%").format(
					easy, medium, hard, total_pct
				)
			)

	def validate_student_access(self):
		user = frappe.session.user
		if user and user != "Guest":
			roles = set(frappe.get_roles(user))
			if "LMS Student" in roles and not (roles & PRIVILEGED_PAPER_ROLES):
				if self.approval_status not in ("Principal Approved", "Published") or cint(self.is_archived):
					frappe.throw(_("Students can only access published and approved question papers."), frappe.PermissionError)


def get_permission_query_conditions(user=None):
	from lms.rbac import get_shared_docnames, is_admin, is_principal, sql_in_list

	user = user or frappe.session.user
	if not user or user == "Guest":
		return "1=0"
	if is_admin(user) or is_principal(user):
		return ""
	roles = set(frappe.get_roles(user))
	if not (roles & PRIVILEGED_PAPER_ROLES):
		return "1=0"
	esc_user = frappe.db.escape(user)
	clauses = [
		f"`tabAI Question Paper`.`owner` = {esc_user}",
		"`tabAI Question Paper`.`approval_status` IN ('Principal Approved', 'Published')",
	]
	shared = get_shared_docnames("AI Question Paper", user)
	if shared:
		clauses.append(f"`tabAI Question Paper`.`name` IN ({sql_in_list(shared)})")
	return "(" + " OR ".join(clauses) + ")"


def has_permission(doc, ptype="read", user=None):
	from lms.rbac import _doc_is_shared, is_admin, is_principal

	user = user or frappe.session.user
	if not user or user == "Guest":
		return False
	if is_admin(user) or is_principal(user):
		return True
	roles = set(frappe.get_roles(user))
	if not (roles & PRIVILEGED_PAPER_ROLES):
		return False
	if getattr(doc, "owner", None) == user:
		return True
	if _doc_is_shared("AI Question Paper", getattr(doc, "name", None), user, ptype=ptype):
		return True
	if ptype == "read" and getattr(doc, "approval_status", None) in ("Principal Approved", "Published"):
		return True
	return False
