import os
import frappe
from frappe import _
from frappe.utils import now_datetime

from lms.elab.feature_access import resolve_course_batch_lab_access


def get_or_create_workspace(
	user: str,
	course: str,
	batch: str | None = None,
	environment: str = "vscode",
	language: str | None = None,
) -> dict:
	"""Provision or retrieve an individual workspace for a user, course, and optional batch."""
	access = resolve_course_batch_lab_access(course=course, batch=batch, user=user)
	if not access.get("enable_ide"):
		frappe.throw(
			_("IDE Workspace is not enabled for this course/batch."),
			frappe.PermissionError,
		)

	batch_part = batch or "course-only"
	workspace_key = f"{user}::{course}::{batch_part}"

	existing_name = frappe.db.get_value(
		"IDE Workspace", {"workspace_key": workspace_key}, "name"
	)
	if existing_name:
		doc = frappe.get_doc("IDE Workspace", existing_name)
		if doc.status == "Suspended":
			frappe.throw(_("This workspace is currently suspended."), frappe.PermissionError)
		return doc.as_dict()

	base_dir = os.path.join(
		frappe.get_site_path("private", "files", "ide_workspaces"),
		frappe.scrub(user),
		frappe.scrub(course),
		frappe.scrub(batch_part),
	)
	os.makedirs(base_dir, exist_ok=True)

	doc = frappe.get_doc(
		{
			"doctype": "IDE Workspace",
			"user": user,
			"course": course,
			"batch": batch,
			"environment": environment,
			"language": language or (access.get("allowed_languages") or ["python"])[0],
			"status": "Active",
			"workspace_key": workspace_key,
			"repo_path": base_dir,
			"last_synced_at": now_datetime(),
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.as_dict()


def log_ide_audit(
	operation: str,
	result: str = "Success",
	user: str | None = None,
	course: str | None = None,
	batch: str | None = None,
	workspace: str | None = None,
	environment: str | None = None,
	details: str | None = None,
) -> None:
	"""Record an IDE audit log entry without storing secrets."""
	frappe.get_doc(
		{
			"doctype": "IDE Audit Log",
			"user": user or frappe.session.user,
			"course": course,
			"batch": batch,
			"workspace": workspace,
			"environment": environment,
			"operation": operation,
			"result": result,
			"details": (details or "")[:500],
			"timestamp": now_datetime(),
		}
	).insert(ignore_permissions=True)
