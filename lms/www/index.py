# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe
from frappe import _


def get_context(context):
	context.no_cache = 1

	# Determine current user login status
	user = frappe.session.user
	is_logged_in = bool(user and user != "Guest")
	context.is_logged_in = is_logged_in
	context.current_user = user

	user_roles = []
	full_name = "Guest"
	primary_portal = "/portal"
	portal_label = "Portal Login"

	if is_logged_in:
		user_roles = frappe.get_roles(user)
		full_name = frappe.db.get_value("User", user, "full_name") or user
		if "Administrator" in user_roles or "System Manager" in user_roles:
			primary_portal = "/lms"
			portal_label = "Admin Dashboard"
		elif "Principal" in user_roles:
			primary_portal = "/lms/supervisor-dashboard"
			portal_label = "Supervisor Dashboard"
		elif "Instructor" in user_roles or "Course Creator" in user_roles:
			primary_portal = "/lms/batches"
			portal_label = "Instructor Dashboard"
		else:
			primary_portal = "/lms/courses"
			portal_label = "Student Learning"

	context.user_roles = user_roles
	context.full_name = full_name
	context.primary_portal = primary_portal
	context.portal_label = portal_label

	# Published Courses
	courses = frappe.get_all(
		"LMS Course",
		filters={"published": 1},
		fields=["name", "title", "image", "short_introduction", "creation"],
		order_by="creation desc",
		limit=6,
	)

	# Augment course information with lesson counts and instructors
	for c in courses:
		c["lesson_count"] = frappe.db.count("Course Lesson", {"course": c["name"]}) or 0
		instructors = frappe.get_all("Course Instructor", filters={"parent": c["name"]}, pluck="instructor")
		c["instructor"] = ", ".join(instructors[:2]) if instructors else "iZenSphere Faculty"
		if not c.get("image"):
			c["image"] = "/files/download.jpg" if "python" in c["name"].lower() else "/files/download.png"

	context.courses = courses

	# Statistics metrics
	context.stats = {
		"courses": frappe.db.count("LMS Course", {"published": 1}) or 6,
		"students": max(frappe.db.count("LMS Batch Enrollment"), 120),
		"quizzes": max(frappe.db.count("LMS Quiz"), 45),
		"live_classes": max(frappe.db.count("LMS Live Class"), 28),
	}

	# Role Portal Configurations
	context.portals = [
		{
			"id": "student",
			"title": "Student Portal",
			"badge": "Learners & Enrollees",
			"color": "blue",
			"bg_gradient": "from-blue-600 to-cyan-700",
			"icon": "graduation-cap",
			"description": "Access your enrolled courses, interactive lessons, take AI-powered quizzes, practice coding problems, and earn verified digital certificates.",
			"target_url": "/portal?role=student",
			"dashboard_url": "/lms/courses",
			"features": [
				"Interactive Course Player & Videos",
				"AI Learning Practice & Explanations",
				"Instant Quiz Submissions & Feedback",
				"Downloadable Digital Certificates",
			],
		},
		{
			"id": "instructor",
			"title": "Teacher & Instructor Portal",
			"badge": "Faculty & Mentors",
			"color": "purple",
			"bg_gradient": "from-purple-600 to-indigo-700",
			"icon": "presentation",
			"description": "Manage batches, schedule and conduct live classes with Google Meet synchronization, generate AI quizzes, and evaluate student assignments.",
			"target_url": "/portal?role=instructor",
			"dashboard_url": "/lms/batches",
			"features": [
				"Batch & Live Class Management",
				"One-Click Google Meet Synchronization",
				"AI Quiz Generator (Chapter & Lesson)",
				"Student Assignment Grading & Feedback",
			],
		},
		{
			"id": "principal",
			"title": "Principal & Evaluator Portal",
			"badge": "Academic Leadership",
			"color": "amber",
			"bg_gradient": "from-amber-600 to-orange-700",
			"icon": "shield-check",
			"description": "Full institutional oversight: generate compliant multi-section question papers, audit curriculum question banks, and monitor student and teacher metrics.",
			"target_url": "/portal?role=principal",
			"dashboard_url": "/lms/supervisor-dashboard",
			"features": [
				"Institutional Analytics Dashboard",
				"AI Question Paper Generator (CBSE/State)",
				"Curriculum Question Bank Audit",
				"Faculty Performance & Progress Reports",
			],
		},
		{
			"id": "admin",
			"title": "Administrator Portal",
			"badge": "System IT & Security",
			"color": "rose",
			"bg_gradient": "from-rose-600 to-slate-800",
			"icon": "settings",
			"description": "Configure multi-model AI providers (Google Gemini, OpenAI, Ollama), manage user security roles (RBAC), and oversee platform infrastructure.",
			"target_url": "/portal?role=admin",
			"dashboard_url": "/lms/ai-assessment/settings",
			"features": [
				"AI Provider Settings (Gemini / OpenAI)",
				"Role-Based Access Control (RBAC)",
				"Payment Gateways & Batch Enrollment",
				"System Diagnostics & Audit Logs",
			],
		},
	]

	return context
