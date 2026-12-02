# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe
from frappe import _


def get_context(context):
	context.no_cache = 1

	user = frappe.session.user
	is_logged_in = bool(user and user != "Guest")
	context.is_logged_in = is_logged_in
	context.current_user = user

	# Selected role from query parameter (e.g. /portal?role=instructor)
	initial_role = frappe.form_dict.get("role", "student").lower().strip()
	if initial_role not in ["student", "instructor", "teacher", "supervisor", "principal", "admin", "administrator"]:
		initial_role = "student"
	if initial_role == "teacher":
		initial_role = "instructor"
	if initial_role == "principal":
		initial_role = "supervisor"
	if initial_role == "administrator":
		initial_role = "admin"

	context.initial_role = initial_role

	user_roles = []
	full_name = "Guest"
	primary_portal = "/lms/courses"
	portal_label = "Student Portal"

	if is_logged_in:
		user_roles = frappe.get_roles(user)
		full_name = frappe.db.get_value("User", user, "full_name") or user
		if "Administrator" in user_roles or "System Manager" in user_roles:
			primary_portal = "/lms"
			portal_label = "Administrator Portal"
		elif "Principal" in user_roles:
			primary_portal = "/lms/supervisor-dashboard"
			portal_label = "Supervisor Portal"
		elif "Instructor" in user_roles or "Course Creator" in user_roles:
			primary_portal = "/lms/batches"
			portal_label = "Instructor Portal"
		else:
			primary_portal = "/lms/courses"
			portal_label = "Student Portal"

	context.user_roles = user_roles
	context.full_name = full_name
	context.primary_portal = primary_portal
	context.portal_label = portal_label

	# Roles specifications for the login interface
	context.role_configs = {
		"student": {
			"id": "student",
			"name": "Student / Learner",
			"tab_label": "Student",
			"badge": "Course Enrollee",
			"icon": "graduation-cap",
			"theme_color": "blue",
			"target_path": "/lms/courses",
			"headline": "Student Learning Portal",
			"subhead": "Sign in to access your registered courses, video lessons, interactive code labs, AI quizzes, and certificates.",
			"demo_hint": "Enter your registered student email or username.",
		},
		"instructor": {
			"id": "instructor",
			"name": "Teacher & Instructor",
			"tab_label": "Teacher / Faculty",
			"badge": "Faculty & Mentors",
			"icon": "presentation",
			"theme_color": "purple",
			"target_path": "/lms/batches",
			"headline": "Instructor Classroom Portal",
			"subhead": "Manage student batches, schedule live Google Meet classes, build AI assessments, and grade assignments.",
			"demo_hint": "Faculty credentials: sup_teacher@example.com / Instructor account.",
		},
		"supervisor": {
			"id": "supervisor",
			"name": "Supervisor & Evaluator",
			"tab_label": "Supervisor",
			"badge": "Academic Leadership",
			"icon": "shield-check",
			"theme_color": "amber",
			"target_path": "/lms/supervisor-dashboard",
			"headline": "Supervisor Oversight Portal",
			"subhead": "Access institutional analytics, approve courses & batches, monitor e-Lab & attendance, and audit question papers.",
			"demo_hint": "Supervisor credentials: principal@example.com / Academic supervisor.",
		},
		"admin": {
			"id": "admin",
			"name": "System Administrator",
			"tab_label": "Administrator",
			"badge": "IT & System Config",
			"icon": "settings",
			"theme_color": "rose",
			"target_path": "/lms",
			"headline": "System Administration Portal",
			"subhead": "Configure Google Gemini, OpenAI, and Ollama AI providers, configure security roles, and manage system infrastructure.",
			"demo_hint": "System Manager / Administrator account.",
		},
	}

	return context
