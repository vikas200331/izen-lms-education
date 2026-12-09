import hashlib
import secrets
from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import add_to_date, get_datetime, now_datetime


DEFAULT_TICKET_TTL_SECONDS = 120
DEFAULT_SESSION_TTL_SECONDS = 3600


def hash_token(raw_token: str) -> str:
	"""Return a SHA-256 hex digest of a raw token."""
	return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_launch_ticket(
	user: str,
	course: str,
	batch: str | None = None,
	environment: str = "vscode",
	workspace: str | None = None,
	ttl_seconds: int = DEFAULT_TICKET_TTL_SECONDS,
) -> dict:
	"""Create a short-lived, single-use launch ticket stored as a SHA-256 hash."""
	raw_ticket = secrets.token_urlsafe(32)
	ticket_hash = hash_token(raw_ticket)
	now = now_datetime()
	expires_at = add_to_date(now, seconds=ttl_seconds, as_datetime=True)

	doc = frappe.get_doc(
		{
			"doctype": "IDE Launch Session",
			"user": user,
			"course": course,
			"batch": batch,
			"environment": environment,
			"workspace": workspace,
			"ticket_hash": ticket_hash,
			"status": "Pending",
			"issued_at": now,
			"expires_at": expires_at,
		}
	)
	doc.insert(ignore_permissions=True)

	return {
		"session_id": doc.name,
		"ticket": raw_ticket,
		"expires_at": expires_at.isoformat(),
	}


def redeem_launch_ticket(raw_ticket: str) -> dict:
	"""Redeem a single-use launch ticket, preventing replay and expiry."""
	if not raw_ticket or not isinstance(raw_ticket, str):
		frappe.throw(_("Invalid launch ticket."), frappe.PermissionError)

	ticket_hash = hash_token(raw_ticket.strip())
	session_name = frappe.db.get_value(
		"IDE Launch Session", {"ticket_hash": ticket_hash}, "name"
	)
	if not session_name:
		frappe.throw(_("Launch ticket not found or invalid."), frappe.PermissionError)

	doc = frappe.get_doc("IDE Launch Session", session_name)
	if doc.status != "Pending":
		frappe.throw(_("Launch ticket has already been used or revoked."), frappe.PermissionError)

	if get_datetime(doc.expires_at) < now_datetime():
		doc.db_set("status", "Expired", update_modified=False)
		frappe.throw(_("Launch ticket has expired."), frappe.PermissionError)

	raw_session_token = secrets.token_urlsafe(32)
	session_token_hash = hash_token(raw_session_token)
	session_expires_at = add_to_date(
		now_datetime(), seconds=DEFAULT_SESSION_TTL_SECONDS, as_datetime=True
	)

	doc.status = "Active"
	doc.redeemed_at = now_datetime()
	doc.session_token_hash = session_token_hash
	doc.session_expires_at = session_expires_at
	doc.save(ignore_permissions=True)

	return {
		"session_id": doc.name,
		"session_token": raw_session_token,
		"user": doc.user,
		"course": doc.course,
		"batch": doc.batch,
		"environment": doc.environment,
		"workspace": doc.workspace,
		"expires_at": session_expires_at.isoformat(),
	}
