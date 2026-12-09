# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

from __future__ import annotations

import json
from typing import Any

import frappe
from frappe import _

from lms.lms.ai.ai_assessment_api import _check_teacher_or_admin_permission
from lms.lms.ai.enterprise_assessment_service import (
	generate_enterprise_paper,
	generate_enterprise_quiz,
	review_and_publish_question,
	validate_question_enterprise,
)
from lms.lms.ai.multimodal_extractor import extract_multimodal_course_context
from lms.lms.ai.provider_capabilities import get_provider_capability_matrix
from lms.lms.ai.question_taxonomy import get_taxonomy_metadata, validate_examination_blueprint
from lms.lms.ai.vision_service import analyze_visual_asset


def _parse_json(val: Any) -> Any:
	if isinstance(val, str):
		try:
			return json.loads(val)
		except Exception:
			return val
	return val


@frappe.whitelist()
def api_get_provider_capabilities() -> dict[str, Any]:
	_check_teacher_or_admin_permission()
	return get_provider_capability_matrix()


@frappe.whitelist()
def api_get_question_taxonomy() -> dict[str, Any]:
	_check_teacher_or_admin_permission()
	return get_taxonomy_metadata()


@frappe.whitelist()
def api_extract_multimodal_preview(
	course: str,
	batch: str | None = None,
	selected_chapters: str | list[str] | None = None,
) -> dict[str, Any]:
	_check_teacher_or_admin_permission()
	chapters = _parse_json(selected_chapters) or []
	ctx = extract_multimodal_course_context(
		course=course,
		selected_chapters=chapters,
		batch=batch,
	)
	return {
		"course": course,
		"batch": batch,
		"word_count": ctx["word_count"],
		"source_count": len(ctx["sources"]),
		"sources": ctx["sources"],
		"image_count": len(ctx["images"]),
		"images": ctx["images"][:20],
	}


@frappe.whitelist()
def api_analyze_visual_asset(image_url: str, context_hint: str = "") -> dict[str, Any]:
	_check_teacher_or_admin_permission()
	return analyze_visual_asset(image_url=image_url, context_hint=context_hint)


@frappe.whitelist()
def api_generate_enterprise_quiz(
	course: str,
	batch: str | None = None,
	selected_chapters: str | list[str] | None = None,
	selected_lessons: str | list[str] | None = None,
	question_count: int = 5,
	question_types: str | list[str] | None = None,
	cognitive_levels: str | list[str] | None = None,
	difficulty_distribution: str | dict[str, int] | None = None,
	marks_per_question: int = 2,
	image_mode: str = "mixed",
	image_source: str = "auto",
	language: str = "English",
	include_explanations: bool | int = True,
	use_previous_papers: bool | int = False,
	academic_year: str = "",
	semester: str = "",
) -> dict[str, Any]:
	_check_teacher_or_admin_permission()
	return generate_enterprise_quiz(
		course=course,
		batch=batch,
		selected_chapters=selected_chapters,
		selected_lessons=selected_lessons,
		question_count=int(question_count or 5),
		question_types=question_types,
		cognitive_levels=cognitive_levels,
		difficulty_distribution=difficulty_distribution,
		marks_per_question=int(marks_per_question or 2),
		image_mode=image_mode,
		image_source=image_source,
		language=language,
		include_explanations=bool(include_explanations),
		use_previous_papers=bool(use_previous_papers),
		academic_year=academic_year,
		semester=semester,
	)


@frappe.whitelist()
def api_validate_blueprint(blueprint: str | dict[str, Any]) -> dict[str, Any]:
	_check_teacher_or_admin_permission()
	return validate_examination_blueprint(_parse_json(blueprint) or {})


@frappe.whitelist()
def api_generate_enterprise_paper(blueprint: str | dict[str, Any]) -> dict[str, Any]:
	from lms.lms.ai.ai_assessment_api import _check_ai_paper_generation_permission

	parsed = _parse_json(blueprint) or {}
	_check_ai_paper_generation_permission(course=parsed.get("course"), batch=parsed.get("batch"))
	return generate_enterprise_paper(blueprint)


@frappe.whitelist()
def api_validate_enterprise_question(question_name: str, context_text: str | None = None) -> dict[str, Any]:
	_check_teacher_or_admin_permission()
	return validate_question_enterprise(question_name=question_name, context_text=context_text)


@frappe.whitelist()
def api_get_review_queue(course: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
	_check_teacher_or_admin_permission()
	filters: dict[str, Any] = {"is_ai_generated": 1}
	if course:
		filters["course"] = course
	if status:
		filters["approval_status"] = status

	rows = frappe.get_all(
		"LMS Question",
		filters=filters,
		fields=[
			"name",
			"question",
			"type",
			"question_subtype",
			"cognitive_level",
			"difficulty",
			"marks",
			"course",
			"chapter",
			"lesson",
			"image_url",
			"source_reference",
			"explanation",
			"approval_status",
			"validation_status",
			"latest_validation",
			"option_1",
			"option_2",
			"option_3",
			"option_4",
			"is_correct_1",
			"is_correct_2",
			"is_correct_3",
			"is_correct_4",
			"possibility_1",
		],
		order_by="modified desc",
		limit=100,
	)
	for r in rows:
		if r.get("latest_validation"):
			val = frappe.db.get_value(
				"AI Question Validation",
				r["latest_validation"],
				["validation_score", "grounding_score", "image_consistency_ok", "explanation_quality_ok", "validation_remarks"],
				as_dict=True,
			)
			r["validation_meta"] = val or {}
	return rows


@frappe.whitelist()
def api_review_and_publish_question(
	question_name: str,
	action: str,
	updates: str | dict[str, Any] | None = None,
	remarks: str = "",
) -> dict[str, Any]:
	_check_teacher_or_admin_permission()
	parsed_updates = _parse_json(updates) or {}
	return review_and_publish_question(
		question_name=question_name,
		action=action,
		updates=parsed_updates,
		remarks=remarks,
	)
