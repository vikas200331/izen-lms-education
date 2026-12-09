# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import json
import frappe
from frappe import _
from frappe.utils import cint, flt, now_datetime
from frappe.utils.response import build_response

from lms.lms.ai.analytics import get_quiz_assessment_report
from lms.lms.ai.content_extractor import (
	extract_batch_content,
	extract_chapter_content,
	extract_course_content,
	extract_lesson_content,
	get_content_stats,
)
from lms.lms.ai.ai_service import (
	CLAUDE_MODEL_OPTIONS,
	DEFAULT_CLAUDE_BASE_URL,
	DEFAULT_CLAUDE_MODEL,
	DEFAULT_GEMINI_MODEL,
	GEMINI_MODEL_OPTIONS,
	SUPPORTED_PROVIDERS,
	get_ai_settings,
	normalize_provider,
	test_ai_connection,
)
from lms.lms.ai.openai_service import get_default_model, get_openai_api_key
from lms.lms.ai.paper_audit import (
	PRIVILEGED_PAPER_ROLES,
	authorize_paper_access,
	get_audit_dashboard_data,
	record_paper_audit,
)
from lms.lms.ai.pdf_generator import generate_paper_pdf_file, get_paper_html
from lms.lms.ai.question_bank import (
	create_or_update_bank_question,
	detect_duplicate_question,
	search_question_bank,
)
from lms.lms.ai.question_validator import (
	enqueue_question_validation,
	get_validation_settings,
	teacher_review_question,
)
from lms.lms.ai.question_paper_generator import (
	generate_question_paper,
	save_ai_question_paper,
	validate_paper_structure,
)
from lms.lms.ai.quiz_generator import (
	generate_quiz,
	regenerate_single_question,
	save_ai_quiz_to_database,
)
from lms.lms.ai.mcq_quality_generator import (
	check_ollama_availability,
	generate_mcqs_with_validation_and_retry,
	save_validated_mcqs_to_question_bank,
	validate_mcq_structure,
	run_independent_quality_validation,
)


def _check_teacher_or_admin_permission():
	"""Ensures the caller has Teacher, Course Creator, Instructor, Moderator, Principal, or System Manager role."""
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Authentication required."), frappe.AuthenticationError)
	roles = set(frappe.get_roles(user))
	allowed = {"System Manager", "Administrator", "Course Creator", "Instructor", "Batch Evaluator", "Moderator", "Principal"}
	if user != "Administrator" and not (roles & allowed):
		frappe.throw(_("Access denied: You need Instructor, Course Creator, or Admin permissions."), frappe.PermissionError)


def _check_ai_quiz_generation_permission(course: str | None = None):
	"""Enforces AI Quiz Generation / Regeneration / Save permissions with course scope."""
	from lms.rbac import get_user_courses_managed, is_admin, is_principal

	_check_teacher_or_admin_permission()
	user = frappe.session.user
	if is_admin(user) or is_principal(user):
		return
	if course and course not in get_user_courses_managed(user):
		frappe.throw(
			_("Access denied: You are not assigned to course {0}.").format(course),
			frappe.PermissionError,
		)


def _check_ai_paper_generation_permission(course: str | None = None, batch: str | None = None):
	"""Enforces AI Question Paper Generation permissions (denies LMS Student & Course Creator by default)."""
	from lms.rbac import get_user_batches_managed, get_user_courses_managed, is_admin, is_instructor, is_principal

	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Authentication required."), frappe.AuthenticationError)
	if is_admin(user) or is_principal(user):
		return
	if not is_instructor(user):
		frappe.throw(
			_("Access denied: Question Paper generation requires Instructor, Principal, or System Manager permissions."),
			frappe.PermissionError,
		)
	if course and course not in get_user_courses_managed(user):
		frappe.throw(_("Access denied: You are not assigned to course {0}.").format(course), frappe.PermissionError)
	if batch and batch not in get_user_batches_managed(user):
		frappe.throw(_("Access denied: You are not assigned to batch {0}.").format(batch), frappe.PermissionError)


def _check_principal_permission():
	"""Ensures caller has Principal or System Manager role."""
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Authentication required."), frappe.AuthenticationError)
	roles = frappe.get_roles(user)
	if not ("Principal" in roles or "System Manager" in roles or user == "Administrator"):
		frappe.throw(_("Access denied: Only Principal or System Manager can perform this action."), frappe.PermissionError)


def _check_system_manager_permission():
	"""Ensures caller is System Manager or Administrator."""
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Authentication required."), frappe.AuthenticationError)
	roles = frappe.get_roles(user)
	if not ("System Manager" in roles or user == "Administrator"):
		frappe.throw(
			_("Access denied: Only System Managers can access or modify AI Provider Settings."),
			frappe.PermissionError,
		)


@frappe.whitelist()
def api_get_ai_config():
	"""Returns AI configuration (provider, model, endpoints, status) WITHOUT leaking any API keys."""
	_check_system_manager_permission()
	cfg = get_ai_settings()
	active_provider = cfg.get("provider", "Ollama")
	if active_provider == "OpenAI":
		active_model = cfg.get("openai_model", "gpt-4o-mini")
		has_active_key = bool(cfg.get("openai_api_key"))
	elif active_provider == "Claude":
		active_model = cfg.get("claude_model", DEFAULT_CLAUDE_MODEL)
		has_active_key = bool(cfg.get("claude_api_key"))
	elif active_provider == "Gemini":
		active_model = cfg.get("gemini_model", DEFAULT_GEMINI_MODEL)
		has_active_key = bool(cfg.get("gemini_api_key"))
	else:
		active_model = cfg.get("ollama_model", "llama3.2")
		has_active_key = False

	return {
		"enable_ai_assessment": cfg.get("enable_ai_assessment", 1),
		"provider": active_provider,
		"ollama_base_url": cfg.get("ollama_base_url", "http://localhost:11434"),
		"ollama_model": cfg.get("ollama_model", "llama3.2"),
		"ollama_mcq_temperature": cfg.get("ollama_mcq_temperature", 0.2),
		"ollama_paper_temperature": cfg.get("ollama_paper_temperature", 0.2),
		"ollama_validation_temperature": cfg.get("ollama_validation_temperature", 0.0),
		"ollama_num_predict": cfg.get("ollama_num_predict", 6000),
		"ollama_num_ctx": cfg.get("ollama_num_ctx", 8192),
		"ollama_top_p": cfg.get("ollama_top_p", 0.85),
		"ollama_top_k": cfg.get("ollama_top_k", 30),
		"ollama_repeat_penalty": cfg.get("ollama_repeat_penalty", 1.1),
		"ollama_batch_size": cfg.get("ollama_batch_size", 5),
		"ollama_timeout": cfg.get("ollama_timeout", 120.0),
		"ollama_max_retries": cfg.get("ollama_max_retries", 2),
		"openai_model": cfg.get("openai_model", "gpt-4o-mini"),
		"openai_base_url": cfg.get("openai_base_url", "https://api.openai.com/v1"),
		"has_openai_key": bool(cfg.get("openai_api_key")),
		"claude_base_url": cfg.get("claude_base_url", DEFAULT_CLAUDE_BASE_URL),
		"claude_model": cfg.get("claude_model", DEFAULT_CLAUDE_MODEL),
		"claude_max_tokens": cfg.get("claude_max_tokens", 4096),
		"claude_temperature": cfg.get("claude_temperature", 0.7),
		"has_claude_key": bool(cfg.get("claude_api_key")),
		"claude_model_options": CLAUDE_MODEL_OPTIONS,
		"gemini_model": cfg.get("gemini_model", DEFAULT_GEMINI_MODEL),
		"gemini_temperature": cfg.get("gemini_temperature", 0.7),
		"gemini_max_tokens": cfg.get("gemini_max_tokens", 8192),
		"gemini_timeout": cfg.get("gemini_timeout", 60.0),
		"has_gemini_key": bool(cfg.get("gemini_api_key")),
		"gemini_model_options": GEMINI_MODEL_OPTIONS,
		"has_api_key": has_active_key,
		"temperature": cfg.get("temperature", 0.7),
		"max_tokens": cfg.get("max_tokens", 4000),
		"model": active_model,
		"school_name": cfg.get("school_name", "Izensphere International School"),
		"school_logo": frappe.db.get_single_value("LMS Settings", "school_logo"),
		"default_mode": cfg.get("default_generation_mode", "Chapter-Based"),
		"enable_ai_question_validation": get_validation_settings().get("enabled", 1),
		"validation_ai_provider": frappe.db.get_single_value("LMS Settings", "validation_ai_provider") or "Ollama",
		"validation_ollama_model": frappe.db.get_single_value("LMS Settings", "validation_ollama_model") or "",
		"validation_base_url": frappe.db.get_single_value("LMS Settings", "validation_base_url") or "",
	}


@frappe.whitelist()
def api_test_ai_connection(provider: str | None = None, base_url: str | None = None, model: str | None = None, api_key: str | None = None):
	"""Test connectivity and model readiness for Ollama, OpenAI, Claude, or Google Gemini (System Manager only)."""
	_check_system_manager_permission()
	return test_ai_connection(provider=provider, base_url=base_url, model=model, api_key=api_key)


@frappe.whitelist()
def api_save_ai_settings(settings: str | dict | None = None, validate_credentials: bool | str = False):
	"""Save AI Provider configuration into LMS Settings (System Manager / Administrator only)."""
	_check_system_manager_permission()

	if isinstance(settings, str):
		settings = json.loads(settings)

	if not isinstance(settings, dict):
		frappe.throw(_("Invalid settings payload."))

	doc = frappe.get_doc("LMS Settings", "LMS Settings")
	if "enable_ai_assessment" in settings:
		doc.enable_ai_assessment = cint(settings["enable_ai_assessment"])
	if "provider" in settings:
		normalized_provider = normalize_provider(settings["provider"])
		if normalized_provider not in SUPPORTED_PROVIDERS:
			frappe.throw(
				_("Unsupported AI provider: {0}. Allowed providers: {1}").format(
					settings["provider"], ", ".join(SUPPORTED_PROVIDERS)
				),
				frappe.ValidationError,
			)
		doc.ai_provider = normalized_provider
	if "ollama_base_url" in settings and settings["ollama_base_url"] is not None:
		doc.ollama_base_url = str(settings["ollama_base_url"]).strip()
	if "ollama_model" in settings and settings["ollama_model"] is not None:
		doc.ollama_model = str(settings["ollama_model"]).strip()
	if "ollama_mcq_temperature" in settings and settings["ollama_mcq_temperature"] is not None:
		doc.ollama_mcq_temperature = flt(settings["ollama_mcq_temperature"])
	if "ollama_paper_temperature" in settings and settings["ollama_paper_temperature"] is not None:
		doc.ollama_paper_temperature = flt(settings["ollama_paper_temperature"])
	if "ollama_validation_temperature" in settings and settings["ollama_validation_temperature"] is not None:
		doc.ollama_validation_temperature = flt(settings["ollama_validation_temperature"])
	if "ollama_num_predict" in settings and settings["ollama_num_predict"] is not None:
		doc.ollama_num_predict = cint(settings["ollama_num_predict"])
	if "ollama_num_ctx" in settings and settings["ollama_num_ctx"] is not None:
		doc.ollama_num_ctx = cint(settings["ollama_num_ctx"])
	if "ollama_top_p" in settings and settings["ollama_top_p"] is not None:
		doc.ollama_top_p = flt(settings["ollama_top_p"])
	if "ollama_top_k" in settings and settings["ollama_top_k"] is not None:
		doc.ollama_top_k = cint(settings["ollama_top_k"])
	if "ollama_repeat_penalty" in settings and settings["ollama_repeat_penalty"] is not None:
		doc.ollama_repeat_penalty = flt(settings["ollama_repeat_penalty"])
	if "ollama_batch_size" in settings and settings["ollama_batch_size"] is not None:
		doc.ollama_batch_size = cint(settings["ollama_batch_size"])
	if "ollama_timeout" in settings and settings["ollama_timeout"] is not None:
		doc.ollama_timeout = flt(settings["ollama_timeout"])
	if "ollama_max_retries" in settings and settings["ollama_max_retries"] is not None:
		doc.ollama_max_retries = cint(settings["ollama_max_retries"])
	if "openai_model" in settings and settings["openai_model"] is not None:
		doc.openai_model = str(settings["openai_model"]).strip()
	if "openai_base_url" in settings and settings["openai_base_url"] is not None:
		doc.openai_base_url = str(settings["openai_base_url"]).strip()
	if "claude_base_url" in settings and settings["claude_base_url"] is not None:
		doc.claude_base_url = str(settings["claude_base_url"]).strip() or DEFAULT_CLAUDE_BASE_URL
	if "claude_model" in settings and settings["claude_model"] is not None:
		doc.claude_model = str(settings["claude_model"]).strip() or DEFAULT_CLAUDE_MODEL
	if "claude_max_tokens" in settings and settings["claude_max_tokens"] is not None:
		c_max = cint(settings["claude_max_tokens"])
		if c_max < 1:
			frappe.throw(_("Claude Max Tokens must be greater than 0."), frappe.ValidationError)
		doc.claude_max_tokens = c_max
	if "claude_temperature" in settings and settings["claude_temperature"] is not None:
		c_temp = flt(settings["claude_temperature"])
		if c_temp < 0.0 or c_temp > 1.0:
			frappe.throw(_("Claude Temperature must be between 0.0 and 1.0."), frappe.ValidationError)
		doc.claude_temperature = c_temp
	if "gemini_model" in settings and settings["gemini_model"] is not None:
		doc.gemini_model = str(settings["gemini_model"]).strip() or DEFAULT_GEMINI_MODEL
	if "gemini_max_tokens" in settings and settings["gemini_max_tokens"] is not None:
		g_max = cint(settings["gemini_max_tokens"])
		if g_max < 1:
			frappe.throw(_("Gemini Max Tokens must be greater than 0."), frappe.ValidationError)
		doc.gemini_max_tokens = g_max
	if "gemini_temperature" in settings and settings["gemini_temperature"] is not None:
		g_temp = flt(settings["gemini_temperature"])
		if g_temp < 0.0 or g_temp > 1.0:
			frappe.throw(_("Gemini Temperature must be between 0.0 and 1.0."), frappe.ValidationError)
		doc.gemini_temperature = g_temp
	if "gemini_timeout" in settings and settings["gemini_timeout"] is not None:
		doc.gemini_timeout = flt(settings["gemini_timeout"])
	if "temperature" in settings and settings["temperature"] is not None:
		doc.ai_temperature = flt(settings["temperature"])
	if "max_tokens" in settings and settings["max_tokens"] is not None:
		doc.ai_max_tokens = cint(settings["max_tokens"])
	if "school_name" in settings and settings["school_name"] is not None:
		doc.school_name = str(settings["school_name"]).strip()
	if "default_mode" in settings and settings["default_mode"] is not None:
		doc.default_generation_mode = str(settings["default_mode"]).strip()
	if "enable_ai_question_validation" in settings:
		doc.enable_ai_question_validation = cint(settings["enable_ai_question_validation"])
	elif not frappe.db.sql(
		"SELECT 1 FROM `tabSingles` WHERE `doctype` = %s AND `field` = %s LIMIT 1",
		("LMS Settings", "enable_ai_question_validation"),
	):
		doc.enable_ai_question_validation = 1
	if "validation_ai_provider" in settings and settings["validation_ai_provider"] is not None:
		doc.validation_ai_provider = str(settings["validation_ai_provider"]).strip() or "Ollama"
	if "validation_ollama_model" in settings and settings["validation_ollama_model"] is not None:
		doc.validation_ollama_model = str(settings["validation_ollama_model"]).strip()
	if "validation_base_url" in settings and settings["validation_base_url"] is not None:
		doc.validation_base_url = str(settings["validation_base_url"]).strip()

	new_openai_key = str(settings["openai_api_key"]).strip() if settings.get("openai_api_key") else ""
	new_claude_key = str(settings["claude_api_key"]).strip() if settings.get("claude_api_key") else ""
	new_gemini_key = str(settings["gemini_api_key"]).strip() if settings.get("gemini_api_key") else ""

	# Ensure Claude cannot be activated without an API key, and validate credentials when requested
	active_provider = normalize_provider(doc.ai_provider) or "Ollama"
	if active_provider == "Claude":
		from lms.lms.ai.ai_service import get_claude_api_key
		effective_claude_key = new_claude_key or get_claude_api_key()
		if not effective_claude_key:
			frappe.throw(
				_("Claude API Key is required before activating Claude AI."),
				frappe.ValidationError,
			)
		should_validate = str(validate_credentials).lower() in ("1", "true", "yes")
		if should_validate:
			conn = test_ai_connection(
				provider="Claude",
				base_url=doc.claude_base_url or DEFAULT_CLAUDE_BASE_URL,
				model=doc.claude_model or DEFAULT_CLAUDE_MODEL,
				api_key=effective_claude_key,
			)
			if not conn.get("success"):
				frappe.throw(
					_(conn.get("message") or "Claude API credential validation failed."),
					frappe.ValidationError,
				)

	if active_provider == "Gemini":
		from lms.lms.ai.ai_service import get_gemini_api_key
		effective_gemini_key = new_gemini_key or get_gemini_api_key()
		if not effective_gemini_key:
			frappe.throw(
				_("Google Gemini API Key is required before activating Gemini AI."),
				frappe.ValidationError,
			)
		should_validate = str(validate_credentials).lower() in ("1", "true", "yes")
		if should_validate:
			conn = test_ai_connection(
				provider="Gemini",
				model=doc.gemini_model or DEFAULT_GEMINI_MODEL,
				api_key=effective_gemini_key,
			)
			if not conn.get("success"):
				frappe.throw(
					_(conn.get("message") or "Gemini API credential validation failed."),
					frappe.ValidationError,
				)

	# Save password fields only if non-empty values are explicitly provided (preserves other provider keys)
	if new_openai_key:
		doc.openai_api_key = new_openai_key
	if new_claude_key:
		doc.claude_api_key = new_claude_key
	if new_gemini_key:
		doc.gemini_api_key = new_gemini_key

	doc.save(ignore_permissions=True)
	frappe.db.commit()

	return {"success": True, "message": "AI settings saved successfully."}


@frappe.whitelist()
def api_get_content_preview(
	course: str | None = None,
	chapter: str | None = None,
	lesson: str | None = None,
	batch: str | None = None,
):
	"""Returns extracted educational content preview and sufficiency metrics for the teacher."""
	_check_teacher_or_admin_permission()
	if lesson:
		return extract_lesson_content(lesson)
	elif chapter:
		return extract_chapter_content(chapter)
	elif batch:
		return extract_batch_content(batch, course_name=course)
	elif course:
		return extract_course_content(course)
	else:
		frappe.throw(_("Please select Batch, Course, Chapter, or Lesson."))


@frappe.whitelist()
def api_get_batch_details(batch: str):
	"""Returns batch metadata and its linked courses for examination generation."""
	_check_teacher_or_admin_permission()
	if not frappe.db.exists("LMS Batch", batch):
		frappe.throw(_("Batch {0} not found.").format(batch), frappe.DoesNotExistError)

	doc = frappe.get_doc("LMS Batch", batch)
	courses = []
	for c in doc.courses:
		if c.course:
			course_title = frappe.db.get_value("LMS Course", c.course, "title") or c.title or c.course
			courses.append({"course": c.course, "title": course_title})

	if not courses:
		if frappe.db.exists("LMS Course", batch):
			c_title = frappe.db.get_value("LMS Course", batch, "title") or batch
			courses.append({"course": batch, "title": c_title})
		elif frappe.db.exists("LMS Course", batch.strip().lower()):
			match_slug = batch.strip().lower()
			c_title = frappe.db.get_value("LMS Course", match_slug, "title") or match_slug
			courses.append({"course": match_slug, "title": c_title})

	return {
		"name": doc.name,
		"title": doc.title,
		"category": doc.category,
		"description": doc.description,
		"start_date": str(doc.start_date) if doc.start_date else "",
		"end_date": str(doc.end_date) if doc.end_date else "",
		"courses": courses,
	}


@frappe.whitelist()
def api_generate_quiz(
	course: str | None = None,
	chapter: str | None = None,
	lesson: str | None = None,
	difficulty: str = "Medium",
	num_questions: int = 5,
	total_marks: int = 5,
	marks_per_question: int | None = None,
	language: str = "English",
	question_types: str | None = None,
	include_explanations: bool | str = True,
	randomize: bool | str = False,
	mode: str = "Chapter-Based",
):
	"""Generates quiz questions from chapter/lesson content."""
	_check_ai_quiz_generation_permission(course=course)

	q_types = None
	if question_types:
		if isinstance(question_types, str):
			try:
				q_types = json.loads(question_types)
			except Exception:
				q_types = [t.strip() for t in question_types.split(",")]
		elif isinstance(question_types, list):
			q_types = question_types

	inc_exp = cint(include_explanations) if isinstance(include_explanations, (int, str)) and str(include_explanations).isdigit() else bool(include_explanations)
	rand = cint(randomize) if isinstance(randomize, (int, str)) and str(randomize).isdigit() else bool(randomize)

	return generate_quiz(
		course=course,
		chapter=chapter,
		lesson=lesson,
		difficulty=difficulty,
		num_questions=cint(num_questions) or 5,
		total_marks=cint(total_marks) or 5,
		marks_per_question=cint(marks_per_question) if marks_per_question else None,
		language=language,
		question_types=q_types,
		include_explanations=inc_exp,
		randomize=rand,
		mode=mode,
	)


@frappe.whitelist()
def api_check_ollama_status(url: str | None = None, model: str | None = None):
	"""Checks Ollama server connectivity and model availability."""
	_check_system_manager_permission()
	is_online, message = check_ollama_availability(url=url, model=model)
	return {"is_online": is_online, "message": message}


@frappe.whitelist()
def api_generate_mcqs_with_quality_validation(
	course: str,
	lesson: str,
	num_questions: int = 5,
	difficulty: str = "Medium",
	pattern: str = "MCQ",
):
	"""Generates lesson-grounded MCQs using Ollama 3.2 with automatic quality validation and regeneration (max 2 retries)."""
	_check_ai_quiz_generation_permission(course=course)
	return generate_mcqs_with_validation_and_retry(
		course=course,
		lesson=lesson,
		num_questions=cint(num_questions) or 5,
		difficulty=difficulty,
		pattern=pattern,
		allow_offline_fallback=True,
	)


@frappe.whitelist()
def api_save_validated_mcqs_to_bank(
	questions: str | list,
	course: str,
	lesson: str | None = None,
	chapter: str | None = None,
):
	"""Saves quality-validated MCQs into the existing Question Bank."""
	_check_ai_quiz_generation_permission(course=course)
	if isinstance(questions, str):
		questions = json.loads(questions)
	return save_validated_mcqs_to_question_bank(
		questions=questions,
		course=course,
		lesson=lesson,
		chapter=chapter,
	)


@frappe.whitelist()
def api_regenerate_question(
	question_data: str | dict,
	course: str | None = None,
	chapter: str | None = None,
	lesson: str | None = None,
	mode: str = "Chapter-Based",
	feedback: str | None = None,
	target_difficulty: str | None = None,
):
	"""Regenerates a single question without regenerating the entire quiz."""
	_check_teacher_or_admin_permission()
	if isinstance(question_data, str):
		question_data = json.loads(question_data)

	return regenerate_single_question(
		current_question=question_data,
		course=course,
		chapter=chapter,
		lesson=lesson,
		mode=mode,
		feedback=feedback,
		target_difficulty=target_difficulty,
	)


@frappe.whitelist()
def api_save_quiz(
	quiz_title: str,
	questions: str | list,
	course: str | None = None,
	chapter: str | None = None,
	lesson: str | None = None,
	passing_percentage: int = 70,
	duration: int | None = None,
	action: str = "Draft",
	quiz_name: str | None = None,
):
	"""Saves reviewed AI-generated quiz questions into LMS Quiz and LMS Question."""
	_check_teacher_or_admin_permission()
	if isinstance(questions, str):
		questions = json.loads(questions)

	return save_ai_quiz_to_database(
		quiz_title=quiz_title,
		questions=questions,
		course=course,
		chapter=chapter,
		lesson=lesson,
		passing_percentage=passing_percentage,
		duration=duration,
		action=action,
		quiz_name=quiz_name,
	)


@frappe.whitelist()
def api_generate_question_paper(
	academic_year: str = "2026-27",
	class_level: str = "Class 10",
	subject: str = "Science",
	examination_type: str = "Midterm Examination",
	course: str | None = None,
	batch: str | None = None,
	selected_chapters: str | list | None = None,
	total_marks: int = 80,
	duration: str = "3 Hours",
	examination_date: str | None = None,
	language: str = "English",
	difficulty_distribution: str | dict | None = None,
	sections_config: str | list | None = None,
	mode: str = "Chapter-Based",
):
	"""Generates full examination question paper structure with sections and solutions."""
	_check_ai_paper_generation_permission(course=course, batch=batch)

	chapters = None
	if selected_chapters:
		if isinstance(selected_chapters, str):
			try:
				chapters = json.loads(selected_chapters)
			except Exception:
				chapters = [c.strip() for c in selected_chapters.split(",")]
		elif isinstance(selected_chapters, list):
			chapters = selected_chapters

	diff_dist = None
	if difficulty_distribution:
		if isinstance(difficulty_distribution, str):
			diff_dist = json.loads(difficulty_distribution)
		else:
			diff_dist = difficulty_distribution

	sec_cfg = None
	if sections_config:
		if isinstance(sections_config, str):
			sec_cfg = json.loads(sections_config)
		else:
			sec_cfg = sections_config

	return generate_question_paper(
		academic_year=academic_year,
		class_level=class_level,
		subject=subject,
		examination_type=examination_type,
		course=course,
		batch=batch,
		selected_chapters=chapters,
		total_marks=cint(total_marks) or 80,
		duration=duration,
		examination_date=examination_date,
		language=language,
		difficulty_distribution=diff_dist,
		sections_config=sec_cfg,
		mode=mode,
	)


@frappe.whitelist()
def api_validate_question_paper(paper_data: str | dict, total_marks: int = 80):
	"""Verifies examination paper marks, difficulty, duplicates, and completeness."""
	_check_teacher_or_admin_permission()
	if isinstance(paper_data, str):
		paper_data = json.loads(paper_data)
	return validate_paper_structure(paper_data, target_total_marks=cint(total_marks) or 80)


@frappe.whitelist()
def api_save_question_paper(paper_data: str | dict, action: str = "Draft"):
	"""Saves and approves AI Question Paper with strict marks validation."""
	_check_teacher_or_admin_permission()
	if isinstance(paper_data, str):
		paper_data = json.loads(paper_data)
	return save_ai_question_paper(paper_data, action=action)


def _strip_answers_for_student(sections: list[dict]) -> list[dict]:
	"""Remove answer keys, rubrics, and solutions before sending paper JSON to students."""
	cleaned = []
	for sec in sections:
		sec_copy = dict(sec)
		q_out = []
		for q in sec.get("questions") or []:
			qc = {k: v for k, v in q.items() if k not in ("correct_answer", "answer_key_detail", "solution", "explanation")}
			if isinstance(qc.get("internal_choice_question"), dict):
				qc["internal_choice_question"] = {
					k: v for k, v in qc["internal_choice_question"].items()
					if k not in ("correct_answer", "answer_key_detail", "solution", "explanation")
				}
			q_out.append(qc)
		sec_copy["questions"] = q_out
		cleaned.append(sec_copy)
	return cleaned


@frappe.whitelist()
def api_get_question_paper(name: str):
	"""Retrieves an AI Question Paper with its sections, enforcing authorization and audit logging."""
	doc = authorize_paper_access(name, doc_type="question_paper", action="Previewed")

	user = frappe.session.user
	roles = set(frappe.get_roles(user))
	is_privileged = bool(roles & PRIVILEGED_PAPER_ROLES)

	# Parse sections
	sections = []
	for s in doc.sections:
		q_list = []
		if s.questions_data:
			try:
				q_list = json.loads(s.questions_data)
			except Exception:
				q_list = []
		sections.append(
			{
				"name": s.name,
				"section_name": s.section_name,
				"title": s.title,
				"question_type": s.question_type,
				"marks_per_question": s.marks_per_question,
				"questions_count": s.questions_count,
				"total_marks": s.total_marks,
				"instructions": s.instructions,
				"questions": q_list,
			}
		)

	if not is_privileged:
		sections = _strip_answers_for_student(sections)

	record_paper_audit(
		"Previewed",
		paper=doc,
		document_type="question_paper",
		status="Success",
		details="Viewed question paper details.",
	)

	res = {
		"name": doc.name,
		"title": doc.title,
		"academic_year": doc.academic_year,
		"class_level": doc.class_level,
		"subject": doc.subject,
		"batch": doc.batch,
		"course": doc.course,
		"examination_type": doc.examination_type,
		"examination_date": str(doc.examination_date) if doc.examination_date else "",
		"duration": doc.duration,
		"total_marks": doc.total_marks,
		"language": doc.language,
		"school_name": doc.school_name,
		"school_logo": doc.school_logo,
		"instructions": doc.instructions,
		"generation_mode": doc.generation_mode,
		"approval_status": doc.approval_status,
		"version": cint(getattr(doc, "version", 1)) or 1,
		"is_archived": cint(getattr(doc, "is_archived", 0)),
		"rejection_reason": doc.rejection_reason if is_privileged else "",
		"sections": sections,
		"created_by_teacher": doc.created_by_teacher,
		"approved_by": doc.approved_by,
	}
	try:
		res["validation"] = validate_paper_structure(res, target_total_marks=cint(doc.total_marks) or 80)
	except Exception:
		res["validation"] = {"is_valid": True, "errors": [], "warnings": []}
	return res


@frappe.whitelist()
def api_delete_question_paper(name: str):
	"""Deletes an AI Question Paper while preserving its immutable audit trail."""
	try:
		_check_teacher_or_admin_permission()
	except frappe.PermissionError:
		record_paper_audit(
			"Unauthorized Access Attempted",
			paper_name=name,
			document_type="AI Question Paper",
			status="Failure",
			details=f"Unauthorized user attempted to delete question paper {name}.",
			commit=True,
		)
		raise

	if not frappe.db.exists("AI Question Paper", name):
		frappe.throw(_("Question Paper {0} not found.").format(name), frappe.DoesNotExistError)

	doc = frappe.get_doc("AI Question Paper", name)
	if not doc.has_permission("delete"):
		record_paper_audit(
			"Unauthorized Access Attempted",
			paper=doc,
			document_type="AI Question Paper",
			status="Failure",
			details=f"Unauthorized user attempted to delete question paper {name}.",
			commit=True,
		)
		frappe.throw(_("You do not have permission to delete this Question Paper."), frappe.PermissionError)
	record_paper_audit(
		"Deleted",
		paper=doc,
		document_type="AI Question Paper",
		status="Success",
		details=f"Question paper {doc.name} ({doc.title}) permanently deleted.",
		commit=False,
	)
	doc.flags.audit_already_logged = True
	frappe.delete_doc("AI Question Paper", name, ignore_permissions=True)
	frappe.db.commit()
	return {"status": "success", "deleted": name}


@frappe.whitelist()
def api_archive_question_paper(name: str):
	"""Archives an AI Question Paper instead of deleting it, recording an Archived audit event."""
	try:
		_check_teacher_or_admin_permission()
	except frappe.PermissionError:
		record_paper_audit(
			"Unauthorized Access Attempted",
			paper_name=name,
			document_type="AI Question Paper",
			status="Failure",
			details=f"Unauthorized user attempted to archive question paper {name}.",
			commit=True,
		)
		raise

	if not frappe.db.exists("AI Question Paper", name):
		frappe.throw(_("Question Paper {0} not found.").format(name), frappe.DoesNotExistError)

	doc = frappe.get_doc("AI Question Paper", name)
	if not doc.has_permission("write"):
		record_paper_audit(
			"Unauthorized Access Attempted",
			paper=doc,
			document_type="AI Question Paper",
			status="Failure",
			details=f"Unauthorized user attempted to archive question paper {name}.",
			commit=True,
		)
		frappe.throw(_("You do not have permission to archive this Question Paper."), frappe.PermissionError)
	doc.is_archived = 1
	doc.approval_status = "Archived"
	doc.save(ignore_permissions=True)
	record_paper_audit(
		"Archived",
		paper=doc,
		document_type="AI Question Paper",
		status="Success",
		details=f"Question paper {doc.name} archived.",
		commit=True,
	)
	return {"status": "success", "archived": name, "approval_status": doc.approval_status, "version": doc.version}


@frappe.whitelist()
def api_list_question_papers(
	subject: str | None = None,
	class_level: str | None = None,
	status: str | None = None,
	batch: str | None = None,
	course: str | None = None,
	include_archived: bool | str = False,
):
	"""Returns list of question papers with strict role-based filtering."""
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Authentication required."), frappe.AuthenticationError)
	roles = set(frappe.get_roles(user))
	is_privileged = bool(roles & PRIVILEGED_PAPER_ROLES)

	filters = {}
	if subject:
		filters["subject"] = ["like", f"%{subject}%"]
	if class_level:
		filters["class_level"] = class_level
	if status:
		filters["approval_status"] = status
	if batch:
		filters["batch"] = batch
	if course:
		filters["course"] = course

	if not is_privileged:
		filters["approval_status"] = "Published"
		filters["is_archived"] = 0
	elif not str(include_archived).lower() in ("1", "true", "yes") and status != "Archived":
		filters["is_archived"] = 0

	papers = frappe.get_list(
		"AI Question Paper",
		filters=filters,
		fields=[
			"name",
			"title",
			"academic_year",
			"class_level",
			"subject",
			"batch",
			"course",
			"examination_type",
			"examination_date",
			"duration",
			"total_marks",
			"approval_status",
			"version",
			"is_archived",
			"created_by_teacher",
			"creation",
		],
		order_by="creation desc",
	)
	return papers


@frappe.whitelist()
def api_download_paper_pdf(name: str, doc_type: str = "question_paper"):
	"""Generates and serves the PDF file securely with audit logging and no-cache headers."""
	dt_norm = (doc_type or "question_paper").strip().lower()
	if dt_norm == "paper":
		doc_type = "question_paper"
	elif dt_norm == "solutions":
		doc_type = "detailed_solutions"

	paper = authorize_paper_access(name, doc_type=doc_type, action="Downloaded")
	pdf_bytes = generate_paper_pdf_file(name, doc_type=doc_type)

	record_paper_audit(
		"Downloaded",
		paper=paper,
		document_type=doc_type,
		status="Success",
		details=f"Downloaded PDF ({doc_type}).",
	)

	filename = f"{name}_{doc_type}.pdf"
	frappe.local.response.filename = filename
	frappe.local.response.filecontent = pdf_bytes
	frappe.local.response.type = "pdf"
	frappe.local.response.headers = {
		"Cache-Control": "no-store, no-cache, must-revalidate, private",
		"Pragma": "no-cache",
	}


@frappe.whitelist()
def api_get_paper_html_preview(name: str, doc_type: str = "question_paper"):
	"""Returns the rendered HTML of the paper for inline preview with audit logging."""
	dt_norm = (doc_type or "question_paper").strip().lower()
	if dt_norm == "paper":
		doc_type = "question_paper"
	elif dt_norm == "solutions":
		doc_type = "detailed_solutions"

	paper = authorize_paper_access(name, doc_type=doc_type, action="Previewed")
	html = get_paper_html(name, doc_type=doc_type)
	record_paper_audit(
		"Previewed",
		paper=paper,
		document_type=doc_type,
		status="Success",
		details=f"HTML preview rendered ({doc_type}).",
	)
	return html


@frappe.whitelist()
def api_get_paper_audit_dashboard(
	from_date: str | None = None,
	to_date: str | None = None,
	user: str | None = None,
	course: str | None = None,
	examination: str | None = None,
	action: str | None = None,
	start: int = 0,
	page_length: int = 50,
):
	"""Returns Question Paper Audit Dashboard analytics and logs (Principal / System Manager only)."""
	return get_audit_dashboard_data(
		from_date=from_date,
		to_date=to_date,
		user_filter=user,
		course_filter=course,
		examination_filter=examination,
		action_filter=action,
		start=cint(start) or 0,
		page_length=cint(page_length) or 50,
	)


@frappe.whitelist()
def api_search_question_bank(
	course: str | None = None,
	chapter: str | None = None,
	subject: str | None = None,
	difficulty: str | None = None,
	question_type: str | None = None,
	marks: int | None = None,
	search_query: str | None = None,
	approval_status: str | None = None,
	validation_status: str | None = None,
	start: int = 0,
	page_length: int = 20,
):
	"""Searches and filters questions in the Question Bank (including quality validation statuses)."""
	_check_teacher_or_admin_permission()
	return search_question_bank(
		course=course,
		chapter=chapter,
		subject=subject,
		difficulty=difficulty,
		question_type=question_type,
		marks=cint(marks) if marks else None,
		search_query=search_query,
		approval_status=approval_status,
		validation_status=validation_status,
		start=cint(start) or 0,
		page_length=cint(page_length) or 20,
	)


@frappe.whitelist()
def api_save_bank_question(data: str | dict):
	"""Adds or edits a question in the Question Bank."""
	_check_teacher_or_admin_permission()
	if isinstance(data, str):
		data = json.loads(data)
	return create_or_update_bank_question(data)


@frappe.whitelist()
def api_validate_questions_async(
	question_names: str | list,
	course: str | None = None,
	chapter: str | None = None,
	lesson: str | None = None,
):
	"""Enqueues background AI quality validation for one or more questions."""
	_check_teacher_or_admin_permission()
	if isinstance(question_names, str):
		try:
			question_names = json.loads(question_names)
		except Exception:
			question_names = [q.strip() for q in question_names.split(",") if q.strip()]
	return enqueue_question_validation(question_names, course=course, chapter=chapter, lesson=lesson)


@frappe.whitelist()
def api_get_question_validation_details(question_name: str):
	"""Returns all AI Question Validation records for a specific question."""
	_check_teacher_or_admin_permission()
	if not frappe.db.exists("LMS Question", question_name):
		frappe.throw(_("Question {0} not found.").format(question_name), frappe.DoesNotExistError)
	rows = frappe.get_list(
		"AI Question Validation",
		filters={"question": question_name},
		fields=[
			"name",
			"question",
			"validation_status",
			"ai_validation_result",
			"validation_score",
			"original_question",
			"generated_answer",
			"validation_remarks",
			"detected_issues",
			"detected_ambiguity",
			"ambiguity_details",
			"correct_answer_verification",
			"duplicate_detected",
			"duplicate_reference",
			"topic_relevance_ok",
			"difficulty_consistent",
			"validation_model",
			"validation_provider",
			"validation_timestamp",
			"teacher_approval_status",
			"reviewed_by",
			"reviewed_on",
			"teacher_remarks",
			"creation",
		],
		order_by="creation desc",
	)
	return rows


@frappe.whitelist()
def api_teacher_review_question(
	question_name: str,
	action: str,
	updated_data: str | dict | None = None,
	teacher_remarks: str = "",
):
	"""Allows teachers to approve, correct & approve, publish, or reject a validated/flagged question."""
	_check_teacher_or_admin_permission()
	if isinstance(updated_data, str) and updated_data.strip():
		updated_data = json.loads(updated_data)
	elif not isinstance(updated_data, dict):
		updated_data = None
	return teacher_review_question(
		question_name=question_name,
		action=action,
		updated_data=updated_data,
		teacher_remarks=teacher_remarks or "",
	)


@frappe.whitelist()
def api_get_generation_history(limit: int = 20, start: int = 0):
	"""Fetches generation audit logs."""
	_check_teacher_or_admin_permission()
	logs = frappe.get_list(
		"AI Generation Log",
		fields=[
			"name",
			"user",
			"generation_type",
			"status",
			"model",
			"mode",
			"course",
			"chapter",
			"lesson",
			"prompt_tokens",
			"completion_tokens",
			"total_tokens",
			"estimated_cost",
			"creation",
			"error_message",
		],
		order_by="creation desc",
		start=cint(start),
		page_length=cint(limit) or 20,
	)
	total = frappe.db.count("AI Generation Log")
	return {"logs": logs, "total": total}


@frappe.whitelist()
def api_get_quiz_analytics(quiz_id: str):
	"""Returns comprehensive assessment analytics and weak-topic reports for teachers."""
	_check_teacher_or_admin_permission()
	return get_quiz_assessment_report(quiz_id)


@frappe.whitelist()
def api_submit_for_approval(doctype: str, name: str):
	"""Workflow action: Teacher submits Quiz or Question Paper for Principal Approval."""
	_check_teacher_or_admin_permission()
	user = frappe.session.user
	if doctype == "LMS Quiz":
		quiz = frappe.get_doc("LMS Quiz", name)
		quiz.check_permission("write")
		quiz.release_status = "Pending Principal Approval"
		quiz.save(ignore_permissions=True)
		frappe.db.commit()
		return {"status": "success", "release_status": quiz.release_status}
	elif doctype == "AI Question Paper":
		paper = frappe.get_doc("AI Question Paper", name)
		paper.check_permission("write")
		paper.approval_status = "Submitted for Approval"
		paper.reviewed_by = user
		paper.save(ignore_permissions=True)
		record_paper_audit("Modified", paper=paper, document_type="AI Question Paper", status="Success", details="Submitted for Principal approval.", commit=False)
		frappe.db.commit()
		return {"status": "success", "approval_status": paper.approval_status}
	frappe.throw(_("Unsupported DocType."))


@frappe.whitelist()
def api_approve_assessment(doctype: str, name: str):
	"""Workflow action: Principal approves Quiz or Question Paper."""
	_check_principal_permission()
	user = frappe.session.user
	if doctype == "LMS Quiz":
		quiz = frappe.get_doc("LMS Quiz", name)
		quiz.release_status = "Released"
		quiz.released_by = user
		quiz.released_on = now_datetime()
		quiz.save(ignore_permissions=True)
		frappe.db.commit()
		return {"status": "success", "release_status": quiz.release_status}
	elif doctype == "AI Question Paper":
		paper = frappe.get_doc("AI Question Paper", name)
		paper.approval_status = "Principal Approved"
		paper.approved_by = user
		paper.save(ignore_permissions=True)
		record_paper_audit("Modified", paper=paper, document_type="AI Question Paper", status="Success", details="Principal approved question paper.", commit=False)
		frappe.db.commit()
		return {"status": "success", "approval_status": paper.approval_status}
	frappe.throw(_("Unsupported DocType."))


@frappe.whitelist()
def api_publish_assessment(doctype: str, name: str):
	"""Workflow action: Publish approved assessment to make it available to students."""
	_check_principal_permission()
	user = frappe.session.user
	if doctype == "LMS Quiz":
		quiz = frappe.get_doc("LMS Quiz", name)
		quiz.release_status = "Released"
		quiz.released_by = user
		quiz.released_on = now_datetime()
		quiz.save(ignore_permissions=True)
		frappe.db.commit()
		return {"status": "success", "release_status": quiz.release_status}
	elif doctype == "AI Question Paper":
		paper = frappe.get_doc("AI Question Paper", name)
		paper.approval_status = "Published"
		paper.approved_by = user
		paper.save(ignore_permissions=True)
		record_paper_audit("Modified", paper=paper, document_type="AI Question Paper", status="Success", details="Published question paper.", commit=False)
		frappe.db.commit()
		return {"status": "success", "approval_status": paper.approval_status}
	frappe.throw(_("Unsupported DocType."))


@frappe.whitelist()
def api_reject_assessment(doctype: str, name: str, reason: str = ""):
	"""Workflow action: Principal rejects assessment with feedback for the teacher."""
	_check_principal_permission()
	if doctype == "LMS Quiz":
		quiz = frappe.get_doc("LMS Quiz", name)
		quiz.release_status = "Rejected"
		quiz.rejection_reason = reason
		quiz.save(ignore_permissions=True)
		frappe.db.commit()
		return {"status": "success", "release_status": quiz.release_status}
	elif doctype == "AI Question Paper":
		paper = frappe.get_doc("AI Question Paper", name)
		paper.approval_status = "Rejected"
		paper.rejection_reason = reason
		paper.save(ignore_permissions=True)
		record_paper_audit("Modified", paper=paper, document_type="AI Question Paper", status="Success", details=f"Rejected question paper: {reason}", commit=False)
		frappe.db.commit()
		return {"status": "success", "approval_status": paper.approval_status}
	frappe.throw(_("Unsupported DocType."))


# Student Course-Based Practice APIs
from lms.lms.ai.student_practice_api import (
	api_get_student_enrolled_courses,
	api_get_student_practice_questions,
	api_submit_student_practice_answer,
	api_ask_ai_question_help,
	api_generate_similar_practice_question,
	api_get_student_practice_history,
)


