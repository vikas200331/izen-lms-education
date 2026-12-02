# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

import frappe

from lms.lms.ai.multimodal_extractor import extract_multimodal_course_context

_SCRIPT_RE = re.compile(r"<\s*script[^>]*>.*?<\s*/\s*script\s*>", re.IGNORECASE | re.DOTALL)
_EVENT_ATTR_RE = re.compile(r"\bon\w+\s*=\s*(['\"]).*?\1", re.IGNORECASE | re.DOTALL)
_JS_URI_RE = re.compile(r"javascript\s*:", re.IGNORECASE)


def sanitize_svg(svg_text: str) -> str:
	"""Strip scripts, event handlers, and javascript: URIs from AI-generated SVG."""
	cleaned = _SCRIPT_RE.sub("", svg_text or "")
	cleaned = _EVENT_ATTR_RE.sub("", cleaned)
	cleaned = _JS_URI_RE.sub("", cleaned)
	return cleaned.strip()


def save_diagram_svg(svg_content: str) -> str | None:
	"""Persist a sanitized SVG diagram to /files/ai_diag_<hash>.svg and return its URL."""
	if not svg_content or "<svg" not in svg_content.lower():
		return None
	cleaned = sanitize_svg(svg_content)
	if "<svg" not in cleaned.lower():
		return None

	digest = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:12]
	fname = f"ai_diag_{digest}.svg"
	site_files = Path(frappe.get_site_path("public", "files"))
	site_files.mkdir(parents=True, exist_ok=True)
	target = site_files / fname
	if not target.exists():
		target.write_text(cleaned, encoding="utf-8")
	return f"/files/{fname}"


def attach_diagrams_to_questions(
	questions: list[dict[str, Any]],
	course: str | None = None,
	selected_chapters: list[str] | None = None,
) -> list[dict[str, Any]]:
	"""Save any AI-generated `diagram_svg` and/or link course images to `image_url`."""
	course_images: list[str] = []
	if course:
		try:
			mm_ctx = extract_multimodal_course_context(
				course=course,
				selected_chapters=selected_chapters or [],
			)
			course_images = [
				img["image_url"]
				for img in (mm_ctx.get("images") or [])
				if img.get("image_url")
			]
		except Exception:
			course_images = []

	img_cursor = 0
	for q in questions:
		if not isinstance(q, dict):
			continue
		svg_raw = q.pop("diagram_svg", None) or ""
		if svg_raw and not q.get("image_url"):
			saved_url = save_diagram_svg(svg_raw)
			if saved_url:
				q["image_url"] = saved_url

		# If still no image_url and course has extracted diagrams/images, attach to diagram-relevant questions
		if not q.get("image_url") and course_images:
			q_lower = (q.get("question") or "").lower()
			q_type = (q.get("question_type_label") or q.get("question_subtype") or "").lower()
			if any(
				kw in q_lower or kw in q_type
				for kw in ("diagram", "figure", "graph", "chart", "circuit", "flowchart", "image", "labelled", "labeled")
			):
				q["image_url"] = course_images[img_cursor % len(course_images)]
				img_cursor += 1

	return questions
