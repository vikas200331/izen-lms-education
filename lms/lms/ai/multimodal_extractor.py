# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

from __future__ import annotations

import hashlib
import io
import os
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

import frappe
from bs4 import BeautifulSoup

from lms.lms.ai.content_extractor import (
	clean_html,
	extract_files_from_editorjs,
	parse_editorjs_json,
)
from lms.lms.ai.document_extractor import get_file_absolute_path

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}


def _save_extracted_image(
	raw_bytes: bytes,
	filename: str,
	course: str | None = None,
	lesson: str | None = None,
) -> str | None:
	"""Save extracted visual to Frappe public files so it can be linked to questions & PDFs."""
	if not raw_bytes or len(raw_bytes) < 512:
		return None
	digest = hashlib.sha256(raw_bytes).hexdigest()[:12]
	ext = Path(filename).suffix.lower() or ".png"
	if ext not in IMAGE_EXTENSIONS:
		ext = ".png"
	safe_name = f"ai_vis_{digest}{ext}"

	site_files = Path(frappe.get_site_path("public", "files"))
	site_files.mkdir(parents=True, exist_ok=True)
	target = site_files / safe_name
	if not target.exists():
		target.write_bytes(raw_bytes)
	return f"/files/{safe_name}"


def extract_multimodal_pdf(file_path: str, doc_name: str = "") -> dict[str, Any]:
	"""Extract page-numbered text and embedded images from a PDF using pypdf."""
	from pypdf import PdfReader

	reader = PdfReader(file_path)
	pages: list[dict[str, Any]] = []
	images: list[dict[str, Any]] = []

	for page_idx, page in enumerate(reader.pages, start=1):
		text = (page.extract_text() or "").strip()
		if text:
			pages.append({"page_number": page_idx, "text": text, "document_name": doc_name})

		try:
			for img_idx, image_file in enumerate(getattr(page, "images", []) or [], start=1):
				img_url = _save_extracted_image(image_file.data, image_file.name or f"page_{page_idx}_{img_idx}.png")
				if img_url:
					images.append(
						{
							"image_id": f"{doc_name}#p{page_idx}_img{img_idx}",
							"image_url": img_url,
							"document_name": doc_name,
							"page_number": page_idx,
							"source_type": "PDF",
						}
					)
		except Exception:
			pass

	full_text = "\n\n".join(f"[Page {p['page_number']}]\n{p['text']}" for p in pages)
	return {"text": full_text, "pages": pages, "images": images, "page_count": len(reader.pages)}


def extract_multimodal_docx(file_path: str, doc_name: str = "") -> dict[str, Any]:
	"""Extract paragraphs, tables, and word/media/* images from DOCX via stdlib zipfile + XML."""
	paragraphs: list[str] = []
	images: list[dict[str, Any]] = []

	with zipfile.ZipFile(file_path, "r") as zf:
		if "word/document.xml" in zf.namelist():
			root = ET.fromstring(zf.read("word/document.xml"))
			ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
			for p in root.findall(".//w:p", ns):
				texts = [t.text for t in p.findall(".//w:t", ns) if t.text]
				if texts:
					paragraphs.append("".join(texts))

		media_files = sorted(n for n in zf.namelist() if n.startswith("word/media/"))
		for idx, mf in enumerate(media_files, start=1):
			img_url = _save_extracted_image(zf.read(mf), os.path.basename(mf))
			if img_url:
				images.append(
					{
						"image_id": f"{doc_name}#docx_img{idx}",
						"image_url": img_url,
						"document_name": doc_name,
						"page_number": 1,
						"source_type": "DOCX",
					}
				)

	return {"text": "\n".join(paragraphs), "pages": [{"page_number": 1, "text": "\n".join(paragraphs), "document_name": doc_name}], "images": images}


def extract_multimodal_pptx(file_path: str, doc_name: str = "") -> dict[str, Any]:
	"""Extract slide text and ppt/media/* images from PPTX via stdlib zipfile + XML."""
	slides_out: list[dict[str, Any]] = []
	images: list[dict[str, Any]] = []

	with zipfile.ZipFile(file_path, "r") as zf:
		slide_names = sorted(
			n for n in zf.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")
		)
		for idx, sname in enumerate(slide_names, start=1):
			root = ET.fromstring(zf.read(sname))
			texts = [el.text for el in root.iter() if el.tag.endswith("}t") and el.text]
			if texts:
				slides_out.append({"page_number": idx, "text": "\n".join(texts), "document_name": doc_name})

		media_files = sorted(n for n in zf.namelist() if n.startswith("ppt/media/"))
		for idx, mf in enumerate(media_files, start=1):
			img_url = _save_extracted_image(zf.read(mf), os.path.basename(mf))
			if img_url:
				images.append(
					{
						"image_id": f"{doc_name}#pptx_img{idx}",
						"image_url": img_url,
						"document_name": doc_name,
						"page_number": idx,
						"source_type": "PPTX",
					}
				)

	full_text = "\n\n".join(f"[Slide {s['page_number']}]\n{s['text']}" for s in slides_out)
	return {"text": full_text, "pages": slides_out, "images": images}


def extract_multimodal_file(file_url: str) -> dict[str, Any]:
	"""Dispatch multimodal extraction for PDF, DOCX, PPTX, TXT/MD, HTML, or standalone image."""
	if not file_url:
		return {"text": "", "pages": [], "images": []}
	doc_name = os.path.basename(file_url)
	ext = Path(doc_name).suffix.lower()

	if ext in IMAGE_EXTENSIONS:
		return {
			"text": "",
			"pages": [],
			"images": [
				{
					"image_id": doc_name,
					"image_url": file_url,
					"document_name": doc_name,
					"page_number": 1,
					"source_type": "Image",
				}
			],
		}

	abs_path = get_file_absolute_path(file_url)
	if not abs_path or not os.path.exists(abs_path):
		return {"text": "", "pages": [], "images": []}

	if ext == ".pdf":
		return extract_multimodal_pdf(abs_path, doc_name)
	if ext == ".docx":
		return extract_multimodal_docx(abs_path, doc_name)
	if ext == ".pptx":
		return extract_multimodal_pptx(abs_path, doc_name)
	if ext in (".html", ".htm"):
		raw = Path(abs_path).read_text(encoding="utf-8", errors="ignore")
		soup = BeautifulSoup(raw, "html.parser")
		imgs = [
			{
				"image_id": f"{doc_name}#img{i}",
				"image_url": tag.get("src"),
				"document_name": doc_name,
				"page_number": 1,
				"source_type": "HTML",
			}
			for i, tag in enumerate(soup.find_all("img"), start=1)
			if tag.get("src")
		]
		return {"text": clean_html(raw), "pages": [{"page_number": 1, "text": clean_html(raw), "document_name": doc_name}], "images": imgs}

	raw_txt = Path(abs_path).read_text(encoding="utf-8", errors="ignore")
	return {"text": raw_txt, "pages": [{"page_number": 1, "text": raw_txt, "document_name": doc_name}], "images": []}


def extract_multimodal_course_context(
	course: str,
	selected_chapters: list[str] | None = None,
	selected_lessons: list[str] | None = None,
	batch: str | None = None,
) -> dict[str, Any]:
	"""Collect structured text + visual references scoped strictly to the requested course/batch."""
	chapters = frappe.get_all(
		"Chapter Reference",
		filters={"parent": course, "parenttype": "LMS Course"},
		fields=["chapter", "idx"],
		order_by="idx asc",
	)
	chapter_names = [c["chapter"] for c in chapters if c.get("chapter")]
	if selected_chapters:
		allowed = set(selected_chapters)
		chapter_names = [c for c in chapter_names if c in allowed]

	sources: list[dict[str, Any]] = []
	all_images: list[dict[str, Any]] = []
	text_blocks: list[str] = []

	for ch_name in chapter_names:
		ch_title = frappe.db.get_value("Course Chapter", ch_name, "title") or ch_name
		lesson_refs = frappe.get_all(
			"Lesson Reference",
			filters={"parent": ch_name, "parenttype": "Course Chapter"},
			fields=["lesson", "idx"],
			order_by="idx asc",
		)
		for lr in lesson_refs:
			l_name = lr.get("lesson")
			if not l_name:
				continue
			if selected_lessons and l_name not in selected_lessons:
				continue
			lesson_doc = frappe.db.get_value(
				"Course Lesson", l_name, ["title", "content", "body"], as_dict=True
			)
			if not lesson_doc:
				continue

			lesson_text = ""
			if lesson_doc.get("content"):
				lesson_text = parse_editorjs_json(lesson_doc["content"])
			elif lesson_doc.get("body"):
				lesson_text = clean_html(lesson_doc["body"])

			if lesson_text:
				ref_label = f"Course: {course} | Chapter: {ch_title} | Lesson: {lesson_doc['title']}"
				text_blocks.append(f"[{ref_label}]\n{lesson_text}")
				sources.append({"chapter": ch_name, "chapter_title": ch_title, "lesson": l_name, "lesson_title": lesson_doc["title"], "word_count": len(lesson_text.split())})

			# Extract attachments from EditorJS & Frappe File links
			file_urls = set(extract_files_from_editorjs(lesson_doc.get("content")))
			attached_files = frappe.get_all(
				"File",
				filters={"attached_to_doctype": "Course Lesson", "attached_to_name": l_name},
				pluck="file_url",
			)
			file_urls.update(f for f in attached_files if f)

			for f_url in file_urls:
				mm = extract_multimodal_file(f_url)
				if mm.get("text"):
					ref_label = f"Course: {course} | Chapter: {ch_title} | Lesson: {lesson_doc['title']} | Document: {os.path.basename(f_url)}"
					text_blocks.append(f"[{ref_label}]\n{mm['text']}")
				for img in mm.get("images") or []:
					img["course"] = course
					img["batch"] = batch
					img["chapter"] = ch_name
					img["chapter_title"] = ch_title
					img["lesson"] = l_name
					img["lesson_title"] = lesson_doc["title"]
					all_images.append(img)

	# Course-level File attachments
	course_files = frappe.get_all(
		"File",
		filters={"attached_to_doctype": "LMS Course", "attached_to_name": course},
		pluck="file_url",
	)
	for f_url in course_files:
		if not f_url:
			continue
		mm = extract_multimodal_file(f_url)
		if mm.get("text"):
			text_blocks.append(f"[Course: {course} | Document: {os.path.basename(f_url)}]\n{mm['text']}")
		for img in mm.get("images") or []:
			img["course"] = course
			img["batch"] = batch
			all_images.append(img)

	combined_text = "\n\n".join(text_blocks)
	return {
		"course": course,
		"batch": batch,
		"text": combined_text,
		"word_count": len(combined_text.split()),
		"sources": sources,
		"images": all_images,
	}
