# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import json
import frappe
from frappe import _
from frappe.utils import cint, now_datetime

from lms.elab.execution.execution_service import execute_program
from lms.elab.permissions import (
	can_access_ide_project,
	can_access_ide_workspace,
	get_ide_role_capabilities,
	require_authenticated,
)

IDE_LANGUAGES = {
	"Python": {
		"label": "Python 3",
		"monaco_lang": "python",
		"entry_file": "main.py",
		"template": 'def main():\n    print("Hello from Izensphere IDE!")\n\nif __name__ == "__main__":\n    main()\n',
	},
	"Java": {
		"label": "Java",
		"monaco_lang": "java",
		"entry_file": "Main.java",
		"template": 'public class Main {\n    public static void main(String[] args) {\n        System.out.println("Hello from Izensphere IDE!");\n    }\n}\n',
	},
	"C": {
		"label": "C (GCC)",
		"monaco_lang": "c",
		"entry_file": "main.c",
		"template": '#include <stdio.h>\n\nint main() {\n    printf("Hello from Izensphere IDE!\\n");\n    return 0;\n}\n',
	},
	"C++": {
		"label": "C++ (G++)",
		"monaco_lang": "cpp",
		"entry_file": "main.cpp",
		"template": '#include <iostream>\nusing namespace std;\n\nint main() {\n    cout << "Hello from Izensphere IDE!" << endl;\n    return 0;\n}\n',
	},
	"JavaScript": {
		"label": "JavaScript (Node.js)",
		"monaco_lang": "javascript",
		"entry_file": "index.js",
		"template": 'console.log("Hello from Izensphere IDE!");\n',
	},
	"PHP": {
		"label": "PHP",
		"monaco_lang": "php",
		"entry_file": "index.php",
		"template": '<?php\necho "Hello from Izensphere IDE!\\n";\n',
	},
	"SQL": {
		"label": "SQL (SQLite)",
		"monaco_lang": "sql",
		"entry_file": "query.sql",
		"template": "SELECT 'Hello from Izensphere SQL Lab!' AS message;\n",
	},
}


@frappe.whitelist()
def get_ide_bootstrap() -> dict:
	"""Return IDE languages, templates, role capabilities, and recent user projects."""
	user = require_authenticated()
	if not can_access_ide_workspace(user):
		frappe.throw(_("You do not have permission to access the IDE Workspace."), frappe.PermissionError)

	projects = frappe.get_all(
		"ELab Project",
		filters={"owner_user": user, "is_archived": 0},
		fields=["name", "title", "language", "mode", "entry_file", "experiment", "last_executed_at", "modified"],
		order_by="modified desc",
		limit=25,
	)

	return {
		"languages": IDE_LANGUAGES,
		"capabilities": get_ide_role_capabilities(user),
		"projects": projects,
	}


@frappe.whitelist()
def list_ide_projects(mode: str | None = None, language: str | None = None) -> list[dict]:
	"""List private IDE projects owned by the current authenticated user."""
	user = require_authenticated()
	filters: dict = {"owner_user": user, "is_archived": 0}
	if mode:
		filters["mode"] = mode
	if language:
		filters["language"] = language

	return frappe.get_all(
		"ELab Project",
		filters=filters,
		fields=["name", "title", "language", "mode", "entry_file", "experiment", "description", "last_executed_at", "modified"],
		order_by="modified desc",
		limit=100,
	)


@frappe.whitelist()
def get_ide_project(project_name: str) -> dict:
	"""Load a single IDE project after verifying server-side ownership."""
	user = require_authenticated()
	if not frappe.db.exists("ELab Project", project_name):
		frappe.throw(_("Project not found."), frappe.DoesNotExistError)

	doc = frappe.get_doc("ELab Project", project_name)
	if not can_access_ide_project(doc, user=user):
		frappe.throw(_("You do not have permission to access this private project."), frappe.PermissionError)

	files = {}
	if doc.files_json:
		try:
			files = json.loads(doc.files_json)
		except Exception:
			files = {}

	return {
		"name": doc.name,
		"title": doc.title,
		"owner_user": doc.owner_user,
		"language": doc.language,
		"mode": doc.mode,
		"entry_file": doc.entry_file,
		"experiment": doc.experiment,
		"description": doc.description,
		"files": files,
		"last_executed_at": doc.last_executed_at,
		"modified": doc.modified,
	}


@frappe.whitelist()
def save_ide_project(
	project_name: str | None = None,
	title: str | None = None,
	language: str = "Python",
	files_json: str | dict | None = None,
	entry_file: str | None = None,
	mode: str = "Independent Practice",
	experiment: str | None = None,
	description: str | None = None,
) -> dict:
	"""Create or update a user-owned IDE project."""
	user = require_authenticated()
	if language not in IDE_LANGUAGES:
		frappe.throw(_("Unsupported language: {0}").format(language))

	if isinstance(files_json, dict):
		files_str = json.dumps(files_json)
	elif isinstance(files_json, str) and files_json.strip():
		files_str = files_json
	else:
		lang_meta = IDE_LANGUAGES[language]
		files_str = json.dumps({lang_meta["entry_file"]: lang_meta["template"]})

	if project_name and frappe.db.exists("ELab Project", project_name):
		doc = frappe.get_doc("ELab Project", project_name)
		if not can_access_ide_project(doc, user=user):
			frappe.throw(_("You do not have permission to modify this project."), frappe.PermissionError)
	else:
		doc = frappe.new_doc("ELab Project")
		doc.owner_user = user

	if title:
		doc.title = title.strip()
	elif not doc.title:
		doc.title = f"{language} Practice Project"

	doc.language = language
	doc.mode = mode if mode in ("Independent Practice", "Assigned Task") else "Independent Practice"
	doc.entry_file = entry_file or IDE_LANGUAGES[language]["entry_file"]
	doc.experiment = experiment or None
	doc.description = description or ""
	doc.files_json = files_str
	doc.save(ignore_permissions=True)
	frappe.db.commit()

	return {
		"name": doc.name,
		"title": doc.title,
		"language": doc.language,
		"mode": doc.mode,
		"entry_file": doc.entry_file,
		"modified": doc.modified,
	}


@frappe.whitelist()
def delete_ide_project(project_name: str) -> dict:
	"""Delete a user-owned IDE project."""
	user = require_authenticated()
	if not frappe.db.exists("ELab Project", project_name):
		frappe.throw(_("Project not found."), frappe.DoesNotExistError)

	doc = frappe.get_doc("ELab Project", project_name)
	if not can_access_ide_project(doc, user=user):
		frappe.throw(_("You do not have permission to delete this project."), frappe.PermissionError)

	frappe.delete_doc("ELab Project", project_name, ignore_permissions=True)
	frappe.db.commit()
	return {"status": "deleted", "name": project_name}


@frappe.whitelist()
def execute_ide_code(
	language: str,
	code: str,
	stdin: str = "",
	project_name: str | None = None,
	experiment: str | None = None,
	mode: str = "Independent Practice",
	files_json: str | dict | None = None,
) -> dict:
	"""Execute code in an isolated external execution service and record execution history."""
	user = require_authenticated()
	if not can_access_ide_workspace(user):
		frappe.throw(_("You do not have permission to execute code."), frappe.PermissionError)

	if language not in IDE_LANGUAGES:
		frappe.throw(_("Unsupported language: {0}").format(language))

	additional_files = None
	parsed_files = None
	if isinstance(files_json, str) and files_json.strip():
		try:
			parsed_files = json.loads(files_json)
		except Exception:
			parsed_files = None
	elif isinstance(files_json, (dict, list)):
		parsed_files = files_json

	if isinstance(parsed_files, dict):
		additional_files = [
			{"name": str(name), "content": str(content or "")}
			for name, content in parsed_files.items()
		]
	elif isinstance(parsed_files, list):
		additional_files = parsed_files

	res = execute_program(
		experiment=experiment or "",
		student=user,
		language=language,
		source_code=code or "",
		stdin=stdin or "",
		additional_files=additional_files,
	)

	# Record execution in Lab Execution if DocType exists
	if frappe.db.exists("DocType", "Lab Execution"):
		try:
			exec_doc = frappe.new_doc("Lab Execution")
			exec_doc.language = language
			exec_doc.source_code = code or ""
			exec_doc.stdin = stdin or ""
			exec_doc.stdout = res.get("stdout") or ""
			exec_doc.stderr = res.get("stderr") or res.get("compile_output") or ""
			exec_doc.status = res.get("status") or ("Completed" if res.get("success") else "Failed")
			if experiment and frappe.db.exists("Lab Experiment", experiment):
				exec_doc.experiment = experiment
			exec_doc.insert(ignore_permissions=True, ignore_mandatory=True)
			frappe.db.commit()
		except Exception:
			pass

	if project_name and frappe.db.exists("ELab Project", project_name):
		proj = frappe.get_doc("ELab Project", project_name)
		if can_access_ide_project(proj, user=user):
			proj.db_set("last_executed_at", now_datetime(), update_modified=False)

	return res


@frappe.whitelist()
def get_ide_execution_history(project_name: str | None = None, limit: int = 20) -> list[dict]:
	"""Return execution history for the current authenticated user."""
	user = require_authenticated()
	if not frappe.db.exists("DocType", "Lab Execution"):
		return []

	filters: dict = {"owner": user}
	if project_name and frappe.db.exists("ELab Project", project_name):
		proj = frappe.get_doc("ELab Project", project_name)
		if can_access_ide_project(proj, user=user) and proj.experiment:
			filters["experiment"] = proj.experiment

	return frappe.get_all(
		"Lab Execution",
		filters=filters,
		fields=["name", "language", "status", "stdout", "stderr", "creation"],
		order_by="creation desc",
		limit=min(cint(limit) or 20, 100),
	)


@frappe.whitelist()
def get_external_ide_launch_config(
	course: str | None = None,
	batch: str | None = None,
	assignment: str | None = None,
	ide_type: str = "vscode",
) -> dict:
	"""Generate a short-lived, course/batch-authorized launch configuration for VS Code."""
	import secrets
	from urllib.parse import urlencode
	from lms.elab.feature_access import resolve_lab_feature_access

	user = require_authenticated()
	ide_type = (ide_type or "vscode").strip().lower()
	if ide_type != "vscode":
		frappe.throw(_("Unsupported IDE type: {0}").format(ide_type))

	access = resolve_lab_feature_access(course=course, batch=batch, user=user)
	if not access.get("ide_enabled"):
		frappe.throw(
			_("IDE integration is disabled for this course/batch."),
			frappe.PermissionError,
		)

	token = secrets.token_urlsafe(32)
	cache_key = f"elab_ide_session:{token}"
	frappe.cache.set_value(
		cache_key,
		{
			"user": user,
			"course": course,
			"batch": batch,
			"assignment": assignment,
			"ide_type": ide_type,
		},
		expires_in_sec=900,
	)

	query = urlencode(
		{
			"site": frappe.utils.get_url(),
			"course": course or "",
			"batch": batch or "",
			"assignment": assignment or "",
			"token": token,
		}
	)

	return {
		"ide_type": "vscode",
		"deep_link": f"vscode://izensphere.lms-ide/open?{query}",
		"expires_in_sec": 900,
		"allowed_languages": access.get("allowed_languages") or [],
		"setup_note": _("Install the Izensphere LMS VS Code extension to open and sync assignments."),
	}


@frappe.whitelist()
def sync_external_ide_assignment(
	token: str,
	assignment: str,
	code: str | None = None,
	language: str | None = None,
	status: str = "Submitted",
) -> dict:
	"""Sync assignment submission from VS Code using a short-lived session token."""
	if not token:
		frappe.throw(_("Missing IDE session token."), frappe.AuthenticationError)

	cache_key = f"elab_ide_session:{token}"
	session_data = frappe.cache.get_value(cache_key)
	if not session_data:
		frappe.throw(_("Invalid or expired IDE session token."), frappe.AuthenticationError)

	user = session_data.get("user")
	course = session_data.get("course")
	batch = session_data.get("batch")
	if not user or user == "Guest":
		frappe.throw(_("Authentication required."), frappe.AuthenticationError)

	from lms.elab.feature_access import resolve_lab_feature_access

	access = resolve_lab_feature_access(course=course, batch=batch, user=user)
	if not access.get("ide_enabled"):
		frappe.throw(_("IDE integration is disabled for this course/batch."), frappe.PermissionError)

	return {
		"status": status,
		"user": user,
		"course": course,
		"batch": batch,
		"assignment": assignment,
		"language": language,
		"synced_at": str(now_datetime()),
	}
