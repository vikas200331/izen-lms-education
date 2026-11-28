# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import hashlib
import json
import os
import re
import xml.etree.ElementTree as ET
import zipfile
import frappe
from frappe import _
from frappe.utils import cint, now_datetime

try:
	import pypdf
except ImportError:
	pypdf = None

try:
	import pdfplumber
except ImportError:
	pdfplumber = None

try:
	from PIL import Image
except ImportError:
	Image = None


# In-memory document extraction cache keyed by (file_path, mtime)
_DOC_EXTRACTION_CACHE: dict = {}


def get_file_absolute_path(file_url: str) -> str:
	"""Resolve Frappe file URL to absolute filesystem path."""
	if not file_url:
		return ""
	if file_url.startswith("/private/files/") or file_url.startswith("/files/"):
		file_doc = frappe.db.get_value(
			"File",
			{"file_url": file_url},
			["name", "file_name", "is_private"],
			as_dict=True,
		)
		if file_doc:
			site_path = frappe.get_site_path()
			folder = "private/files" if file_doc.is_private else "public/files"
			full_path = os.path.join(site_path, folder, file_doc.file_name)
			if os.path.exists(full_path):
				return full_path

	# Fallback resolution
	clean_url = file_url.lstrip("/")
	site_path = frappe.get_site_path()
	candidate = os.path.join(site_path, clean_url)
	if os.path.exists(candidate):
		return candidate

	# Check public files directly
	candidate_public = os.path.join(site_path, "public", clean_url)
	if os.path.exists(candidate_public):
		return candidate_public

	# Check private files directly
	candidate_private = os.path.join(site_path, "private", clean_url)
	if os.path.exists(candidate_private):
		return candidate_private

	return file_url


def calculate_file_checksum(file_path: str) -> str:
	"""Calculate MD5 checksum of a file on disk."""
	if not os.path.exists(file_path):
		return ""
	hasher = hashlib.md5()
	with open(file_path, "rb") as f:
		for chunk in iter(lambda: f.read(65536), b""):
			hasher.update(chunk)
	return hasher.hexdigest()


def extract_text_from_pdf(file_path: str) -> str:
	"""Extract selectable text from PDF using pdfplumber or pypdf, preserving page numbers."""
	res = extract_structured_pdf(file_path)
	return res.get("text", "")


def extract_structured_pdf(file_path: str) -> dict:
	"""Extract structured pages and tables from PDF, preserving page metadata and detecting scanned files."""
	if not os.path.exists(file_path):
		return {"text": "", "pages": [], "tables": [], "is_scanned": False, "error": f"File not found: {file_path}"}

	if os.path.getsize(file_path) == 0:
		return {"text": "", "pages": [], "tables": [], "is_scanned": False, "error": "Document is empty (0 bytes)."}

	pages = []
	all_tables = []
	is_scanned = False
	total_chars = 0
	has_images = False

	# Primary: pdfplumber for high-fidelity text + table extraction
	if pdfplumber:
		try:
			with pdfplumber.open(file_path) as pdf:
				for p_idx, page in enumerate(pdf.pages, 1):
					txt = page.extract_text() or ""
					p_tables = page.extract_tables() or []

					# Format extracted tables as markdown
					formatted_tables = []
					for tbl in p_tables:
						if not tbl or not any(tbl):
							continue
						valid_rows = [[str(cell or "").strip() for cell in row] for row in tbl if any(row)]
						if valid_rows:
							header = "| " + " | ".join(valid_rows[0]) + " |"
							sep = "| " + " | ".join(["---"] * len(valid_rows[0])) + " |"
							rows = ["| " + " | ".join(r) + " |" for r in valid_rows[1:]]
							md_tbl = "\n".join([header, sep] + rows)
							formatted_tables.append(md_tbl)
							all_tables.append(md_tbl)

					full_page_txt = txt.strip()
					if formatted_tables:
						full_page_txt = (full_page_txt + "\n\n" + "\n\n".join(formatted_tables)).strip()

					total_chars += len(full_page_txt)
					if getattr(page, "images", None):
						has_images = True

					if full_page_txt:
						pages.append({
							"page_number": p_idx,
							"label": f"Page {p_idx}",
							"text": full_page_txt,
							"tables": formatted_tables,
						})
		except Exception as e:
			frappe.logger("ai_assessment").warning(f"pdfplumber extraction failed on {file_path}: {e}")

	# Secondary fallback: pypdf if pdfplumber didn't extract pages
	if not pages and pypdf:
		try:
			reader = pypdf.PdfReader(file_path)
			for p_idx, page in enumerate(reader.pages, 1):
				txt = (page.extract_text() or "").strip()
				total_chars += len(txt)
				if getattr(page, "images", None):
					has_images = True
				if txt:
					pages.append({
						"page_number": p_idx,
						"label": f"Page {p_idx}",
						"text": txt,
						"tables": [],
					})
		except Exception as e:
			frappe.logger("ai_assessment").warning(f"pypdf extraction failed on {file_path}: {e}")

	# Check for scanned PDF
	if total_chars < 50 and (pages or has_images):
		is_scanned = True

	# Assemble annotated text
	text_blocks = []
	for p in pages:
		text_blocks.append(f"[{p['label']}]\n{p['text']}")

	combined_text = "\n\n".join(text_blocks).strip()

	return {
		"text": combined_text,
		"pages": pages,
		"tables": all_tables,
		"is_scanned": is_scanned,
		"error": "Scanned PDF detected without selectable text. OCR conversion recommended." if is_scanned else None,
	}


def extract_text_from_docx(file_path: str) -> str:
	"""Extract text from DOCX natively using zipfile and xml.etree.ElementTree."""
	res = extract_structured_docx(file_path)
	return res.get("text", "")


def extract_structured_docx(file_path: str) -> dict:
	"""Extract structured paragraphs, headings, and tables from DOCX with metadata."""
	if not os.path.exists(file_path):
		return {"text": "", "sections": [], "tables": [], "error": f"File not found: {file_path}"}

	if os.path.getsize(file_path) == 0:
		return {"text": "", "sections": [], "tables": [], "error": "Document is empty (0 bytes)."}

	extracted_paragraphs = []
	all_tables = []
	sections = []

	try:
		with zipfile.ZipFile(file_path) as docx:
			xml_content = docx.read("word/document.xml")
			tree = ET.fromstring(xml_content)

			ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}

			# Iterate over children of w:body to preserve sequence of paragraphs and tables
			body = tree.find(f"{{{ns['w']}}}body")
			if body is not None:
				for elem in body:
					tag = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
					if tag == "p":
						# Check for heading style
						p_style = elem.find(f".//{{{ns['w']}}}pStyle")
						style_val = p_style.attrib.get(f"{{{ns['w']}}}val", "") if p_style is not None else ""
						texts = [node.text for node in elem.iter(f"{{{ns['w']}}}t") if node.text]
						p_text = "".join(texts).strip()
						if not p_text:
							continue

						prefix = ""
						if "Heading1" in style_val or style_val == "1":
							prefix = "# "
						elif "Heading2" in style_val or style_val == "2":
							prefix = "## "
						elif "Heading3" in style_val or style_val == "3":
							prefix = "### "

						formatted = f"{prefix}{p_text}".strip()
						extracted_paragraphs.append(formatted)
						sections.append({"type": "paragraph", "text": formatted, "style": style_val})

					elif tag == "tbl":
						tbl_rows = []
						for row in elem.iter(f"{{{ns['w']}}}tr"):
							row_cells = []
							for cell in row.iter(f"{{{ns['w']}}}tc"):
								c_texts = [node.text for node in cell.iter(f"{{{ns['w']}}}t") if node.text]
								row_cells.append(" ".join(c_texts).strip())
							if any(row_cells):
								tbl_rows.append(row_cells)

						if tbl_rows:
							header = "| " + " | ".join(tbl_rows[0]) + " |"
							sep = "| " + " | ".join(["---"] * len(tbl_rows[0])) + " |"
							body_rows = ["| " + " | ".join(r) + " |" for r in tbl_rows[1:]]
							md_tbl = "\n".join([header, sep] + body_rows)
							extracted_paragraphs.append(md_tbl)
							all_tables.append(md_tbl)
							sections.append({"type": "table", "text": md_tbl})

	except zipfile.BadZipFile:
		return {"text": "", "sections": [], "tables": [], "error": "Document is corrupted (invalid DOCX zip archive)."}
	except Exception as e:
		frappe.logger("ai_assessment").error(f"DOCX extraction failed on {file_path}: {e}")
		return {"text": "", "sections": [], "tables": [], "error": str(e)}

	combined_text = "\n\n".join(extracted_paragraphs).strip()
	return {
		"text": combined_text,
		"sections": sections,
		"tables": all_tables,
		"error": None,
	}


def extract_text_from_pptx(file_path: str) -> str:
	"""Extract text from PPTX presentations natively using zipfile and XML parsing."""
	res = extract_structured_pptx(file_path)
	return res.get("text", "")


def extract_structured_pptx(file_path: str) -> dict:
	"""Extract slide-by-slide text, titles, bullets, and speaker notes from PPTX."""
	if not os.path.exists(file_path):
		return {"text": "", "slides": [], "error": f"File not found: {file_path}"}

	if os.path.getsize(file_path) == 0:
		return {"text": "", "slides": [], "error": "Document is empty (0 bytes)."}

	slides = []
	try:
		with zipfile.ZipFile(file_path) as pptx:
			# Find all slide xml files
			slide_names = [f for f in pptx.namelist() if re.match(r"^ppt/slides/slide\d+\.xml$", f)]
			# Sort numerically by slide number
			slide_names.sort(key=lambda s: int(re.search(r"\d+", s).group(0)))

			ns_a = "http://schemas.openxmlformats.org/drawingml/2006/main"
			ns_p = "http://schemas.openxmlformats.org/presentationml/2006/main"

			for idx, s_name in enumerate(slide_names, 1):
				s_xml = pptx.read(s_name)
				s_tree = ET.fromstring(s_xml)

				slide_title = ""
				slide_texts = []

				for sp in s_tree.iter(f"{{{ns_p}}}sp"):
					# Check if this shape is the title
					ph = sp.find(f".//{{{ns_p}}}ph")
					is_title = False
					if ph is not None:
						ph_type = ph.attrib.get("type", "")
						if ph_type in ("title", "ctrTitle"):
							is_title = True

					shape_lines = []
					for p in sp.iter(f"{{{ns_a}}}p"):
						p_tokens = [t.text for t in p.iter(f"{{{ns_a}}}t") if t.text]
						if p_tokens:
							p_line = "".join(p_tokens).strip()
							if p_line:
								shape_lines.append(p_line)

					if shape_lines:
						joined_shape = "\n".join(shape_lines)
						if is_title and not slide_title:
							slide_title = joined_shape
						else:
							slide_texts.append(joined_shape)

				# Check for notes
				notes_file = f"ppt/notesSlides/notesSlide{idx}.xml"
				notes_text = ""
				if notes_file in pptx.namelist():
					try:
						n_xml = pptx.read(notes_file)
						n_tree = ET.fromstring(n_xml)
						n_tokens = [t.text for t in n_tree.iter(f"{{{ns_a}}}t") if t.text]
						notes_text = " ".join(n_tokens).strip()
					except Exception:
						pass

				slide_content_parts = []
				if slide_title:
					slide_content_parts.append(f"### {slide_title}")
				if slide_texts:
					slide_content_parts.extend(slide_texts)
				if notes_text and len(notes_text) > 10:
					slide_content_parts.append(f"_Speaker Notes:_ {notes_text}")

				slide_body = "\n".join(slide_content_parts).strip()
				if slide_body:
					slides.append({
						"slide_number": idx,
						"label": f"Slide {idx}" + (f": {slide_title}" if slide_title else ""),
						"title": slide_title,
						"text": slide_body,
					})

	except zipfile.BadZipFile:
		return {"text": "", "slides": [], "error": "Document is corrupted (invalid PPTX zip archive)."}
	except Exception as e:
		frappe.logger("ai_assessment").error(f"PPTX extraction failed on {file_path}: {e}")
		return {"text": "", "slides": [], "error": str(e)}

	text_blocks = []
	for s in slides:
		text_blocks.append(f"[{s['label']}]\n{s['text']}")

	combined_text = "\n\n".join(text_blocks).strip()
	return {
		"text": combined_text,
		"slides": slides,
		"error": None,
	}


def extract_raw_text(file_path: str) -> str:
	"""Route file by extension to appropriate extractor with robust error detection."""
	res = validate_and_extract_document(file_path)
	if res.get("error") and not res.get("text"):
		raise ValueError(res["error"])
	return res.get("text", "")


def validate_and_extract_document(file_path: str, use_cache: bool = True) -> dict:
	"""Unified document extractor for PDF, DOCX, PPTX, TXT, MD with validation and caching."""
	if not file_path or not os.path.exists(file_path):
		raise FileNotFoundError(f"File not found: {file_path}")

	if os.path.getsize(file_path) == 0:
		raise ValueError("Document is empty (0 bytes).")

	mtime = os.path.getmtime(file_path)
	cache_key = (file_path, mtime)
	if use_cache and cache_key in _DOC_EXTRACTION_CACHE:
		return _DOC_EXTRACTION_CACHE[cache_key]

	ext = os.path.splitext(file_path)[1].lower()

	if ext == ".pdf":
		res = extract_structured_pdf(file_path)
	elif ext == ".docx":
		res = extract_structured_docx(file_path)
	elif ext in (".pptx", ".ppt"):
		if ext == ".ppt":
			# Binary legacy ppt: attempt pptx zip or raise informative error
			try:
				res = extract_structured_pptx(file_path)
			except Exception:
				res = {"text": "", "error": "Legacy binary .ppt is unsupported. Please convert to modern .pptx format."}
		else:
			res = extract_structured_pptx(file_path)
	elif ext in (".txt", ".md", ".csv"):
		try:
			with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
				content = f.read().strip()
			res = {
				"text": content,
				"pages": [{"page_number": 1, "label": "Document", "text": content}],
				"tables": [],
				"error": None,
			}
		except Exception as e:
			res = {"text": "", "error": f"Failed to read text file: {e}"}
	elif ext in {".png", ".jpg", ".jpeg"}:
		text = extract_text_from_image(file_path)
		res = {
			"text": text,
			"pages": [{"page_number": 1, "label": "Image", "text": text}],
			"tables": [],
			"is_scanned": True if not text else False,
			"error": "Image file requires OCR to extract text." if not text else None,
		}
	else:
		raise ValueError(f"Unsupported file format '{ext}'. Supported formats: PDF, DOCX, PPTX, TXT, MD.")

	if use_cache and not res.get("error"):
		_DOC_EXTRACTION_CACHE[cache_key] = res

	return res


def parse_questions_from_text(raw_text: str, paper_meta: dict | None = None) -> list[dict]:
	"""Parse extracted raw text into structured question objects.
	Identifies questions, options, marks, sections, and question types.
	"""
	if not raw_text or not raw_text.strip():
		return []

	meta = paper_meta or {}
	paper_title = meta.get("title", "")
	exam_year = meta.get("examination_year") or meta.get("academic_year", "")
	course = meta.get("course", "")
	subject = meta.get("subject", "")
	paper_name = meta.get("name", "")

	questions = []
	lines = raw_text.splitlines()

	current_section = "General"
	current_q_num = None
	current_q_text = []
	current_marks = 1
	current_options = []
	current_type = "Short Answer"

	# Regular expressions for sections, questions, marks, options
	section_pattern = re.compile(
		r"^(SECTION\s*[-–:]*\s*[A-Z0-9]+|PART\s*[-–:]*\s*[A-Z0-9]+|GROUP\s*[-–:]*\s*[A-Z0-9]+)",
		re.IGNORECASE,
	)
	question_start_pattern = re.compile(
		r"^(?:(?:Q(?:uestion)?\.?\s*(\d+[a-z]?))|(\d{1,3})[\.\)\-]\s+)(.*)$",
		re.IGNORECASE,
	)
	marks_pattern = re.compile(
		r"\[\s*(\d+)\s*(?:marks?|m)?\s*\]|\(\s*(\d+)\s*(?:marks?|m)?\s*\)|=\s*(\d+)\s*marks?",
		re.IGNORECASE,
	)
	option_pattern = re.compile(
		r"^\s*[\(\[]?([a-dA-D1-4])[\)\]\.]\s+(.*)$"
	)

	def flush_question():
		nonlocal current_q_num, current_q_text, current_marks, current_options, current_type
		if not current_q_text:
			return

		full_text = " ".join(current_q_text).strip()
		# Clean extra spaces
		full_text = re.sub(r"\s+", " ", full_text)

		if len(full_text) < 5:
			return

		# Determine question type
		q_type = current_type
		lower = full_text.lower()
		if current_options:
			q_type = "Choices"
		elif "true or false" in lower or "true/false" in lower:
			q_type = "True or False"
		elif "fill in the blank" in lower or "____" in full_text:
			q_type = "Fill in the Blanks"
		elif any(w in lower for w in ["write a program", "code to", "algorithm for", "python program", "java program", "sql query", "function to"]):
			q_type = "Programming"
		elif current_marks >= 8 or any(w in lower for w in ["explain in detail", "discuss", "elaborate", "essay on"]):
			q_type = "Essay"
		elif current_marks >= 5:
			q_type = "Long Answer"
		else:
			q_type = "Short Answer"

		questions.append({
			"question_number": str(current_q_num or len(questions) + 1),
			"section": current_section,
			"question": full_text,
			"options": list(current_options),
			"marks": cint(current_marks) or 1,
			"type": q_type,
			"course": course,
			"subject": subject,
			"examination_year": exam_year,
			"paper_title": paper_title,
			"paper_name": paper_name,
		})

		current_q_text = []
		current_options = []
		current_marks = 1
		current_type = "Short Answer"

	for line in lines:
		trimmed = line.strip()
		if not trimmed:
			continue

		# Check section header
		sec_match = section_pattern.match(trimmed)
		if sec_match:
			flush_question()
			current_section = sec_match.group(1).upper()
			continue

		# Check if new question starts
		q_match = question_start_pattern.match(trimmed)
		if q_match:
			flush_question()
			q_num = q_match.group(1) or q_match.group(2)
			rest_of_line = q_match.group(3) or ""

			current_q_num = q_num
			# Check marks in this line
			m_match = marks_pattern.search(rest_of_line)
			if m_match:
				current_marks = cint(m_match.group(1) or m_match.group(2) or m_match.group(3) or 1)
				rest_of_line = marks_pattern.sub("", rest_of_line).strip()

			current_q_text = [rest_of_line] if rest_of_line else []
			continue

		# Check if line is an MCQ option
		opt_match = option_pattern.match(trimmed)
		if opt_match and current_q_text:
			opt_letter = opt_match.group(1)
			opt_text = opt_match.group(2).strip()
			current_options.append(f"{opt_letter}. {opt_text}")
			continue

		# Check for marks at end of sentence
		m_match = marks_pattern.search(trimmed)
		if m_match and current_q_text:
			current_marks = cint(m_match.group(1) or m_match.group(2) or m_match.group(3) or current_marks)
			trimmed = marks_pattern.sub("", trimmed).strip()

		# Continuation of existing question or instructions
		if current_q_text:
			current_q_text.append(trimmed)
		else:
			# Stray line before first question
			pass

	flush_question()

	# If pattern parsing extracted 0 or very few questions from substantial text,
	# split by paragraph or numbered lines as fallback
	if not questions and len(raw_text.strip()) > 50:
		paragraphs = [p.strip() for p in raw_text.split("\n\n") if len(p.strip()) > 15]
		for idx, para in enumerate(paragraphs, 1):
			# Skip obvious header info
			if any(h in para.lower() for h in ["university", "examination", "time: 3 hours", "max marks", "instructions:"]):
				continue
			questions.append({
				"question_number": str(idx),
				"section": "Section A",
				"question": para,
				"options": [],
				"marks": 2 if len(para) < 100 else 5,
				"type": "Short Answer" if len(para) < 100 else "Long Answer",
				"course": course,
				"subject": subject,
				"examination_year": exam_year,
				"paper_title": paper_title,
				"paper_name": paper_name,
			})

	return questions


def process_question_paper_document(paper_name: str) -> dict:
	"""Process an uploaded Previous Year Question Paper record.
	Extracts raw text, parses questions, computes checksum, and updates document.
	"""
	if not frappe.db.exists("Previous Year Question Papers", paper_name):
		return {"status": "error", "message": f"Question paper {paper_name} not found"}

	doc = frappe.get_doc("Previous Year Question Papers", paper_name)
	doc.ai_processing_status = "Processing"
	doc.error_message = None
	doc.save(ignore_permissions=True)
	frappe.db.commit()

	try:
		if not doc.attachment:
			raise ValueError("No attachment found on document")

		file_path = get_file_absolute_path(doc.attachment)
		if not file_path or not os.path.exists(file_path):
			raise FileNotFoundError(f"Attachment file not found at path: {file_path}")

		# Compute checksum
		doc.file_checksum = calculate_file_checksum(file_path)

		# Extract text
		raw_text = extract_raw_text(file_path)
		if not raw_text or not raw_text.strip():
			raise ValueError("Extracted text is empty. Document might be an unreadable image or password protected.")

		doc.extracted_text = raw_text

		# Parse structured questions
		paper_meta = {
			"name": doc.name,
			"title": doc.title,
			"examination_year": doc.examination_year or doc.academic_year,
			"academic_year": doc.academic_year,
			"course": doc.course,
			"subject": doc.subject,
		}
		questions = parse_questions_from_text(raw_text, paper_meta=paper_meta)

		doc.extracted_questions_json = json.dumps(questions, ensure_ascii=False)
		doc.extracted_questions_count = len(questions)
		doc.ai_processing_status = "Processed"
		doc.error_message = None
		doc.save(ignore_permissions=True)
		frappe.db.commit()

		return {
			"status": "success",
			"name": doc.name,
			"questions_count": len(questions),
			"checksum": doc.file_checksum,
		}

	except Exception as e:
		frappe.db.rollback()
		err_msg = str(e)
		frappe.logger("ai_assessment").error(f"Error processing paper {paper_name}: {err_msg}")
		
		# Update failure status
		doc.reload()
		doc.ai_processing_status = "Failed"
		doc.error_message = err_msg
		doc.save(ignore_permissions=True)
		frappe.db.commit()

		return {"status": "error", "message": err_msg}
