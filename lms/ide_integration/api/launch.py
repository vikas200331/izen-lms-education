import frappe
from frappe import _

from lms.elab.feature_access import resolve_course_batch_lab_access
from lms.ide_integration.services.workspace_service import (
	get_or_create_workspace,
	log_ide_audit,
)
from lms.ide_integration.utils.token_manager import (
	generate_launch_ticket,
	redeem_launch_ticket,
)


@frappe.whitelist()
def create_launch_ticket(
	course: str,
	batch: str | None = None,
	environment: str = "vscode",
) -> dict:
	"""Validate access and issue a short-lived, single-use launch ticket."""
	user = frappe.session.user
	if user == "Guest":
		frappe.throw(_("Authentication required."), frappe.PermissionError)

	access = resolve_course_batch_lab_access(course=course, batch=batch, user=user)
	if not access.get("enable_ide"):
		log_ide_audit(
			operation="create_launch_ticket",
			result="Denied",
			user=user,
			course=course,
			batch=batch,
			environment=environment,
			details="IDE Workspace disabled for course/batch",
		)
		frappe.throw(
			_("IDE Workspace is not enabled for this course/batch."),
			frappe.PermissionError,
		)

	workspace = get_or_create_workspace(
		user=user, course=course, batch=batch, environment=environment
	)
	ticket_info = generate_launch_ticket(
		user=user,
		course=course,
		batch=batch,
		environment=environment,
		workspace=workspace["name"],
	)
	log_ide_audit(
		operation="create_launch_ticket",
		result="Success",
		user=user,
		course=course,
		batch=batch,
		workspace=workspace["name"],
		environment=environment,
	)
	return {
		**ticket_info,
		"workspace": workspace["name"],
		"environment": environment,
	}


@frappe.whitelist(allow_guest=True)
def redeem_ticket(ticket: str) -> dict:
	"""Redeem a single-use launch ticket for an IDE session token."""
	session = redeem_launch_ticket(ticket)
	log_ide_audit(
		operation="redeem_ticket",
		result="Success",
		user=session["user"],
		course=session["course"],
		batch=session["batch"],
		workspace=session["workspace"],
		environment=session["environment"],
	)
	return session


@frappe.whitelist()
def get_available_ides(course: str, batch: str | None = None) -> dict:
	"""Return available IDE environments for the current user in a course/batch."""
	user = frappe.session.user
	if user == "Guest":
		frappe.throw(_("Authentication required."), frappe.PermissionError)

	access = resolve_course_batch_lab_access(course=course, batch=batch, user=user)
	if not access.get("enable_ide"):
		return {"enabled": False, "ides": []}

	raw_envs = frappe.db.get_value("LMS Course", course, "allowed_ide_environments") or "vscode"
	ides = [e.strip().lower() for e in raw_envs.split(",") if e.strip()]
	return {"enabled": True, "ides": ides}


@frappe.whitelist()
def create_ide_launch_ticket(
	course: str,
	batch: str | None = None,
	environment: str = "vscode",
) -> dict:
	"""Alias for create_launch_ticket."""
	return create_launch_ticket(course=course, batch=batch, environment=environment)


@frappe.whitelist(allow_guest=True)
def validate_ide_launch_ticket(ticket: str) -> dict:
	"""Validate and redeem a single-use launch ticket."""
	return redeem_ticket(ticket=ticket)


@frappe.whitelist()
def get_assigned_workspace(course: str, batch: str | None = None) -> dict:
	"""Resolve the current user's assigned workspace for a course/batch."""
	user = frappe.session.user
	if user == "Guest":
		frappe.throw(_("Authentication required."), frappe.PermissionError)
	return get_or_create_workspace(user=user, course=course, batch=batch)


@frappe.whitelist(allow_guest=True)
def report_ide_connection_status(
	session_id: str,
	status: str = "Connected",
	details: str | None = None,
) -> dict:
	"""Record IDE connection status from the local connector."""
	if not frappe.db.exists("IDE Launch Session", session_id):
		frappe.throw(_("Launch session not found."), frappe.PermissionError)
	doc = frappe.get_doc("IDE Launch Session", session_id)
	if doc.status in ("Expired", "Revoked"):
		frappe.throw(_("Launch session is no longer active."), frappe.PermissionError)
	log_ide_audit(
		operation="report_ide_connection_status",
		result="Success" if status == "Connected" else "Error",
		user=doc.user,
		course=doc.course,
		batch=doc.batch,
		workspace=doc.workspace,
		environment=doc.environment,
		details=f"{status}: {details or ''}".strip(),
	)
	return {"session_id": session_id, "status": status}


@frappe.whitelist()
def revoke_ide_session(session_id: str) -> dict:
	"""Revoke an active IDE launch session."""
	user = frappe.session.user
	if user == "Guest":
		frappe.throw(_("Authentication required."), frappe.PermissionError)
	doc = frappe.get_doc("IDE Launch Session", session_id)
	roles = set(frappe.get_roles(user))
	if doc.user != user and not (roles & {"System Manager", "Administrator"}):
		frappe.throw(_("Not authorized to revoke this session."), frappe.PermissionError)
	doc.db_set("status", "Revoked", update_modified=False)
	log_ide_audit(
		operation="revoke_ide_session",
		result="Success",
		user=user,
		course=doc.course,
		batch=doc.batch,
		workspace=doc.workspace,
		environment=doc.environment,
	)
	return {"session_id": session_id, "status": "Revoked"}
