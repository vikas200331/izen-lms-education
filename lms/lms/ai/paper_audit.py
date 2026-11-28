# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

"""Question Paper Security & Immutable Audit Trail Module."""

import frappe
from frappe import _
from frappe.utils import cint, getdate, now_datetime, today

PRIVILEGED_PAPER_ROLES = {
	"System Manager",
	"Administrator",
	"Principal",
	"Course Creator",
	"Instructor",
	"Moderator",
	"Batch Evaluator",
}

AUDIT_ADMIN_ROLES = {"System Manager", "Administrator", "Principal"}


def _get_client_ip() -> str:
	"""Best-effort retrieval of client IP when running inside an HTTP request."""
	try:
		ip = getattr(frappe.local, "request_ip", None)
		if ip:
			return str(ip)[:64]
		if getattr(frappe.local, "request", None):
			fwd = frappe.get_request_header("X-Forwarded-For")
			if fwd:
				return fwd.split(",")[0].strip()[:64]
			remote = getattr(frappe.local.request, "remote_addr", None)
			if remote:
				return str(remote)[:64]
	except Exception:
		pass
	return ""


def _resolve_user_role(user: str) -> str:
	if not user or user == "Guest":
		return "Guest"
	roles = [r for r in frappe.get_roles(user) if r not in ("All", "Desk User")]
	priority = ["System Manager", "Principal", "Moderator", "Course Creator", "Instructor", "Batch Evaluator", "LMS Student"]
	for p in priority:
		if p in roles:
			return p
	return roles[0] if roles else "User"


def record_paper_audit(
	action: str,
	*,
	paper=None,
	paper_name: str | None = None,
	paper_title: str | None = None,
	course: str | None = None,
	subject: str | None = None,
	examination_reference: str | None = None,
	document_type: str = "question_paper",
	document_version: int = 1,
	status: str = "Success",
	details: str = "",
	user: str | None = None,
	commit: bool = True,
) -> str | None:
	"""Persist an immutable audit log entry in Question Paper Audit Log."""
	actor = user or frappe.session.user or "Guest"
	if paper is not None and not isinstance(paper, str):
		paper_name = paper_name or getattr(paper, "name", None)
		paper_title = paper_title or getattr(paper, "title", None)
		course = course or getattr(paper, "course", None)
		subject = subject or getattr(paper, "subject", None)
		examination_reference = examination_reference or (
			f"{getattr(paper, 'examination_type', '')} ({getattr(paper, 'academic_year', '')})".strip(" ()")
		)
		document_version = cint(getattr(paper, "version", document_version)) or 1
	elif paper_name and frappe.db.exists("AI Question Paper", paper_name):
		meta = frappe.db.get_value(
			"AI Question Paper",
			paper_name,
			["title", "course", "subject", "examination_type", "academic_year", "version"],
			as_dict=True,
		)
		if meta:
			paper_title = paper_title or meta.title
			course = course or meta.course
			subject = subject or meta.subject
			examination_reference = examination_reference or (
				f"{meta.examination_type or ''} ({meta.academic_year or ''})".strip(" ()")
			)
			document_version = cint(meta.version or document_version) or 1

	try:
		log = frappe.new_doc("Question Paper Audit Log")
		log.update(
			{
				"user": actor,
				"user_role": _resolve_user_role(actor),
				"question_paper": paper_name or "",
				"question_paper_title": (paper_title or "")[:140],
				"course": course or "",
				"subject": subject or "",
				"examination_reference": (examination_reference or "")[:140],
				"action": action,
				"document_type": document_type or "question_paper",
				"document_version": cint(document_version) or 1,
				"timestamp": now_datetime(),
				"ip_address": _get_client_ip(),
				"status": status,
				"details": (details or "")[:1000],
			}
		)
		log.insert(ignore_permissions=True)
		if commit:
			frappe.db.commit()
		return log.name
	except Exception as exc:
		frappe.logger("ai_assessment").error(f"Failed to record Question Paper Audit Log: {exc}")
		return None


def is_answer_doc_type(doc_type: str | None) -> bool:
	dt = (doc_type or "").strip().lower()
	return dt in ("answer_key", "detailed_solutions", "solutions") or "answer" in dt or "solution" in dt


def authorize_paper_access(paper_or_name, *, doc_type: str = "question_paper", action: str = "Previewed"):
	"""Enforce server-side role-based access control on Question Papers & Answer Keys,
	and log any Unauthorized Access Attempted before raising.
	"""
	if isinstance(paper_or_name, str):
		if not frappe.db.exists("AI Question Paper", paper_or_name):
			frappe.throw(_("Question Paper {0} not found.").format(paper_or_name), frappe.DoesNotExistError)
		paper = frappe.get_doc("AI Question Paper", paper_or_name)
	else:
		paper = paper_or_name

	user = frappe.session.user or "Guest"
	if user == "Guest":
		record_paper_audit(
			"Unauthorized Access Attempted",
			paper=paper,
			document_type=doc_type,
			status="Failure",
			details=f"Unauthenticated Guest attempted {action} ({doc_type}).",
			user="Guest",
			commit=True,
		)
		frappe.throw(_("Authentication required to access question papers."), frappe.AuthenticationError)

	roles = set(frappe.get_roles(user))
	is_privileged = bool(roles & PRIVILEGED_PAPER_ROLES)
	if is_privileged:
		return paper

	# Non-privileged / Student checks
	if is_answer_doc_type(doc_type):
		record_paper_audit(
			"Unauthorized Access Attempted",
			paper=paper,
			document_type=doc_type,
			status="Failure",
			details=f"Unauthorized user attempted to access {doc_type} during {action}.",
			user=user,
			commit=True,
		)
		frappe.throw(
			_("Access Denied: You are not permitted to access Answer Keys or Detailed Solutions."),
			frappe.PermissionError,
		)

	if cint(getattr(paper, "is_archived", 0)) == 1 or paper.approval_status == "Archived":
		record_paper_audit(
			"Unauthorized Access Attempted",
			paper=paper,
			document_type=doc_type,
			status="Failure",
			details=f"Unauthorized attempt to access archived question paper during {action}.",
			user=user,
			commit=True,
		)
		frappe.throw(_("Access Denied: Archived question papers are restricted."), frappe.PermissionError)

	if paper.approval_status not in ("Principal Approved", "Published"):
		record_paper_audit(
			"Unauthorized Access Attempted",
			paper=paper,
			document_type=doc_type,
			status="Failure",
			details=f"Unauthorized access to unpublished paper (status={paper.approval_status}) during {action}.",
			user=user,
			commit=True,
		)
		frappe.throw(
			_("Access Denied: Only published and approved question papers are accessible."),
			frappe.PermissionError,
		)

	# Prevent premature student access before scheduled examination date
	if getattr(paper, "examination_date", None) and getdate(paper.examination_date) > getdate(today()):
		record_paper_audit(
			"Unauthorized Access Attempted",
			paper=paper,
			document_type=doc_type,
			status="Failure",
			details=f"Attempted access before examination release date ({paper.examination_date}).",
			user=user,
			commit=True,
		)
		frappe.throw(
			_("Access Denied: This examination paper is not yet released (scheduled for {0}).").format(
				paper.examination_date
			),
			frappe.PermissionError,
		)

	return paper


def get_audit_dashboard_data(
	from_date: str | None = None,
	to_date: str | None = None,
	user_filter: str | None = None,
	course_filter: str | None = None,
	examination_filter: str | None = None,
	action_filter: str | None = None,
	start: int = 0,
	page_length: int = 50,
) -> dict:
	"""Aggregate KPIs, user-wise downloads, date-wise activity, paper-wise history, and unauthorized attempts."""
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Authentication required."), frappe.AuthenticationError)
	roles = set(frappe.get_roles(user))
	if not (roles & AUDIT_ADMIN_ROLES or user == "Administrator"):
		frappe.throw(
			_("Access Denied: Only System Managers or Principals can view Question Paper Audit Dashboard."),
			frappe.PermissionError,
		)

	filters = {}
	if from_date and to_date:
		filters["timestamp"] = ["between", [f"{from_date} 00:00:00", f"{to_date} 23:59:59"]]
	elif from_date:
		filters["timestamp"] = [">=", f"{from_date} 00:00:00"]
	elif to_date:
		filters["timestamp"] = ["<=", f"{to_date} 23:59:59"]

	if user_filter:
		filters["user"] = ["like", f"%{user_filter}%"]
	if course_filter:
		filters["course"] = course_filter
	if examination_filter:
		filters["examination_reference"] = ["like", f"%{examination_filter}%"]
	if action_filter and action_filter != "All":
		filters["action"] = action_filter

	all_matching = frappe.get_all(
		"Question Paper Audit Log",
		filters=filters,
		fields=[
			"name",
			"user",
			"user_role",
			"question_paper",
			"question_paper_title",
			"course",
			"subject",
			"examination_reference",
			"action",
			"document_type",
			"document_version",
			"timestamp",
			"ip_address",
			"status",
			"details",
		],
		order_by="timestamp desc",
		limit=1000,
	)

	summary = {
		"total_events": len(all_matching),
		"total_generated": 0,
		"total_downloads": 0,
		"total_previews": 0,
		"total_regenerated": 0,
		"total_modified": 0,
		"total_deleted_archived": 0,
		"unauthorized_attempts": 0,
	}
	user_downloads = {}
	date_activity = {}
	paper_history = {}
	unauthorized_logs = []

	for row in all_matching:
		act = row.action
		if act == "Generated":
			summary["total_generated"] += 1
		elif act == "Downloaded":
			summary["total_downloads"] += 1
			u = row.user or "Unknown"
			if u not in user_downloads:
				user_downloads[u] = {"user": u, "user_role": row.user_role, "downloads": 0, "last_download": str(row.timestamp)}
			user_downloads[u]["downloads"] += 1
		elif act == "Previewed":
			summary["total_previews"] += 1
		elif act == "Regenerated":
			summary["total_regenerated"] += 1
		elif act == "Modified":
			summary["total_modified"] += 1
		elif act in ("Deleted", "Archived"):
			summary["total_deleted_archived"] += 1
		elif act == "Unauthorized Access Attempted" or row.status == "Failure":
			summary["unauthorized_attempts"] += 1
			unauthorized_logs.append(
				{
					"name": row.name,
					"user": row.user,
					"user_role": row.user_role,
					"question_paper": row.question_paper,
					"question_paper_title": row.question_paper_title,
					"action": row.action,
					"document_type": row.document_type,
					"timestamp": str(row.timestamp),
					"ip_address": row.ip_address,
					"details": row.details,
				}
			)

		# Date-wise aggregation
		d_str = str(row.timestamp)[:10]
		if d_str not in date_activity:
			date_activity[d_str] = {
				"date": d_str,
				"total": 0,
				"generated": 0,
				"downloads": 0,
				"previews": 0,
				"unauthorized": 0,
			}
		date_activity[d_str]["total"] += 1
		if act == "Generated":
			date_activity[d_str]["generated"] += 1
		elif act == "Downloaded":
			date_activity[d_str]["downloads"] += 1
		elif act == "Previewed":
			date_activity[d_str]["previews"] += 1
		elif act == "Unauthorized Access Attempted":
			date_activity[d_str]["unauthorized"] += 1

		# Question paper-wise history
		qp = row.question_paper or "(Unsaved/N/A)"
		if qp not in paper_history:
			paper_history[qp] = {
				"question_paper": qp,
				"question_paper_title": row.question_paper_title or qp,
				"course": row.course,
				"subject": row.subject,
				"latest_version": cint(row.document_version) or 1,
				"downloads": 0,
				"previews": 0,
				"unauthorized": 0,
				"last_accessed": str(row.timestamp),
			}
		if (cint(row.document_version) or 1) > paper_history[qp]["latest_version"]:
			paper_history[qp]["latest_version"] = cint(row.document_version) or 1
		if act == "Downloaded":
			paper_history[qp]["downloads"] += 1
		elif act == "Previewed":
			paper_history[qp]["previews"] += 1
		elif act == "Unauthorized Access Attempted":
			paper_history[qp]["unauthorized"] += 1

	total_count = frappe.db.count("Question Paper Audit Log", filters=filters)
	paginated_logs = [
		{
			"name": r.name,
			"user": r.user,
			"user_role": r.user_role,
			"question_paper": r.question_paper,
			"question_paper_title": r.question_paper_title,
			"course": r.course,
			"subject": r.subject,
			"examination_reference": r.examination_reference,
			"action": r.action,
			"document_type": r.document_type,
			"document_version": r.document_version,
			"timestamp": str(r.timestamp),
			"ip_address": r.ip_address,
			"status": r.status,
			"details": r.details,
		}
		for r in all_matching[cint(start) : cint(start) + (cint(page_length) or 50)]
	]

	return {
		"summary": summary,
		"user_download_history": sorted(user_downloads.values(), key=lambda x: x["downloads"], reverse=True),
		"date_activity": sorted(date_activity.values(), key=lambda x: x["date"], reverse=True),
		"paper_access_history": list(paper_history.values()),
		"unauthorized_logs": unauthorized_logs[:50],
		"logs": paginated_logs,
		"total_count": total_count,
	}
