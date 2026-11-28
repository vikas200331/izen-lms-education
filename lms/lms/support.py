# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

"""Institution Support & iZensphere Technical Support Ticketing Backend."""

import json
import frappe
from frappe import _
from frappe.utils import cint, now_datetime

from lms.lms.doctype.lms_support_ticket.lms_support_ticket import (
	can_user_view_internal_notes,
	can_user_view_ticket,
	get_support_role_profile,
)

INSTITUTION_ISSUE_TYPES = [
	"Student Query",
	"Teacher Query",
	"Course Issue",
	"Examination Issue",
	"Institution Admin Query",
]

TECHNICAL_ISSUE_TYPES = [
	"Technical Error",
	"AI Provider Issue",
	"Application Bug",
	"Login & Authentication",
	"Server & Deployment",
	"Integration Issue",
]


def _resolve_default_assignee(support_category: str) -> tuple[str | None, str]:
	"""Automatically route tickets to Institution Admin or iZensphere Technical Support."""
	if support_category == "iZensphere Technical Support":
		team = "iZensphere Technical Support"
		configured = frappe.db.get_single_value("LMS Settings", "izensphere_support_assignee")
		if configured and frappe.db.exists("User", configured):
			return configured, team
		# Fallback to user with iZensphere Support role, then Administrator
		tech_users = frappe.get_all(
			"Has Role",
			filters={"role": "iZensphere Support", "parenttype": "User"},
			pluck="parent",
			limit=5,
		)
		for u in tech_users:
			if u != "Guest" and frappe.db.get_value("User", u, "enabled"):
				return u, team
		return "Administrator", team

	# Institution Support
	team = "Institution Administration"
	configured = frappe.db.get_single_value("LMS Settings", "institution_support_assignee")
	if configured and frappe.db.exists("User", configured):
		return configured, team

	for role_name in ("Principal", "Moderator"):
		inst_users = frappe.get_all(
			"Has Role",
			filters={"role": role_name, "parenttype": "User"},
			pluck="parent",
			limit=10,
		)
		for u in inst_users:
			if u not in ("Guest", "Administrator") and frappe.db.get_value("User", u, "enabled"):
				return u, team

	return "Administrator", team


def _send_ticket_notification(
	ticket,
	recipients: list[str],
	subject: str,
	message: str,
	email_recipients: list[str] | None = None,
):
	"""Send in-app Notification Log + best-effort email notification."""
	unique_users = [u for u in dict.fromkeys(recipients) if u and u != "Guest" and frappe.db.exists("User", u)]
	for u in unique_users:
		try:
			notif = frappe.new_doc("Notification Log")
			notif.for_user = u
			notif.from_user = frappe.session.user
			notif.subject = subject[:140]
			notif.email_content = message
			notif.type = "Alert"
			notif.document_type = "LMS Support Ticket"
			notif.document_name = ticket.name
			notif.insert(ignore_permissions=True)
		except Exception as exc:
			frappe.logger("lms.support").warning(f"Notification Log insert failed: {exc}")

	# Best-effort email send (non-blocking if outgoing email server is not configured)
	all_emails = list(dict.fromkeys([e for e in (email_recipients or []) + unique_users if e and "@" in e]))
	if all_emails:
		try:
			frappe.sendmail(
				recipients=all_emails,
				subject=subject,
				message=message,
				reference_doctype="LMS Support Ticket",
				reference_name=ticket.name,
				delayed=True,
			)
		except Exception:
			pass


def _serialize_ticket(doc, include_internal: bool = False) -> dict:
	comments = []
	for c in doc.comments or []:
		if cint(c.is_internal) and not include_internal:
			continue
		comments.append(
			{
				"name": c.name,
				"comment_by": c.comment_by,
				"comment_by_name": c.comment_by_name or c.comment_by,
				"comment_text": c.comment_text,
				"is_internal": cint(c.is_internal),
				"attachment": c.attachment,
				"comment_timestamp": str(c.comment_timestamp or ""),
			}
		)

	history = []
	if include_internal or not get_support_role_profile()["is_student_only"]:
		for h in doc.assignment_history or []:
			history.append(
				{
					"name": h.name,
					"assigned_from": h.assigned_from,
					"assigned_to": h.assigned_to,
					"assigned_team": h.assigned_team,
					"assigned_by": h.assigned_by,
					"assigned_on": str(h.assigned_on or ""),
					"remarks": h.remarks,
				}
			)

	return {
		"name": doc.name,
		"ticket_number": doc.ticket_number or doc.name,
		"subject": doc.subject,
		"support_category": doc.support_category,
		"issue_type": doc.issue_type,
		"priority": doc.priority,
		"status": doc.status,
		"course": doc.course,
		"description": doc.description,
		"attachment": doc.attachment,
		"raised_by": doc.raised_by,
		"raised_by_role": doc.raised_by_role,
		"assigned_team": doc.assigned_team,
		"assigned_to": doc.assigned_to,
		"is_escalated": cint(doc.is_escalated),
		"escalated_by": doc.escalated_by,
		"escalated_on": str(doc.escalated_on or ""),
		"resolved_on": str(doc.resolved_on or ""),
		"closed_on": str(doc.closed_on or ""),
		"creation": str(doc.creation),
		"modified": str(doc.modified),
		"comments": comments,
		"assignment_history": history,
		"can_view_internal": include_internal,
	}


@frappe.whitelist()
def api_create_support_ticket(
	subject: str,
	description: str,
	support_category: str = "Institution Support",
	issue_type: str | None = None,
	priority: str = "Medium",
	course: str | None = None,
	attachment: str | None = None,
) -> dict:
	"""Create a new support ticket from the Contact / Support form and auto-route it by category."""
	profile = get_support_role_profile()
	if profile["is_guest"]:
		frappe.throw(_("Please log in to submit a support ticket."), frappe.AuthenticationError)

	if not subject or not str(subject).strip():
		frappe.throw(_("Subject is required."), frappe.ValidationError)
	if not description or not str(description).strip():
		frappe.throw(_("Description is required."), frappe.ValidationError)

	cat = (support_category or "Institution Support").strip()
	if cat not in ("Institution Support", "iZensphere Technical Support"):
		frappe.throw(_("Invalid support category: {0}").format(cat), frappe.ValidationError)

	if not issue_type:
		issue_type = "Student Query" if cat == "Institution Support" else "Technical Error"

	assignee, team = _resolve_default_assignee(cat)
	user = profile["user"]
	roles = [r for r in profile.get("roles", []) if r not in ("All", "Desk User")]
	primary_role = roles[0] if roles else "LMS Student"

	doc = frappe.new_doc("LMS Support Ticket")
	doc.subject = str(subject).strip()
	doc.support_category = cat
	doc.issue_type = issue_type
	doc.priority = priority if priority in ("Low", "Medium", "High", "Urgent") else "Medium"
	doc.status = "Open"
	doc.course = course if (course and frappe.db.exists("LMS Course", course)) else None
	doc.description = str(description).strip()
	doc.attachment = attachment or None
	doc.raised_by = user
	doc.raised_by_role = primary_role
	doc.assigned_team = team
	doc.assigned_to = assignee

	doc.append(
		"assignment_history",
		{
			"assigned_from": "",
			"assigned_to": assignee,
			"assigned_team": team,
			"assigned_by": user,
			"assigned_on": now_datetime(),
			"remarks": f"Auto-routed via {cat} ({issue_type}).",
		},
	)
	doc.insert(ignore_permissions=True)
	frappe.db.commit()

	extra_email = (
		frappe.db.get_single_value("LMS Settings", "izensphere_support_email")
		if cat == "iZensphere Technical Support"
		else frappe.db.get_single_value("LMS Settings", "institution_support_email")
	) or frappe.db.get_single_value("LMS Settings", "contact_us_email")

	_send_ticket_notification(
		doc,
		recipients=[assignee, user] if assignee else [user],
		subject=f"[{doc.name}] New {cat} Ticket: {doc.subject}",
		message=f"Ticket {doc.name} ({issue_type}, Priority: {doc.priority}) created by {user}.",
		email_recipients=[extra_email] if extra_email else [],
	)
	frappe.db.commit()

	return {
		"status": "success",
		"name": doc.name,
		"ticket_number": doc.name,
		"support_category": doc.support_category,
		"assigned_team": doc.assigned_team,
		"assigned_to": doc.assigned_to,
		"ticket_status": doc.status,
	}


@frappe.whitelist()
def api_list_support_tickets(
	scope: str = "all",
	support_category: str | None = None,
	status: str | None = None,
	search_query: str | None = None,
) -> dict:
	"""List support tickets filtered strictly by caller role and requested queue scope."""
	profile = get_support_role_profile()
	if profile["is_guest"]:
		frappe.throw(_("Authentication required."), frappe.AuthenticationError)

	user = profile["user"]
	filters = {}
	if support_category and support_category != "All":
		filters["support_category"] = support_category
	if status and status != "All":
		filters["status"] = status

	or_filters = []
	if search_query:
		or_filters.append(["subject", "like", f"%{search_query}%"])
		or_filters.append(["ticket_number", "like", f"%{search_query}%"])

	candidates = frappe.get_all(
		"LMS Support Ticket",
		filters=filters,
		or_filters=or_filters if or_filters else None,
		fields=[
			"name",
			"ticket_number",
			"subject",
			"support_category",
			"issue_type",
			"priority",
			"status",
			"course",
			"raised_by",
			"raised_by_role",
			"assigned_team",
			"assigned_to",
			"is_escalated",
			"creation",
			"modified",
		],
		order_by="modified desc",
		limit=200,
	)

	visible = []
	for row in candidates:
		if not can_user_view_ticket(row, user=user):
			continue
		if scope == "mine" and row.raised_by != user:
			continue
		if scope == "institution" and row.support_category != "Institution Support":
			continue
		if scope == "technical" and not (
			row.support_category == "iZensphere Technical Support"
			or row.assigned_team == "iZensphere Technical Support"
			or cint(row.is_escalated) == 1
		):
			continue
		visible.append(
			{
				"name": row.name,
				"ticket_number": row.ticket_number or row.name,
				"subject": row.subject,
				"support_category": row.support_category,
				"issue_type": row.issue_type,
				"priority": row.priority,
				"status": row.status,
				"course": row.course,
				"raised_by": row.raised_by,
				"raised_by_role": row.raised_by_role,
				"assigned_team": row.assigned_team,
				"assigned_to": row.assigned_to,
				"is_escalated": cint(row.is_escalated),
				"creation": str(row.creation),
				"modified": str(row.modified),
			}
		)

	return {
		"tickets": visible,
		"total": len(visible),
		"role_flags": {
			"is_student_only": profile["is_student_only"],
			"is_teacher": profile["is_teacher"],
			"is_institution_admin": profile["is_institution_admin"],
			"is_tech_support": profile["is_tech_support"],
			"is_system_manager": profile["is_system_manager"],
		},
	}


@frappe.whitelist()
def api_get_support_ticket(ticket_name: str) -> dict:
	"""Fetch full ticket details, stripping internal technical comments from unauthorized users."""
	profile = get_support_role_profile()
	if profile["is_guest"]:
		frappe.throw(_("Authentication required."), frappe.AuthenticationError)

	if not frappe.db.exists("LMS Support Ticket", ticket_name):
		frappe.throw(_("Support ticket {0} not found.").format(ticket_name), frappe.DoesNotExistError)

	doc = frappe.get_doc("LMS Support Ticket", ticket_name)
	if not can_user_view_ticket(doc, user=profile["user"]):
		frappe.throw(_("Access Denied: You do not have permission to view this support ticket."), frappe.PermissionError)

	include_internal = can_user_view_internal_notes(doc, user=profile["user"])
	return _serialize_ticket(doc, include_internal=include_internal)


@frappe.whitelist()
def api_add_ticket_comment(
	ticket_name: str,
	comment_text: str,
	is_internal: bool | str = False,
	attachment: str | None = None,
) -> dict:
	"""Add a comment (with optional attachment) to a support ticket."""
	profile = get_support_role_profile()
	if profile["is_guest"]:
		frappe.throw(_("Authentication required."), frappe.AuthenticationError)
	if not frappe.db.exists("LMS Support Ticket", ticket_name):
		frappe.throw(_("Support ticket {0} not found.").format(ticket_name), frappe.DoesNotExistError)

	doc = frappe.get_doc("LMS Support Ticket", ticket_name)
	user = profile["user"]
	if not can_user_view_ticket(doc, user=user):
		frappe.throw(_("Access Denied: You cannot comment on this ticket."), frappe.PermissionError)

	internal_flag = 1 if str(is_internal).lower() in ("1", "true", "yes") else 0
	if internal_flag and not can_user_view_internal_notes(doc, user=user):
		frappe.throw(_("Access Denied: Only authorized support personnel can post internal technical notes."), frappe.PermissionError)

	if not comment_text or not str(comment_text).strip():
		frappe.throw(_("Comment text cannot be empty."), frappe.ValidationError)

	full_name = frappe.db.get_value("User", user, "full_name") or user
	doc.append(
		"comments",
		{
			"comment_by": user,
			"comment_by_name": full_name,
			"comment_text": str(comment_text).strip(),
			"is_internal": internal_flag,
			"attachment": attachment or None,
			"comment_timestamp": now_datetime(),
		},
	)
	doc.save(ignore_permissions=True)

	# Notify relevant participants (never notify student/external users about internal notes!)
	recipients = []
	if internal_flag:
		if doc.assigned_to and can_user_view_internal_notes(doc, user=doc.assigned_to):
			recipients.append(doc.assigned_to)
	else:
		if doc.raised_by and doc.raised_by != user:
			recipients.append(doc.raised_by)
		if doc.assigned_to and doc.assigned_to != user:
			recipients.append(doc.assigned_to)

	if recipients:
		_send_ticket_notification(
			doc,
			recipients=recipients,
			subject=f"[{doc.name}] New comment on: {doc.subject}",
			message=f"{full_name} added a {'internal note' if internal_flag else 'reply'} on ticket {doc.name}.",
		)
	frappe.db.commit()

	include_internal = can_user_view_internal_notes(doc, user=user)
	return _serialize_ticket(doc, include_internal=include_internal)


@frappe.whitelist()
def api_update_support_ticket(
	ticket_name: str,
	status: str | None = None,
	assigned_to: str | None = None,
	escalate_to_technical: bool | str = False,
	remarks: str = "",
) -> dict:
	"""Update ticket status, assignment, or escalate an institution ticket to iZensphere Technical Support."""
	profile = get_support_role_profile()
	if profile["is_guest"]:
		frappe.throw(_("Authentication required."), frappe.AuthenticationError)
	if profile["is_student_only"]:
		frappe.throw(_("Access Denied: Students cannot modify ticket status or assignment."), frappe.PermissionError)
	if not frappe.db.exists("LMS Support Ticket", ticket_name):
		frappe.throw(_("Support ticket {0} not found.").format(ticket_name), frappe.DoesNotExistError)

	doc = frappe.get_doc("LMS Support Ticket", ticket_name)
	user = profile["user"]
	if not can_user_view_ticket(doc, user=user):
		frappe.throw(_("Access Denied: You cannot manage this ticket."), frappe.PermissionError)

	if status:
		if status not in ("Open", "In Progress", "Resolved", "Closed"):
			frappe.throw(_("Invalid ticket status: {0}").format(status), frappe.ValidationError)
		doc.status = status

	do_escalate = str(escalate_to_technical).lower() in ("1", "true", "yes")
	if do_escalate:
		prev_assignee = doc.assigned_to
		tech_assignee, tech_team = _resolve_default_assignee("iZensphere Technical Support")
		doc.is_escalated = 1
		doc.escalated_by = user
		doc.escalated_on = now_datetime()
		doc.assigned_team = tech_team
		doc.assigned_to = assigned_to if (assigned_to and frappe.db.exists("User", assigned_to)) else tech_assignee
		doc.append(
			"assignment_history",
			{
				"assigned_from": prev_assignee or "",
				"assigned_to": doc.assigned_to,
				"assigned_team": tech_team,
				"assigned_by": user,
				"assigned_on": now_datetime(),
				"remarks": remarks or "Escalated to iZensphere Technical Support.",
			},
		)
	elif assigned_to and assigned_to != doc.assigned_to:
		if not frappe.db.exists("User", assigned_to):
			frappe.throw(_("Assignee user {0} does not exist.").format(assigned_to), frappe.DoesNotExistError)
		prev_assignee = doc.assigned_to
		doc.assigned_to = assigned_to
		doc.append(
			"assignment_history",
			{
				"assigned_from": prev_assignee or "",
				"assigned_to": assigned_to,
				"assigned_team": doc.assigned_team,
				"assigned_by": user,
				"assigned_on": now_datetime(),
				"remarks": remarks or f"Reassigned to {assigned_to}.",
			},
		)

	doc.save(ignore_permissions=True)

	notify_targets = [doc.raised_by, doc.assigned_to]
	_send_ticket_notification(
		doc,
		recipients=[u for u in notify_targets if u and u != user],
		subject=f"[{doc.name}] Ticket Updated ({doc.status}): {doc.subject}",
		message=f"Ticket {doc.name} updated by {user}. Status: {doc.status}. Assigned to: {doc.assigned_to or doc.assigned_team}.",
	)
	frappe.db.commit()

	include_internal = can_user_view_internal_notes(doc, user=user)
	return _serialize_ticket(doc, include_internal=include_internal)
