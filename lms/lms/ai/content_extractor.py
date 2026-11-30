# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import json
import os
import re
from typing import Any
import frappe
from frappe import _
from frappe.utils import get_files_path


def parse_editorjs_json(content: str | dict | None) -> str:
	"""Convert Editor.js JSON data structure into clean, human-readable educational Markdown."""
	if not content:
		return ""

	if isinstance(content, str):
		try:
			data = json.loads(content)
		except Exception:
			# If it's already plain text or markdown, return as is
			return content.strip()
	else:
		data = content

	if not isinstance(data, dict) or "blocks" not in data:
		return ""

	lines = []
	for block in data.get("blocks", []):
		btype = block.get("type", "")
		bdata = block.get("data", {})

		if btype == "header":
			level = bdata.get("level", 2)
			text = clean_html(bdata.get("text", ""))
			lines.append(f"{'#' * level} {text}\n")

		elif btype == "paragraph":
			text = clean_html(bdata.get("text", ""))
			if text:
				lines.append(f"{text}\n")

		elif btype == "list":
			style = bdata.get("style", "unordered")
			items = bdata.get("items", [])
			for i, item in enumerate(items, 1):
				if isinstance(item, dict):
					content_text = clean_html(item.get("content", ""))
				else:
					content_text = clean_html(str(item))
				prefix = f"{i}." if style == "ordered" else "-"
				lines.append(f"{prefix} {content_text}")
			lines.append("")

		elif btype in ("codeBox", "code"):
			code = bdata.get("code", "")
			lang = bdata.get("language", "")
			lines.append(f"```{lang}\n{code}\n```\n")

		elif btype == "quote":
			text = clean_html(bdata.get("text", ""))
			caption = clean_html(bdata.get("caption", ""))
			lines.append(f"> {text}")
			if caption:
				lines.append(f"> — *{caption}*")
			lines.append("")

		elif btype == "table":
			content_matrix = bdata.get("content", [])
			for row in content_matrix:
				clean_cells = [clean_html(cell) for cell in row]
				lines.append("| " + " | ".join(clean_cells) + " |")
			lines.append("")

		elif btype == "checklist":
			for item in bdata.get("items", []):
				checked = "x" if item.get("checked") else " "
				lines.append(f"- [{checked}] {clean_html(item.get('text', ''))}")
			lines.append("")

	return "\n".join(lines).strip()


def clean_html(raw_html: str) -> str:
	"""Convert rich HTML lesson content to clean structured Markdown.
	Supports:
	- Headings (h1..h6 -> # .. ######)
	- Code blocks (pre/code -> ``` .. ```)
	- Tables (table/tr/th/td -> markdown table)
	- Definition lists (dl/dt/dd -> **Term**: Definition)
	- Lists (ul/ol/li -> - / 1.)
	- Strips scripts, styles, iframes, svgs, forms, navs
	- Preserves bold, italic, and paragraphs
	"""
	if not raw_html or not isinstance(raw_html, str):
		return ""

	if "<" not in raw_html:
		return raw_html.strip()

	try:
		from bs4 import BeautifulSoup, Comment
		soup = BeautifulSoup(raw_html, "html.parser")

		# Remove irrelevant / non-educational elements
		for tag in soup(["script", "style", "iframe", "svg", "form", "nav", "footer", "header", "noscript"]):
			tag.decompose()
		for comment in soup.find_all(text=lambda text: isinstance(text, Comment)):
			comment.extract()

		# Format Headings
		for level in range(1, 7):
			for h in soup.find_all(f"h{level}"):
				h_text = h.get_text().strip()
				if h_text:
					h.replace_with(f"\n\n{'#' * level} {h_text}\n\n")
				else:
					h.decompose()

		# Format Code Blocks
		for pre in soup.find_all("pre"):
			code_tag = pre.find("code")
			lang = ""
			if code_tag and code_tag.get("class"):
				for cls in code_tag["class"]:
					if cls.startswith("language-") or cls.startswith("lang-"):
						lang = cls.split("-", 1)[1]
						break
			code_text = (code_tag or pre).get_text()
			pre.replace_with(f"\n\n```{lang}\n{code_text}\n```\n\n")

		# Format Tables
		for table in soup.find_all("table"):
			rows = table.find_all("tr")
			md_rows = []
			header_seen = False
			for row in rows:
				headers = row.find_all("th")
				cells = row.find_all("td")
				if headers:
					header_texts = [clean_educational_text(h.get_text()) for h in headers]
					md_rows.append("| " + " | ".join(header_texts) + " |")
					md_rows.append("| " + " | ".join(["---"] * len(header_texts)) + " |")
					header_seen = True
				elif cells:
					cell_texts = [clean_educational_text(c.get_text()) for c in cells]
					if not header_seen and not md_rows:
						md_rows.append("| " + " | ".join(cell_texts) + " |")
						md_rows.append("| " + " | ".join(["---"] * len(cell_texts)) + " |")
						header_seen = True
					else:
						md_rows.append("| " + " | ".join(cell_texts) + " |")
			if md_rows:
				table.replace_with("\n\n" + "\n".join(md_rows) + "\n\n")
			else:
				table.decompose()

		# Format Definition Lists
		for dl in soup.find_all("dl"):
			dl_lines = []
			for child in dl.children:
				if child.name == "dt":
					dl_lines.append(f"\n**{child.get_text().strip()}**:")
				elif child.name == "dd":
					dl_lines.append(f" {child.get_text().strip()}\n")
			dl.replace_with("\n".join(dl_lines))

		# Format Lists
		for ol in soup.find_all("ol"):
			for i, li in enumerate(ol.find_all("li", recursive=False), 1):
				li.replace_with(f"\n{i}. {li.get_text().strip()}")
		for ul in soup.find_all("ul"):
			for li in ul.find_all("li", recursive=False):
				li.replace_with(f"\n- {li.get_text().strip()}")

		# Paragraphs & line breaks
		for br in soup.find_all("br"):
			br.replace_with("\n")
		for p in soup.find_all("p"):
			p.replace_with(f"\n\n{p.get_text().strip()}\n\n")

		text = soup.get_text()
		text = re.sub(r"\n{3,}", "\n\n", text).strip()
		return text
	except Exception:
		clean = re.sub(r"<(br|p|div)[^>]*>", "\n", raw_html, flags=re.IGNORECASE)
		clean = re.sub(r"<[^>]+>", "", clean)
		clean = clean.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')
		return clean.strip()


def estimate_token_count(text: str) -> int:
	"""Estimate token count for a text string (~3.5 chars / ~1.3 words per token)."""
	if not text:
		return 0
	return int(max(len(text) / 3.5, len(text.split()) * 1.3))


def check_context_capacity(
	prompt: str,
	num_ctx: int = 8192,
	min_reserve_output: int = 500,
) -> tuple[bool, int, str]:
	"""Validate that the input prompt fits within the context window with reserved output buffer.
	Returns (is_valid, estimated_tokens, error_message).
	"""
	est = estimate_token_count(prompt)
	max_allowed = num_ctx - min_reserve_output
	if est > max_allowed:
		return (
			False,
			est,
			f"Input prompt estimated at {est} tokens exceeds maximum context limit of {max_allowed} tokens (num_ctx: {num_ctx}, reserve: {min_reserve_output}). Content must be split or chunked.",
		)
	return True, est, ""


SUPPORTED_EXTS = (".pdf", ".docx", ".pptx", ".ppt", ".txt", ".md")


def extract_files_from_editorjs(content: str | dict | None) -> list[str]:
	"""Extract file URLs of attached educational documents from Editor.js data or JSON string."""
	if not content:
		return []

	files: list[str] = []
	raw_str = content if isinstance(content, str) else json.dumps(content)

	# 1. Regex search for direct file URLs inside the raw JSON string
	found_urls = re.findall(r"/(?:private/)?files/[^\s\"'\\><]+\.(?:pdf|docx|pptx|ppt|txt|md)", raw_str, re.IGNORECASE)
	for u in found_urls:
		if u not in files:
			files.append(u)

	# 2. Structured traversal of Editor.js blocks
	if isinstance(content, str):
		try:
			data = json.loads(content)
		except Exception:
			data = None
	else:
		data = content

	if isinstance(data, dict):
		for block in data.get("blocks", []):
			btype = (block.get("type") or "").lower()
			bdata = block.get("data") or {}
			if btype in ("upload", "attach", "attachment", "file", "pdf", "image"):
				for k in ("file_url", "url", "path", "file"):
					val = bdata.get(k)
					if isinstance(val, str) and any(val.lower().endswith(ext) for ext in SUPPORTED_EXTS):
						if val not in files:
							files.append(val)
					elif isinstance(val, dict) and "url" in val:
						u = val["url"]
						if isinstance(u, str) and any(u.lower().endswith(ext) for ext in SUPPORTED_EXTS) and u not in files:
							files.append(u)

	return files


def extract_document_text_from_file_doc(file_name_or_url: str) -> dict:
	"""Extract plain text, structured pages, and tables from an attached document (PDF, DOCX, PPTX, TXT)."""
	if not file_name_or_url:
		return {"text": "", "pages": [], "tables": [], "error": "No file specified"}

	try:
		from lms.lms.ai.document_extractor import get_file_absolute_path, validate_and_extract_document

		# Resolve local disk path
		file_path = get_file_absolute_path(file_name_or_url)
		if not file_path or not os.path.exists(file_path):
			# Secondary fallback resolution
			if file_name_or_url.startswith("/files/"):
				site_path = frappe.get_site_path()
				file_path = os.path.join(site_path, "public", file_name_or_url.lstrip("/"))
			elif file_name_or_url.startswith("/private/files/"):
				site_path = frappe.get_site_path()
				file_path = os.path.join(site_path, file_name_or_url.lstrip("/"))
			elif frappe.db.exists("File", file_name_or_url):
				fdoc = frappe.get_doc("File", file_name_or_url)
				file_path = fdoc.get_full_path()

		if not file_path or not os.path.exists(file_path):
			return {"text": "", "pages": [], "tables": [], "error": f"File does not exist: {file_name_or_url}"}

		res = validate_and_extract_document(file_path)
		return res
	except Exception as e:
		frappe.logger("ai_assessment").warning(f"Could not extract text from document {file_name_or_url}: {e}")
		return {"text": "", "pages": [], "tables": [], "error": str(e)}


def extract_pdf_text_from_file_doc(file_name_or_url: str) -> str:
	"""Backward compatibility wrapper: extract text from an attached PDF or document."""
	res = extract_document_text_from_file_doc(file_name_or_url)
	return res.get("text", "")


def extract_lesson_content(lesson_name: str) -> dict:
	"""Extract rich educational material from a single Course Lesson without metadata pollution."""
	if not frappe.db.exists("Course Lesson", lesson_name):
		return {"title": lesson_name, "content": "", "insufficient": True}

	lesson = frappe.get_doc("Course Lesson", lesson_name)
	text_sections = []

	# 1. Editor.js Content (text blocks)
	if lesson.content:
		parsed = parse_editorjs_json(lesson.content)
		if parsed:
			text_sections.append(parsed)

	# 2. Markdown Body
	# 2. Markdown / HTML Body
	if lesson.body and lesson.body.strip():
		text_sections.append(lesson.body.strip())
		text_sections.append(clean_html(lesson.body.strip()))

	# 3. Instructor notes / instructor content (if purely educational)
	if lesson.instructor_notes and lesson.instructor_notes.strip():
		text_sections.append(lesson.instructor_notes.strip())
	if lesson.instructor_content:
		parsed_inst = parse_editorjs_json(lesson.instructor_content)
		if parsed_inst:
			text_sections.append(parsed_inst)

	# 4. Check for attached documents (PDF, DOCX, PPTX, TXT, MD)
	# Collect files from:
	# a) Editor.js upload blocks and raw JSON URLs
	# b) tabFile linked via attached_to_name == lesson.name
	# c) Any file URL mentioned in lesson.content or lesson.body
	candidate_files = []
	if lesson.content:
		candidate_files.extend(extract_files_from_editorjs(lesson.content))
	if lesson.body:
		candidate_files.extend(extract_files_from_editorjs(lesson.body))

	db_files = frappe.get_all(
		"File",
		filters={"attached_to_doctype": "Course Lesson", "attached_to_name": lesson.name},
		fields=["name", "file_url", "file_name"],
	)
	for df in db_files:
		target_url = df.file_url or df.name
		if target_url and target_url not in candidate_files:
			candidate_files.append(target_url)

	extracted_materials = []
	for f_ref in candidate_files:
		fname = os.path.basename(f_ref).lower()
		if any(fname.endswith(ext) for ext in SUPPORTED_EXTS):
			doc_res = extract_document_text_from_file_doc(f_ref)
			doc_text = doc_res.get("text", "")
			if doc_text:
				text_sections.append(doc_text[:40000])
				extracted_materials.append({
					"file_name": os.path.basename(f_ref),
					"file_url": f_ref,
					"pages": doc_res.get("pages", []),
					"slides": doc_res.get("slides", []),
					"tables": doc_res.get("tables", []),
					"is_scanned": doc_res.get("is_scanned", False),
				})

	# 5. Lesson Notes (lms_lesson_note)
	if frappe.db.table_exists("LMS Lesson Note"):
		notes = frappe.get_all(
			"LMS Lesson Note",
			filters={"lesson": lesson.name},
			fields=["note", "highlighted_text"],
			order_by="creation desc",
			limit_page_length=5,
		)
		for n in notes:
			if n.note:
				text_sections.append(clean_html(n.note))
			if n.highlighted_text:
				text_sections.append(n.highlighted_text.strip())

	full_text = "\n\n".join(t for t in text_sections if t and t.strip()).strip()
	stats = get_content_stats(full_text)
	stats["estimated_tokens"] = estimate_token_count(full_text)
	chunks = chunk_educational_content(full_text, chunk_size_words=800, overlap_words=100) if stats["word_count"] > 1000 else []

	return {
		"name": lesson.name,
		"title": lesson.title,
		"course": lesson.course,
		"chapter": lesson.chapter,
		"content": full_text,
		"materials": extracted_materials,
		"stats": stats,
		"chunks": chunks,
		"is_chunked": bool(chunks),
		"insufficient": stats["is_insufficient"],
		"warning": stats["warning"],
	}


def extract_chapter_content(chapter_name: str) -> dict:
	"""Extract all lesson content, notes, and attached materials for an entire chapter without metadata pollution."""
	if not frappe.db.exists("Course Chapter", chapter_name):
		return {"title": chapter_name, "content": "", "insufficient": True}

	chapter = frappe.get_doc("Course Chapter", chapter_name)
	text_sections = []

	# Get all lessons in this chapter
	lessons = frappe.get_all(
		"Course Lesson",
		filters={"chapter": chapter.name},
		fields=["name", "title"],
		order_by="idx asc, creation asc",
	)

	lesson_results = []
	for l in lessons:
		l_res = extract_lesson_content(l.name)
		lesson_results.append(l_res)
		if l_res["content"]:
			text_sections.append(l_res["content"])

	# Check for attached files directly on Course Chapter (PDF, DOCX, PPTX, TXT, MD)
	candidate_files = []
	if getattr(chapter, "description", None):
		candidate_files.extend(extract_files_from_editorjs(chapter.description))

	chapter_files = frappe.get_all(
		"File",
		filters={"attached_to_doctype": "Course Chapter", "attached_to_name": chapter.name},
		fields=["name", "file_url", "file_name"],
	)
	for f in chapter_files:
		target_url = f.file_url or f.name
		if target_url and target_url not in candidate_files:
			candidate_files.append(target_url)

	chapter_materials = []
	for f_ref in candidate_files:
		fname = os.path.basename(f_ref).lower()
		if any(fname.endswith(ext) for ext in SUPPORTED_EXTS):
			doc_res = extract_document_text_from_file_doc(f_ref)
			doc_text = doc_res.get("text", "")
			if doc_text:
				text_sections.append(doc_text[:40000])
				chapter_materials.append({
					"file_name": os.path.basename(f_ref),
					"file_url": f_ref,
					"pages": doc_res.get("pages", []),
					"slides": doc_res.get("slides", []),
					"tables": doc_res.get("tables", []),
					"is_scanned": doc_res.get("is_scanned", False),
				})

	full_text = "\n\n".join(t for t in text_sections if t and t.strip()).strip()
	stats = get_content_stats(full_text)

	return {
		"name": chapter.name,
		"title": chapter.title,
		"course": chapter.course,
		"lessons": lesson_results,
		"materials": chapter_materials,
		"content": full_text,
		"stats": stats,
		"insufficient": stats["is_insufficient"],
		"warning": stats["warning"],
	}


def extract_course_content(course_name: str, selected_chapters: list[str] | None = None) -> dict:
	"""Extract course overview and content for specified chapters without metadata pollution."""
	if not frappe.db.exists("LMS Course", course_name):
		return {"title": course_name, "content": "", "insufficient": True}

	course = frappe.get_doc("LMS Course", course_name)
	sections = []

	# Check for attached documents directly on LMS Course (e.g. syllabus, textbook)
	candidate_files = []
	if course.description:
		candidate_files.extend(extract_files_from_editorjs(course.description))

	course_files = frappe.get_all(
		"File",
		filters={"attached_to_doctype": "LMS Course", "attached_to_name": course.name},
		fields=["name", "file_url", "file_name"],
	)
	for f in course_files:
		target_url = f.file_url or f.name
		if target_url and target_url not in candidate_files:
			candidate_files.append(target_url)

	for f_ref in candidate_files:
		fname = os.path.basename(f_ref).lower()
		if any(fname.endswith(ext) for ext in SUPPORTED_EXTS):
			doc_res = extract_document_text_from_file_doc(f_ref)
			doc_text = doc_res.get("text", "")
			if doc_text:
				sections.append(doc_text[:40000])

	# Get chapters
	chapter_filters = {"course": course.name}
	if selected_chapters:
		chapter_filters["name"] = ["in", selected_chapters]

	chapters = frappe.get_all(
		"Course Chapter",
		filters=chapter_filters,
		fields=["name", "title"],
		order_by="idx asc, creation asc",
	)

	chapter_data = []
	for ch in chapters:
		ch_res = extract_chapter_content(ch.name)
		chapter_data.append(ch_res)
		if ch_res["content"]:
			sections.append(ch_res["content"])

	full_text = "\n\n".join(s for s in sections if s and s.strip()).strip()
	stats = get_content_stats(full_text)

	return {
		"course": course.name,
		"name": course.name,
		"title": course.title,
		"chapters": chapter_data,
		"content": full_text,
		"stats": stats,
		"insufficient": stats["is_insufficient"],
		"warning": stats["warning"],
	}


def extract_batch_content(
	batch_name: str,
	course_name: str | None = None,
	selected_chapters: list[str] | None = None,
) -> dict:
	"""Extract rich educational material combining Batch details, schedule, live classes,
	and linked Course chapters and lessons.
	"""
	if not frappe.db.exists("LMS Batch", batch_name):
		return {"title": batch_name, "content": "", "insufficient": True}

	batch = frappe.get_doc("LMS Batch", batch_name)
	sections = [f"# Batch: {batch.title}"]

	# 1. Batch metadata & schedule
	meta_parts = []
	if batch.category:
		meta_parts.append(f"**Category:** {batch.category}")
	if batch.medium:
		meta_parts.append(f"**Medium:** {batch.medium}")
	if batch.start_date:
		date_str = f"{batch.start_date}"
		if batch.end_date:
			date_str += f" to {batch.end_date}"
		if batch.start_time:
			date_str += f" ({batch.start_time}"
			if batch.end_time:
				date_str += f" - {batch.end_time}"
			if batch.timezone:
				date_str += f" {batch.timezone}"
			date_str += ")"
		meta_parts.append(f"**Batch Schedule:** {date_str}")

	if meta_parts:
		sections.append("## Batch Information\n" + "\n".join(meta_parts))

	# 2. Batch Description & Detailed Curriculum / Syllabus
	if batch.description:
		sections.append(f"## Batch Overview\n{clean_html(batch.description)}")

	if batch.batch_details:
		parsed_details = parse_editorjs_json(batch.batch_details)
		if not parsed_details:
			parsed_details = clean_html(batch.batch_details)
		if parsed_details:
			sections.append(f"## Batch Syllabus & Topics Covered\n{parsed_details}")
	elif batch.batch_details_raw:
		sections.append(f"## Batch Topics\n{clean_html(batch.batch_details_raw)}")

	# 3. Batch Live Classes & Interactive Sessions
	live_classes = frappe.get_all(
		"LMS Live Class",
		filters={"batch_name": batch.name},
		fields=["title", "description", "date", "time"],
		order_by="date asc, time asc",
	)
	if live_classes:
		lc_sections = ["## Batch Live Classes & Interactive Sessions"]
		for lc in live_classes:
			lc_title = lc.get("title", "")
			lc_desc = clean_html(lc.get("description", ""))
			lc_line = f"- **{lc_title}**"
			if lc.get("date"):
				lc_line += f" ({lc.get('date')})"
			if lc_desc:
				lc_line += f": {lc_desc}"
			lc_sections.append(lc_line)
		sections.append("\n".join(lc_sections))

	# 4. Batch Timetable
	if hasattr(batch, "timetable") and batch.timetable:
		tt_lines = []
		for t in batch.timetable:
			if t.reference_docname or t.milestone:
				tt_lines.append(f"- Day {t.day}: {t.reference_docname or 'Milestone Session'} ({t.duration or '1 hr'})")
		if tt_lines:
			sections.append("## Batch Timetable & Progression\n" + "\n".join(tt_lines))

	# 5. Extract Linked Course Content
	batch_courses = []
	if hasattr(batch, "courses") and batch.courses:
		batch_courses = [c.course for c in batch.courses if c.course]

	target_courses = []
	if course_name:
		target_courses = [course_name]
	elif batch_courses:
		target_courses = batch_courses
	elif frappe.db.exists("LMS Course", batch_name):
		target_courses = [batch_name]
	elif frappe.db.exists("LMS Course", batch_name.strip().lower()):
		target_courses = [batch_name.strip().lower()]

	course_data = []
	for c_name in target_courses:
		if frappe.db.exists("LMS Course", c_name):
			c_res = extract_course_content(c_name, selected_chapters=selected_chapters)
			course_data.append(c_res)
			if c_res.get("content"):
				sections.append(f"## Course Curriculum: {c_res.get('title', c_name)}\n" + c_res["content"])

	full_text = "\n\n".join(sections).strip()
	stats = get_content_stats(full_text)

	return {
		"name": batch.name,
		"title": batch.title,
		"category": batch.category,
		"description": batch.description,
		"batch_courses": batch_courses,
		"courses": course_data,
		"live_classes_count": len(live_classes),
		"content": full_text,
		"stats": stats,
		"insufficient": stats["is_insufficient"],
		"warning": stats["warning"],
	}


def get_content_stats(text: str) -> dict:
	"""Computes text metrics and verifies if content meets minimum threshold (> 100 characters)."""
	char_count = len(text)
	words = text.split()
	word_count = len(words)
	estimated_tokens = int(char_count / 3.5) if char_count > 0 else 0

	is_insufficient = char_count < 100 or word_count < 20
	warning = (
		"Warning: Educational content is insufficient (< 100 characters). Please enrich the lesson content or select 'Extended Knowledge' mode."
		if is_insufficient
		else None
	)

	return {
		"char_count": char_count,
		"word_count": word_count,
		"estimated_tokens": estimated_tokens,
		"is_insufficient": is_insufficient,
		"warning": warning,
	}


METADATA_CONFIG_PATTERNS = [
	r"^(?:target\s*)?difficulty\s*:",
	r"^language\s*:",
	r"^topic\s*:",
	r"^course\s*(?:name|title|overview|background|description)?\s*:",
	r"^lesson\s*(?:name|title|context)?\s*:",
	r"^chapter\s*(?:name|title|context)?\s*:",
	r"^batch\s*(?:name|title|schedule|information)?\s*:",
	r"^question\s*(?:count|types?|type|number)\s*:",
	r"^marks?\s*(?:per\s*question|total)?\s*:",
	r"^(?:total\s*)?marks\s*:",
	r"^academic\s*year\s*:",
	r"^duration\s*:",
	r"^examination\s*type\s*:",
	r"^school\s*name\s*:",
	r"^selected\s*scope\s*:",
	r"^blueprint\b",
	r"^system\s*instructions?\s*:",
	r"^task\s*configuration\s*:",
	r"^generation\s*rules?\s*:",
	r"^source\s*content\s*:",
	r"^desired\s*question\s*type\s*:",
	r"^requested\s*question\s*types?\s*:",
	r"^(?:---|<)(?:source\s*)?content(?:\s*start|\s*end)?(?:---|/?>)",
]


def is_metadata_or_config_line(line: str) -> bool:
	"""Check if a line contains prompt configuration, instruction tokens, or DocType metadata."""
	if not line or not line.strip():
		return False
	s = line.strip().lower()
	for pat in METADATA_CONFIG_PATTERNS:
		if re.search(pat, s, re.IGNORECASE):
			return True
	return False


def _extract_topic_hint(text: str) -> str:
	"""Extract topic title from markdown headers or opening sentence, filtering configuration lines."""
	lines = [l.strip() for l in text.splitlines() if l.strip()]
	for line in lines:
		if is_metadata_or_config_line(line):
			continue
		if line.startswith("#"):
			cleaned = line.lstrip("#").strip()
			if len(cleaned) > 2 and not is_metadata_or_config_line(cleaned):
				return cleaned[:80]
	for line in lines:
		if is_metadata_or_config_line(line):
			continue
		first_line = re.sub(r"[^\w\s-]", "", line)
		if len(first_line) > 5 and not is_metadata_or_config_line(first_line):
			return first_line[:60].strip()
	return "Core Concept"


def clean_educational_text(raw_text: str) -> str:
	"""Preprocess educational text: strip HTML, remove page numbers, headers/footers,
	broken line breaks, OCR 3D shadow repeats, metadata lines, and excessive blank lines.
	"""
	if not raw_text:
		return ""

	# 1. Strip HTML tags and entities
	text = clean_html(raw_text)

	# 2. Clean OCR 3D shadow artifact character repeats (e.g. 'EEEEECCCCCOOOOO' -> 'ECO')
	text = re.sub(r"([A-Za-z0-9\.\-])\1{4,}", r"\1", text)

	# 3. Reconnect hyphenated words split across line breaks (e.g., 'trans-\nport' -> 'transport')
	text = re.sub(r"(\b[a-zA-Z]{2,})-\n\s*([a-zA-Z]{2,}\b)", r"\1\2", text)

	# 4. Strip raw footer page numbers, boundaries, and repeated header/footer markers (preserve [Page X] / [Slide X] tags)
	text = re.sub(
		r"(?im)^\s*(page\s+\d+(\s+of\s+\d+)?|\d+\s+of\s+\d+|---+?\s*page\s*\d+\s*---+?)\s*$",
		"",
		text,
	)
	text = re.sub(r"(?m)^\s*\d{1,4}\s*$", "", text)

	# 5. Fix broken line breaks inside sentences and remove configuration/metadata pollution
	lines = text.split("\n")
	cleaned_lines = []
	for line in lines:
		stripped = line.strip()
		if not stripped:
			cleaned_lines.append("")
			continue

		# Exclude standalone configuration lines
		if is_metadata_or_config_line(stripped):
			continue

		is_structural = (
			stripped.startswith(("#", "-", "*", ">", "|", "```"))
			or bool(re.match(r"^\d+\.\s+", stripped))
		)

		if (
			not is_structural
			and cleaned_lines
			and cleaned_lines[-1]
			and not cleaned_lines[-1].endswith((".", "!", "?", ":", ";", "--"))
			and not cleaned_lines[-1].startswith(("#", "|", "```"))
		):
			cleaned_lines[-1] += " " + stripped
		else:
			cleaned_lines.append(stripped)

	text = "\n".join(cleaned_lines)

	# 6. Normalize whitespace: reduce multi-spaces and limit newlines to max 2
	text = re.sub(r"[ \t]+", " ", text)
	text = re.sub(r"\n{3,}", "\n\n", text)
	return text.strip()


def chunk_educational_content(
	text: str,
	chunk_size_words: int = 750,
	overlap_words: int = 100,
	target_words: int | None = None,
) -> list[dict]:
	"""Split educational text into coherent chunks of about 500-1000 words with small overlap.
	Respects paragraph and sentence boundaries.
	"""
	if target_words is not None:
		chunk_size_words = target_words
	clean = clean_educational_text(text)
	if not clean:
		return []

	words = clean.split()
	total_words = len(words)

	if total_words <= 1000:
		topic = _extract_topic_hint(clean)
		return [{
			"chunk_index": 0,
			"total_chunks": 1,
			"text": clean,
			"word_count": total_words,
			"topic": topic,
		}]

	paragraphs = [p.strip() for p in clean.split("\n\n") if p.strip()]
	chunks = []
	current_words = []
	current_paras = []

	for para in paragraphs:
		p_words = para.split()
		if len(p_words) > 1000:
			sentences = re.split(r"(?<=[.!?])\s+", para)
			for sent in sentences:
				s_words = sent.split()
				if len(current_words) + len(s_words) > chunk_size_words and current_words:
					chunk_text = " ".join(current_words)
					chunks.append(chunk_text)
					overlap = current_words[-overlap_words:] if overlap_words > 0 else []
					current_words = overlap + s_words
				else:
					current_words.extend(s_words)
			continue

		if len(current_words) + len(p_words) > chunk_size_words and current_words:
			chunk_text = "\n\n".join(current_paras) if current_paras else " ".join(current_words)
			chunks.append(chunk_text)
			overlap = current_words[-overlap_words:] if overlap_words > 0 else []
			current_words = overlap + p_words
			current_paras = [" ".join(overlap), para] if overlap else [para]
		else:
			current_words.extend(p_words)
			current_paras.append(para)

	if current_paras or current_words:
		remaining_text = "\n\n".join(current_paras) if current_paras else " ".join(current_words)
		if chunks and len(remaining_text.split()) < 150:
			chunks[-1] = chunks[-1] + "\n\n" + remaining_text
		else:
			chunks.append(remaining_text)

	result = []
	n_chunks = len(chunks)
	for idx, ch in enumerate(chunks):
		ch_text = ch.strip()
		result.append({
			"chunk_index": idx,
			"total_chunks": n_chunks,
			"text": ch_text,
			"word_count": len(ch_text.split()),
			"topic": _extract_topic_hint(ch_text),
		})
	return result


def chunk_content(text: str, max_chunk_tokens: int = 3500, overlap_tokens: int = 200) -> list[str]:
	"""Splits long educational texts by header or paragraph boundaries to fit LLM context limits."""
	paragraphs = text.split("\n\n")
	chunks = []
	current_chunk = []
	current_length = 0

	for para in paragraphs:
		para_tokens = int(len(para) / 3.5)
		if current_length + para_tokens > max_chunk_tokens and current_chunk:
			chunks.append("\n\n".join(current_chunk))
			# Keep last paragraph for overlap
			if overlap_tokens > 0 and len(current_chunk) > 1:
				current_chunk = [current_chunk[-1], para]
				current_length = int(len(current_chunk[0]) / 3.5) + para_tokens
			else:
				current_chunk = [para]
				current_length = para_tokens
		else:
			current_chunk.append(para)
			current_length += para_tokens

	if current_chunk:
		chunks.append("\n\n".join(current_chunk))

	return chunks or [text]


def chunk_large_lesson_content(
	text: str,
	max_chunk_tokens: int = 30000,
	overlap_tokens: int = 500,
) -> list[dict]:
	"""Splits very large educational content (exceeding 50,000 tokens) into semantically coherent
	windows for LLM processing (such as Gemini 1M+ context models) without truncating educational material.
	Preserves heading context and paragraph boundaries.
	"""
	if not text:
		return []

	clean_text = clean_educational_text(text)
	paragraphs = [p.strip() for p in clean_text.split("\n\n") if p.strip()]
	if not paragraphs:
		paragraphs = [clean_text] if clean_text.strip() else []

	raw_chunks = []
	current_paras = []
	current_tokens = 0

	for para in paragraphs:
		p_tokens = int(max(len(para) / 3.5, len(para.split()) * 1.3))
		if current_tokens + p_tokens > max_chunk_tokens and current_paras:
			chunk_body = "\n\n".join(current_paras)
			raw_chunks.append(chunk_body)

			# Retain overlap paragraphs
			overlap_paras = []
			overlap_toks = 0
			for op in reversed(current_paras):
				op_toks = int(max(len(op) / 3.5, len(op.split()) * 1.3))
				if overlap_toks + op_toks <= overlap_tokens:
					overlap_paras.insert(0, op)
					overlap_toks += op_toks
				else:
					break

			current_paras = overlap_paras + [para]
			current_tokens = overlap_toks + p_tokens
		else:
			current_paras.append(para)
			current_tokens += p_tokens

	if current_paras:
		raw_chunks.append("\n\n".join(current_paras))

	if not raw_chunks:
		raw_chunks = [clean_text]

	total = len(raw_chunks)
	result = []
	for idx, chunk_str in enumerate(raw_chunks):
		est_tokens = int(max(len(chunk_str) / 3.5, len(chunk_str.split()) * 1.3))
		result.append({
			"chunk_index": idx,
			"total_chunks": total,
			"text": chunk_str,
			"token_count": est_tokens,
			"word_count": len(chunk_str.split()),
			"topic": _extract_topic_hint(chunk_str),
		})
	return result
