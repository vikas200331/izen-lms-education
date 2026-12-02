# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

from __future__ import annotations

import json
import re
from typing import Any

import frappe
from frappe import _
from frappe.utils import now_datetime

from lms.lms.ai.ai_service import _parse_ai_json_response, call_ai_service, log_generation
from lms.lms.ai.diagram_helper import save_diagram_svg
from lms.lms.ai.multimodal_extractor import extract_multimodal_course_context
from lms.lms.ai.provider_capabilities import get_provider_capability_matrix
from lms.lms.ai.question_taxonomy import (
	COGNITIVE_LEVELS,
	DIFFICULTY_LEVELS,
	QUESTION_TYPES,
	map_to_lms_question_type,
	validate_examination_blueprint,
)
from lms.lms.ai.question_validator import validate_question_record
from lms.lms.ai.quiz_generator import _is_duplicate_stem
from lms.lms.ai.rag_engine import BM25Retriever, create_chunks_from_content
from lms.lms.ai.vision_service import analyze_visual_asset, generate_educational_illustration


def _parse_json(val: Any) -> Any:
	if isinstance(val, str):
		try:
			return json.loads(val)
		except Exception:
			return val
	return val


def _retrieve_context_for_prompt(
	full_text: str,
	query: str,
	course: str,
	max_chunks: int = 4,
) -> str:
	"""Use BM25 retrieval so large (>100k word) course materials never overflow model context."""
	if not full_text:
		return ""
	chunks = create_chunks_from_content(full_text, course=course, chunk_size_words=450, overlap_words=60)
	if not chunks:
		return full_text[:6000]
	retriever = BM25Retriever()
	retriever.fit(chunks)
	scored = sorted(
		[(retriever.score(query or course, i), c) for i, c in enumerate(chunks)],
		key=lambda x: x[0],
		reverse=True,
	)
	top = [c for s, c in scored[:max_chunks] if s > 0] or chunks[:max_chunks]
	return "\n\n---\n\n".join(c["text"] for c in top)


def _compute_grounding_score(question_text: str, explanation: str, context_text: str) -> float:
	if not context_text:
		return 0.0
	q_tokens = set(re.findall(r"[a-zA-Z]{4,}", (question_text + " " + explanation).lower()))
	if not q_tokens:
		return 0.0
	ctx_lower = context_text.lower()
	matched = sum(1 for t in q_tokens if t in ctx_lower)
	return round(min(1.0, matched / max(len(q_tokens), 1)), 2)


def validate_question_enterprise(
	question_name: str,
	context_text: str | None = None,
) -> dict[str, Any]:
	"""Run deterministic + AI + visual consistency + grounding QA checks on an LMS Question."""
	base = validate_question_record(question_name, context_text=context_text)
	q_doc = frappe.get_doc("LMS Question", question_name)

	grounding = _compute_grounding_score(
		q_doc.question or "",
		q_doc.explanation or "",
		context_text or "",
	)
	explanation_ok = len((q_doc.explanation or "").strip()) >= 15

	image_ok = True
	issues: list[str] = []
	if q_doc.question_subtype in ("Diagram-Based", "Image Interpretation", "Graph Interpretation") or q_doc.image_url:
		if not q_doc.image_url:
			image_ok = False
			issues.append("Visual question is missing an associated image.")
		elif q_doc.visual_metadata:
			try:
				vmeta = json.loads(q_doc.visual_metadata)
				labels = [str(l).lower() for l in (vmeta.get("detected_labels") or [])]
				concepts = [str(c).lower() for c in (vmeta.get("key_concepts") or [])]
				q_lower = (q_doc.question or "").lower()
				if (labels or concepts) and not any(tok in q_lower for tok in (labels + concepts)):
					image_ok = False
					issues.append("Question text does not reference any detected labels or concepts from the image.")
			except Exception:
				pass

	if not explanation_ok:
		issues.append("Explanation is missing or too brief.")
	if context_text and grounding < 0.25:
		issues.append(f"Low source grounding score ({grounding}).")

	val_name = base.get("validation_name") or q_doc.latest_validation
	if val_name and frappe.db.exists("AI Question Validation", val_name):
		updates: dict[str, Any] = {
			"cognitive_level": q_doc.cognitive_level or "",
			"source_reference": q_doc.source_reference or "",
			"image_url": q_doc.image_url or "",
			"image_consistency_ok": 1 if image_ok else 0,
			"grounding_score": grounding,
			"explanation_quality_ok": 1 if explanation_ok else 0,
		}
		if not image_ok or (context_text and grounding < 0.25):
			updates["validation_status"] = "Needs Review"
			updates["ai_validation_result"] = "Flagged"
		frappe.db.set_value("AI Question Validation", val_name, updates)

	base["image_consistency_ok"] = image_ok
	base["grounding_score"] = grounding
	base["explanation_quality_ok"] = explanation_ok
	base["enterprise_issues"] = issues
	return base


def generate_enterprise_quiz(
	course: str,
	batch: str | None = None,
	selected_chapters: list[str] | str | None = None,
	selected_lessons: list[str] | str | None = None,
	question_count: int = 5,
	question_types: list[str] | str | None = None,
	cognitive_levels: list[str] | str | None = None,
	difficulty_distribution: dict[str, int] | str | None = None,
	marks_per_question: int = 2,
	image_mode: str = "mixed",
	image_source: str = "auto",
	language: str = "English",
	include_explanations: bool = True,
	use_previous_papers: bool = False,
	academic_year: str = "",
	semester: str = "",
) -> dict[str, Any]:
	"""Generate multimodal, Bloom-aligned quiz questions and save as Draft for teacher review."""
	chapters_list = _parse_json(selected_chapters) or []
	lessons_list = _parse_json(selected_lessons) or []
	types_list = _parse_json(question_types) or ["Multiple Choice"]
	cog_list = _parse_json(cognitive_levels) or ["Understand", "Apply"]
	diff_dist = _parse_json(difficulty_distribution) or {"Easy": 30, "Medium": 50, "Hard": 20}

	mm_ctx = extract_multimodal_course_context(
		course=course,
		selected_chapters=chapters_list,
		selected_lessons=lessons_list,
		batch=batch,
	)

	# Analyze up to 3 source images with Vision AI when visual questions are requested
	visual_assets: list[dict[str, Any]] = []
	if image_mode in ("mixed", "image_only") and mm_ctx.get("images"):
		for img in mm_ctx["images"][:3]:
			va = analyze_visual_asset(
				img["image_url"],
				context_hint=f"{course} - {img.get('lesson_title', '')}",
			)
			va["source_ref"] = f"{img.get('document_name', '')} (p.{img.get('page_number', 1)})"
			visual_assets.append(va)

	# Optional AI-generated illustration if image_only/mixed and no source visuals available
	if image_mode in ("mixed", "image_only") and not visual_assets and image_source in ("ai_generated", "auto"):
		gen_img = generate_educational_illustration(f"Key concept diagram for {course}")
		if gen_img:
			visual_assets.append(
				{
					"image_url": gen_img["image_url"],
					"visual_type": "Diagram",
					"educational_summary": gen_img["prompt"],
					"detected_labels": [],
					"key_concepts": [course],
					"source_ref": "AI Generated Illustration",
				}
			)

	prev_patterns = ""
	if use_previous_papers:
		analyses = frappe.get_all(
			"Previous Year Paper Analysis",
			filters={"course": course},
			fields=["summary", "frequent_topics"],
			limit=3,
		)
		if analyses:
			prev_patterns = "\nHistorical Exam Patterns:\n" + "\n".join(
				f"- {a.get('summary') or ''} | Topics: {a.get('frequent_topics') or ''}"
				for a in analyses
			)

	retrieved_context = _retrieve_context_for_prompt(
		mm_ctx.get("text") or "",
		query=" ".join(chapters_list + types_list) or course,
		course=course,
	)

	visual_context_str = ""
	if visual_assets:
		visual_context_str = "\n\nAVAILABLE VISUAL ASSETS:\n" + json.dumps(visual_assets, indent=1)

	system_prompt = (
		f"You are an enterprise academic assessment generator. Language: {language}.\n"
		f"Generate exactly {question_count} curriculum-grounded questions strictly from the provided context.\n"
		f"Allowed Question Types: {', '.join(types_list)}.\n"
		f"Target Cognitive Levels (Bloom's): {', '.join(cog_list)}.\n"
		f"Difficulty Distribution (%): {json.dumps(diff_dist)}.\n"
		f"Image Mode: {image_mode}. For visual questions (Diagram-Based, Image Interpretation, Graph Interpretation), "
		"reference the exact image_url from AVAILABLE VISUAL ASSETS and require actual visual interpretation.\n"
		"Return ONLY valid JSON: {\"questions\": [{\"question\": \"...\", \"question_subtype\": \"...\", "
		"\"cognitive_level\": \"Remember|Understand|Apply|Analyse|Evaluate|Create\", "
		"\"difficulty\": \"Easy|Medium|Hard\", \"marks\": 2, \"options\": [\"A\",\"B\",\"C\",\"D\"], "
		"\"correct_answer\": \"A\", \"explanation\": \"...\", \"source_reference\": \"...\", \"image_url\": \"\"}]}"
	)
	user_prompt = f"COURSE: {course}\n{prev_patterns}\n\nCOURSE CONTEXT:\n{retrieved_context}{visual_context_str}"

	ai_resp = call_ai_service(system_prompt, user_prompt, generation_type="enterprise_quiz")
	parsed = _parse_ai_json_response(ai_resp.get("content", ""), "enterprise_quiz") or {}
	raw_questions = parsed.get("questions") or []

	created_questions: list[dict[str, Any]] = []
	existing_stems: list[str] = []

	for q in raw_questions[: int(question_count)]:
		q_text = (q.get("question") or "").strip()
		if not q_text or _is_duplicate_stem(q_text, existing_stems):
			continue
		existing_stems.append(q_text)

		subtype = q.get("question_subtype") or types_list[0]
		lms_type, is_multi = map_to_lms_question_type(subtype)
		cog = q.get("cognitive_level") if q.get("cognitive_level") in COGNITIVE_LEVELS else cog_list[0]
		diff = q.get("difficulty") if q.get("difficulty") in DIFFICULTY_LEVELS else "Medium"

		q_doc = frappe.new_doc("LMS Question")
		q_doc.question = q_text
		q_doc.type = lms_type
		q_doc.multiple = is_multi
		q_doc.question_subtype = subtype
		q_doc.cognitive_level = cog
		q_doc.difficulty = diff
		q_doc.marks = int(q.get("marks") or marks_per_question or 1)
		q_doc.course = course
		q_doc.is_ai_generated = 1
		q_doc.approval_status = "Draft"
		q_doc.validation_status = "Pending Validation"
		q_doc.explanation = q.get("explanation") or "" if include_explanations else ""
		q_doc.source_reference = q.get("source_reference") or (f"{course}" + (f" ({academic_year} {semester})".strip() if academic_year or semester else ""))
		img_url = q.get("image_url") or ""
		if not img_url and q.get("diagram_svg"):
			img_url = save_diagram_svg(q.get("diagram_svg")) or ""
		q_doc.image_url = img_url
		if q_doc.image_url:
			matched_va = next((v for v in visual_assets if v.get("image_url") == q_doc.image_url), None)
			if matched_va:
				q_doc.visual_metadata = json.dumps(matched_va)

		options = q.get("options") or []
		correct_ans = str(q.get("correct_answer") or "").strip()
		if lms_type == "Choices":
			for idx, opt in enumerate(options[:4], start=1):
				setattr(q_doc, f"option_{idx}", str(opt))
				is_corr = 1 if str(opt).strip().lower() == correct_ans.lower() else 0
				setattr(q_doc, f"is_correct_{idx}", is_corr)
		else:
			q_doc.possibility_1 = correct_ans

		q_doc.insert(ignore_permissions=True)
		qa = validate_question_enterprise(q_doc.name, context_text=retrieved_context)
		created_questions.append(
			{
				"name": q_doc.name,
				"question": q_doc.question,
				"question_subtype": subtype,
				"cognitive_level": cog,
				"difficulty": diff,
				"marks": q_doc.marks,
				"image_url": q_doc.image_url,
				"source_reference": q_doc.source_reference,
				"validation_status": qa.get("validation_status"),
				"grounding_score": qa.get("grounding_score"),
				"image_consistency_ok": qa.get("image_consistency_ok"),
			}
		)

	return {
		"course": course,
		"batch": batch,
		"source_word_count": mm_ctx.get("word_count", 0),
		"visual_assets_analyzed": len(visual_assets),
		"generated_count": len(created_questions),
		"questions": created_questions,
	}


def generate_enterprise_paper(blueprint: dict[str, Any] | str) -> dict[str, Any]:
	"""Validate an examination blueprint and generate a section-wise AI Question Paper."""
	bp = _parse_json(blueprint) or {}
	bp_check = validate_examination_blueprint(bp)
	if not bp_check["valid"]:
		frappe.throw(_("Invalid Examination Blueprint: {0}").format("; ".join(bp_check["errors"])))

	course = bp.get("course")
	if not course:
		frappe.throw(_("Course is required in Examination Blueprint."))

	sections_out: list[dict[str, Any]] = []
	for sec in bp.get("sections") or []:
		res = generate_enterprise_quiz(
			course=course,
			batch=bp.get("batch"),
			selected_chapters=bp.get("selected_chapters"),
			question_count=int(sec.get("question_count") or 1),
			question_types=[sec.get("question_type") or "Short Answer"],
			cognitive_levels=sec.get("cognitive_levels") or list((bp.get("cognitive_distribution") or {}).keys()) or ["Understand"],
			difficulty_distribution=bp.get("difficulty_distribution"),
			marks_per_question=int(sec.get("marks_per_question") or 2),
			image_mode=sec.get("image_mode") or "text_only",
			language=bp.get("language") or "English",
			use_previous_papers=bool(bp.get("use_previous_papers")),
			academic_year=bp.get("academic_year") or "",
			semester=bp.get("semester") or "",
		)
		sections_out.append(
			{
				"section_title": sec.get("title") or "Section",
				"questions": res["questions"],
			}
		)

	paper = frappe.get_doc(
		{
			"doctype": "AI Question Paper",
			"title": bp.get("title") or f"{course} Examination Paper",
			"course": course,
			"batch": bp.get("batch"),
			"academic_year": bp.get("academic_year") or "",
			"semester": bp.get("semester") or "",
			"total_marks": int(bp.get("total_marks") or 0),
			"duration": bp.get("duration") or "3 Hours",
			"language": bp.get("language") or "English",
			"approval_status": "Draft",
			"cognitive_distribution": json.dumps(bp.get("cognitive_distribution") or {}),
			"blueprint_json": json.dumps(bp),
		}
	)
	for idx, sec in enumerate(bp.get("sections") or [], start=1):
		sec_qs = sections_out[idx - 1]["questions"] if idx - 1 < len(sections_out) else []
		q_cnt = int(sec.get("question_count") or len(sec_qs) or 1)
		m_per_q = float(sec.get("marks_per_question") or 2)
		paper.append(
			"sections",
			{
				"section_name": f"Section {idx}",
				"title": sec.get("title") or f"Section {idx}",
				"questions_count": q_cnt,
				"marks_per_question": m_per_q,
				"total_marks": int(q_cnt * m_per_q),
				"questions_data": json.dumps(sec_qs),
			},
		)
	paper.insert(ignore_permissions=True)
	return {
		"paper": paper.name,
		"title": paper.title,
		"blueprint_validation": bp_check,
		"sections": sections_out,
	}


def review_and_publish_question(
	question_name: str,
	action: str,
	updates: dict[str, Any] | None = None,
	remarks: str = "",
) -> dict[str, Any]:
	"""Teacher academic review action: edit, approve, reject, replace_image, modify_*, publish."""
	q_doc = frappe.get_doc("LMS Question", question_name)
	updates = updates or {}

	editable_fields = [
		"question",
		"difficulty",
		"cognitive_level",
		"marks",
		"explanation",
		"image_url",
		"source_reference",
		"question_subtype",
		"possibility_1",
		"option_1",
		"option_2",
		"option_3",
		"option_4",
		"is_correct_1",
		"is_correct_2",
		"is_correct_3",
		"is_correct_4",
	]
	for f in editable_fields:
		if f in updates:
			setattr(q_doc, f, updates[f])

	if action in ("approve", "publish"):
		q_doc.approval_status = "Approved"
		q_doc.validation_status = "Validated"
	elif action == "reject":
		q_doc.approval_status = "Rejected"
		q_doc.validation_status = "Rejected"
	elif action in ("edit", "replace_image", "modify_answer", "modify_marks", "modify_difficulty"):
		pass

	q_doc.save(ignore_permissions=True)

	if q_doc.latest_validation and frappe.db.exists("AI Question Validation", q_doc.latest_validation):
		val_status = "Approved" if action in ("approve", "publish") else ("Rejected" if action == "reject" else "Pending")
		frappe.db.set_value(
			"AI Question Validation",
			q_doc.latest_validation,
			{
				"teacher_approval_status": val_status,
				"reviewed_by": frappe.session.user,
				"reviewed_on": now_datetime(),
				"teacher_remarks": remarks or "",
				"image_url": q_doc.image_url or "",
				"cognitive_level": q_doc.cognitive_level or "",
			},
		)

	return {
		"name": q_doc.name,
		"approval_status": q_doc.approval_status,
		"validation_status": q_doc.validation_status,
		"image_url": q_doc.image_url,
		"marks": q_doc.marks,
		"difficulty": q_doc.difficulty,
		"cognitive_level": q_doc.cognitive_level,
	}
