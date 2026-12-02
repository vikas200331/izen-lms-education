# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import json
import re
import frappe
from frappe import _
from frappe.utils import cint, escape_html, get_url
from frappe.utils.pdf import get_pdf


def format_solution_markdown_html(text: str) -> str:
	"""Formats textbook model solutions with headings, code snippets, and structured paragraphs."""
	if not text:
		return ""
	escaped = escape_html(text)

	# Format code blocks ```python ... ```
	def code_repl(m):
		code_content = m.group(1).strip()
		return f'<div class="code-container"><pre class="code-block"><code>{code_content}</code></pre></div>'

	escaped = re.sub(r'```(?:python|java|sql|javascript|bash|c|cpp)?\s*\n?(.*?)\n?```', code_repl, escaped, flags=re.DOTALL)

	# Format headings
	escaped = re.sub(r'###\s+([^\n<]+)', r'<div class="sol-heading">\1</div>', escaped)
	escaped = re.sub(r'##\s+([^\n<]+)', r'<div class="sol-heading-large">\1</div>', escaped)

	# Convert newlines to <br> outside code blocks
	parts = escaped.split('<div class="code-container">')
	result = [parts[0].replace('\n', '<br>')]
	for p in parts[1:]:
		subparts = p.split('</div>', 1)
		if len(subparts) == 2:
			result.append('<div class="code-container">' + subparts[0] + '</div>' + subparts[1].replace('\n', '<br>'))
		else:
			result.append(p)
	return "".join(result)


def get_paper_html(paper_doc_name: str, doc_type: str = "question_paper") -> str:
	"""Renders crisp, professional A4 printable HTML for:
	- "question_paper": Questions, instructions, marks, options (NO answers/solutions).
	- "answer_key": Concise answer key table for fast grading.
	- "detailed_solutions": Full step-by-step solutions, rubrics, and marking scheme.
	"""
	from lms.lms.ai.paper_audit import authorize_paper_access

	# Normalize UI alias doc_types
	dt_norm = (doc_type or "question_paper").strip().lower()
	if dt_norm == "paper":
		doc_type = "question_paper"
	elif dt_norm == "solutions":
		doc_type = "detailed_solutions"

	paper = authorize_paper_access(paper_doc_name, doc_type=doc_type, action="Previewed")

	# Parse sections and questions data
	sections = []
	for sec_row in paper.sections:
		q_list = []
		if sec_row.questions_data:
			try:
				q_list = json.loads(sec_row.questions_data)
			except Exception:
				q_list = []
		sections.append(
			{
				"section_name": sec_row.section_name,
				"title": sec_row.title,
				"instructions": sec_row.instructions,
				"question_type": sec_row.question_type,
				"marks_per_question": sec_row.marks_per_question,
				"total_marks": sec_row.total_marks,
				"questions": q_list,
			}
		)

	# School info
	school_name = paper.school_name or "Izensphere International School"
	school_logo = paper.school_logo
	if school_logo and not school_logo.startswith("http"):
		school_logo = get_url(school_logo)

	doc_title_map = {
		"question_paper": "QUESTION PAPER",
		"answer_key": "OFFICIAL ANSWER KEY",
		"detailed_solutions": "DETAILED SOLUTIONS & MARKING SCHEME",
	}
	subtitle = doc_title_map.get(doc_type, "EXAMINATION")

	# Instructions HTML
	instr_lines = [i.strip() for i in (paper.instructions or "").split("\n") if i.strip()]
	instructions_html = "".join([f"<li>{escape_html(line)}</li>" for line in instr_lines])

	# Render sections HTML
	sections_html = ""
	for sec in sections:
		sec_header = f"""
		<div class="section-container">
			<div class="section-header">
				<span class="section-title">{escape_html(sec['section_name'])}: {escape_html(sec['title'] or '')}</span>
				<span class="section-marks">[{sec['total_marks']} Marks]</span>
			</div>
			{f"<div class='section-instructions'>{escape_html(sec['instructions'])}</div>" if sec['instructions'] else ""}
			<div class="questions-list">
		"""

		questions_inner = ""
		for q in sec["questions"]:
			q_num = q.get("question_number", "")
			q_text = escape_html(q.get("question", ""))
			q_marks = q.get("marks", 1)

			options_html = ""
			if q.get("options") and sec["question_type"] in ("MCQ", "Mixed", "True/False"):
				opt_items = "".join(
					[
						f"<div class='option-item'><span class='opt-marker'>{chr(65 + o_idx)}.</span> {escape_html(opt)}</div>"
						for o_idx, opt in enumerate(q["options"])
					]
				)
				options_html = f"<div class='options-grid'>{opt_items}</div>"

			# Internal Choice "OR" question
			or_html = ""
			if q.get("internal_choice_question"):
				or_q = q["internal_choice_question"]
				or_html = f"""
				<div class="or-separator">--- OR ---</div>
				<div class="or-question">
					<div class="q-row">
						<span class="q-text">{escape_html(or_q.get('question', ''))}</span>
					</div>
				</div>
				"""

			# Answer Key / Solution snippets
			answer_snippet = ""
			if doc_type == "answer_key":
				ans = q.get("correct_answer") or "See Marking Scheme"
				detail = q.get("answer_key_detail") or q.get("solution") or "Credit according to technical accuracy."

				or_ans_snippet = ""
				if q.get("internal_choice_question"):
					or_q = q["internal_choice_question"]
					or_ans = or_q.get("correct_answer") or "See Marking Scheme"
					or_detail = or_q.get("answer_key_detail") or or_q.get("solution") or ""
					or_ans_snippet = f"""
					<div class="or-answer-box">
						<div class="or-badge">OR Alternative Answer Key & Marking Scheme:</div>
						<div style="margin: 2px 0;"><strong>Correct Answer:</strong> <span style="font-weight: 600; color: #052e16;">{escape_html(str(or_ans))}</span></div>
						<div class="rubric-box">
							<strong style="color: #166534; text-transform: uppercase; font-size: 7.5pt; letter-spacing: 0.5px;">Marking Scheme & Evaluation Rubric ({q_marks} Mark{'s' if q_marks > 1 else ''}):</strong><br>
							{escape_html(str(or_detail)).replace(chr(10), '<br>')}
						</div>
					</div>
					"""

				answer_snippet = f"""
				<div class="answer-box">
					<div style="margin-bottom: 4px;">
						<span class="badge-answer-key">Official Answer Key</span>
						<strong style="margin-left: 6px; color: #166534;">Correct Answer:</strong> <span style="font-weight: 600; color: #052e16;">{escape_html(str(ans))}</span>
					</div>
					<div class="rubric-box">
						<strong style="color: #166534; text-transform: uppercase; font-size: 7.5pt; letter-spacing: 0.5px;">Point-by-Point Marking Rubric ({q_marks} Mark{'s' if q_marks > 1 else ''}):</strong><br>
						{escape_html(str(detail)).replace(chr(10), '<br>')}
					</div>
					{or_ans_snippet}
				</div>
				"""
			elif doc_type == "detailed_solutions":
				ans = q.get("correct_answer") or ""
				sol = q.get("solution") or q.get("explanation") or "Step-by-step solution not provided."
				rubric = q.get("answer_key_detail") or ""

				or_sol_snippet = ""
				if q.get("internal_choice_question"):
					or_q = q["internal_choice_question"]
					or_ans = or_q.get("correct_answer") or ""
					or_sol = or_q.get("solution") or or_q.get("explanation") or ""
					or_rubric = or_q.get("answer_key_detail") or ""
					or_sol_snippet = f"""
					<div class="or-solution-box">
						<div class="or-sol-badge">OR Alternative Step-by-Step Model Solution:</div>
						{f'<div style="margin: 2px 0;"><strong>OR Answer:</strong> <span style="font-weight: 600; color: #0369a1;">{escape_html(str(or_ans))}</span></div>' if or_ans else ''}
						<div class="sol-steps" style="margin-top: 4px; font-size: 8.5pt; color: #0f172a; line-height: 1.45; background: #ffffff; padding: 8px 12px; border-radius: 4px; border: 1px solid #bae6fd;">
							<div style="color: #0369a1; font-weight: bold; text-transform: uppercase; font-size: 8pt; letter-spacing: 0.5px; margin-bottom: 4px; border-bottom: 1px solid #e0f2fe; padding-bottom: 2px;">
								Step-by-Step Model Answer ({q_marks} Mark{'s' if q_marks > 1 else ''}):
							</div>
							{format_solution_markdown_html(str(or_sol))}
						</div>
						{f'''<div class="rubric-box" style="margin-top: 5px;">
							<strong style="color: #166534; text-transform: uppercase; font-size: 7.5pt; letter-spacing: 0.5px;">Examiner's Step-Wise Marking Rubric:</strong><br>
							{escape_html(str(or_rubric)).replace(chr(10), '<br>')}
						</div>''' if or_rubric else ''}
					</div>
					"""

				answer_snippet = f"""
				<div class="solution-box">
					<div style="margin-bottom: 4px;">
						<span class="badge-solution">Comprehensive Model Solution</span>
						{f'<strong style="margin-left: 6px; color: #0369a1;">Definitive Answer:</strong> <span style="font-weight: 600; color: #0c4a6e;">{escape_html(str(ans))}</span>' if ans else ''}
					</div>
					<div class="sol-steps" style="margin-top: 5px; font-size: 8.5pt; color: #0f172a; line-height: 1.45; background: #ffffff; padding: 8px 12px; border-radius: 4px; border: 1px solid #bae6fd;">
						<div style="color: #0369a1; font-weight: bold; text-transform: uppercase; font-size: 8pt; letter-spacing: 0.5px; margin-bottom: 4px; border-bottom: 1px solid #e0f2fe; padding-bottom: 2px;">
							Step-by-Step Model Answer ({q_marks} Mark{'s' if q_marks > 1 else ''}):
						</div>
						{format_solution_markdown_html(str(sol))}
					</div>
					{f'''<div class="rubric-box" style="margin-top: 5px;">
						<strong style="color: #166534; text-transform: uppercase; font-size: 7.5pt; letter-spacing: 0.5px;">Examiner's Step-Wise Marking Rubric:</strong><br>
						{escape_html(str(rubric)).replace(chr(10), '<br>')}
					</div>''' if rubric else ''}
					{or_sol_snippet}
				</div>
				"""

			img_url = q.get("image_url") or q.get("diagram_url") or ""
			img_html = (
				f'<div class="q-image" style="margin: 8px 0 10px 24px;">'
				f'<img src="{escape_html(img_url)}" alt="Question Diagram" '
				f'style="max-width: 420px; max-height: 240px; border: 1px solid #cbd5e1; border-radius: 6px; page-break-inside: avoid;" />'
				f'</div>'
				if img_url
				else ""
			)

			questions_inner += f"""
			<div class="question-item">
				<div class="q-header">
					<span class="q-num">Q{q_num}.</span>
					<span class="q-text">{q_text}</span>
					<span class="q-marks">({q_marks} Mark{'s' if q_marks > 1 else ''})</span>
				</div>
				{img_html}
				{options_html}
				{or_html}
				{answer_snippet}
			</div>
			"""

		sections_html += sec_header + questions_inner + "</div></div>"

	# Build full HTML document with print styling
	html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>{escape_html(paper.title)} - {subtitle}</title>
<style>
	@page {{
		size: A4;
		margin: 15mm 15mm 18mm 15mm;
		@bottom-right {{
			content: "Page " counter(page) " of " counter(pages);
			font-size: 8pt;
			color: #666;
		}}
		@bottom-left {{
			content: "Izensphere LMS Assessment System";
			font-size: 8pt;
			color: #666;
		}}
	}}
	body {{
		font-family: 'Helvetica Neue', Arial, sans-serif;
		color: #1a1a1a;
		line-height: 1.45;
		font-size: 10pt;
		margin: 0;
		padding: 0;
	}}
	.header-table {{
		width: 100%;
		border-collapse: collapse;
		margin-bottom: 12px;
		border-bottom: 2px solid #222;
		padding-bottom: 8px;
	}}
	.school-name {{
		font-size: 16pt;
		font-weight: bold;
		text-align: center;
		letter-spacing: 0.5px;
		color: #111;
		margin: 0;
	}}
	.exam-title {{
		font-size: 13pt;
		font-weight: 600;
		text-align: center;
		margin: 3px 0 2px 0;
		color: #2b2b2b;
	}}
	.doc-subtitle {{
		font-size: 10pt;
		font-weight: bold;
		text-align: center;
		color: #0d5257;
		text-transform: uppercase;
		letter-spacing: 1px;
		margin-bottom: 6px;
	}}
	.meta-table {{
		width: 100%;
		border-collapse: collapse;
		font-size: 9pt;
		margin-top: 6px;
		margin-bottom: 10px;
	}}
	.meta-table td {{
		padding: 3px 6px;
		vertical-align: top;
	}}
	.instructions-box {{
		border: 1px solid #ddd;
		background: #fbfbfb;
		padding: 8px 12px;
		margin-bottom: 16px;
		border-radius: 4px;
		font-size: 8.5pt;
	}}
	.instructions-box h4 {{
		margin: 0 0 4px 0;
		font-size: 9pt;
		text-transform: uppercase;
		color: #333;
	}}
	.instructions-box ul {{
		margin: 0;
		padding-left: 18px;
	}}
	.section-container {{
		margin-bottom: 18px;
		page-break-inside: auto;
	}}
	.section-header {{
		background: #f0f4f8;
		border-top: 1.5px solid #0d5257;
		border-bottom: 1.5px solid #0d5257;
		padding: 4px 8px;
		font-weight: bold;
		font-size: 10pt;
		display: flex;
		justify-content: space-between;
		margin-bottom: 8px;
		page-break-after: avoid;
	}}
	.section-title {{
		color: #0d5257;
	}}
	.section-marks {{
		float: right;
		font-weight: bold;
	}}
	.section-instructions {{
		font-style: italic;
		font-size: 8.5pt;
		margin-bottom: 8px;
		color: #555;
	}}
	.question-item {{
		margin-bottom: 12px;
		page-break-inside: avoid;
	}}
	.q-header {{
		width: 100%;
		display: table;
	}}
	.q-num {{
		display: table-cell;
		width: 32px;
		font-weight: bold;
		vertical-align: top;
	}}
	.q-text {{
		display: table-cell;
		vertical-align: top;
	}}
	.q-marks {{
		display: table-cell;
		width: 60px;
		text-align: right;
		font-weight: 600;
		color: #444;
		vertical-align: top;
	}}
	.options-grid {{
		margin: 4px 0 6px 32px;
	}}
	.option-item {{
		font-size: 9pt;
		margin-bottom: 2px;
	}}
	.opt-marker {{
		font-weight: bold;
		margin-right: 4px;
	}}
	.or-separator {{
		text-align: center;
		font-weight: bold;
		font-size: 8.5pt;
		margin: 6px 0;
		color: #777;
	}}
	.or-question {{
		margin-left: 32px;
	}}
	.answer-box {{
		margin: 6px 0 6px 32px;
		background: #f0fdf4;
		border: 1px solid #bbf7d0;
		border-left: 4px solid #16a34a;
		border-radius: 4px;
		padding: 6px 10px;
		font-size: 9pt;
	}}
	.solution-box {{
		margin: 8px 0 8px 32px;
		background: #f8fafc;
		border: 1px solid #bae6fd;
		border-left: 4px solid #0284c7;
		border-radius: 4px;
		padding: 8px 12px;
		font-size: 9pt;
	}}
	.badge-answer-key {{
		background: #16a34a;
		color: #ffffff;
		padding: 2px 6px;
		border-radius: 3px;
		font-weight: bold;
		font-size: 7.5pt;
		text-transform: uppercase;
		letter-spacing: 0.5px;
	}}
	.badge-solution {{
		background: #0284c7;
		color: #ffffff;
		padding: 2px 6px;
		border-radius: 3px;
		font-weight: bold;
		font-size: 7.5pt;
		text-transform: uppercase;
		letter-spacing: 0.5px;
	}}
	.rubric-box {{
		margin-top: 5px;
		font-size: 8pt;
		color: #14532d;
		line-height: 1.4;
		background: #ffffff;
		padding: 6px 10px;
		border-radius: 4px;
		border: 1px solid #bbf7d0;
	}}
	.or-badge {{
		font-weight: bold;
		color: #166534;
		font-size: 8pt;
		text-transform: uppercase;
		letter-spacing: 0.5px;
		margin-bottom: 3px;
	}}
	.or-sol-badge {{
		font-weight: bold;
		color: #0369a1;
		font-size: 8pt;
		text-transform: uppercase;
		letter-spacing: 0.5px;
		margin-bottom: 3px;
	}}
	.or-answer-box {{
		margin-top: 8px;
		padding-top: 6px;
		border-top: 1px dashed #86efac;
	}}
	.or-solution-box {{
		margin-top: 10px;
		padding-top: 8px;
		border-top: 1px dashed #7dd3fc;
	}}
	.code-container {{
		margin: 6px 0;
	}}
	.code-block {{
		background: #0f172a;
		color: #f8fafc;
		padding: 8px 12px;
		border-radius: 4px;
		font-family: 'Courier New', Courier, monospace;
		font-size: 8pt;
		line-height: 1.35;
		white-space: pre-wrap;
		word-break: break-all;
		margin: 0;
	}}
	.sol-heading {{
		font-weight: bold;
		color: #0369a1;
		font-size: 8.5pt;
		margin: 6px 0 2px 0;
		text-transform: uppercase;
		border-bottom: 1px solid #e0f2fe;
		padding-bottom: 2px;
	}}
	.sol-heading-large {{
		font-weight: bold;
		color: #0c4a6e;
		font-size: 9pt;
		margin: 8px 0 3px 0;
		text-transform: uppercase;
	}}
	.candidate-box-table {{
		width: 100%;
		border: 1.5px solid #222;
		border-collapse: collapse;
		margin-bottom: 12px;
		font-size: 8.5pt;
	}}
	.candidate-box-table td {{
		padding: 5px 8px;
		border: 1px solid #bbb;
		vertical-align: middle;
	}}
	.confidential-banner {{
		background: #fee2e2;
		color: #991b1b;
		border: 1px solid #f87171;
		padding: 6px 10px;
		text-align: center;
		font-size: 8.5pt;
		font-weight: bold;
		letter-spacing: 0.8px;
		border-radius: 4px;
		margin-bottom: 12px;
		text-transform: uppercase;
	}}
	.solutions-banner {{
		background: #e0f2fe;
		color: #0369a1;
		border: 1px solid #38bdf8;
		padding: 6px 10px;
		text-align: center;
		font-size: 8.5pt;
		font-weight: bold;
		letter-spacing: 0.8px;
		border-radius: 4px;
		margin-bottom: 12px;
		text-transform: uppercase;
	}}
	.sol-ans {{
		color: #0288d1;
		font-weight: bold;
		margin-bottom: 3px;
	}}
	.sol-steps {{
		color: #333;
		line-height: 1.4;
	}}
	.watermark {{
		position: fixed;
		top: 45%;
		left: 20%;
		font-size: 60pt;
		color: rgba(200, 200, 200, 0.15);
		transform: rotate(-35deg);
		z-index: -100;
		text-transform: uppercase;
		pointer-events: none;
	}}
</style>
</head>
<body>

<div class="watermark">IZENSPHERE</div>

<table class="header-table">
	<tr>
		{f"<td style='width: 70px;'><img src='{school_logo}' style='max-width: 65px; max-height: 65px;'></td>" if school_logo else ""}
		<td style="text-align: center;">
			<div class="school-name">{escape_html(school_name)}</div>
			<div class="exam-title">{escape_html(paper.title)}</div>
			<div class="doc-subtitle">{subtitle}</div>
		</td>
	</tr>
</table>

{'''
<div class="confidential-banner">
	CONFIDENTIAL — OFFICIAL EVALUATION SCHEME & ANSWER KEY FOR EXAMINERS ONLY
</div>
''' if doc_type == "answer_key" else ""}

{'''
<div class="solutions-banner">
	COMPREHENSIVE PEDAGOGICAL MODEL SOLUTIONS & STEP-WISE MARKING RUBRICS
</div>
''' if doc_type == "detailed_solutions" else ""}

<table class="meta-table">
	<tr>
		<td><strong>Class / Batch:</strong> {escape_html(paper.class_level or '')}{f" (Batch: {escape_html(paper.batch)})" if getattr(paper, 'batch', None) and paper.batch != paper.class_level else ""}</td>
		<td><strong>Subject:</strong> {escape_html(paper.subject or '')}</td>
		<td style="text-align: right;"><strong>Academic Year:</strong> {escape_html(paper.academic_year or '2026-27')}</td>
	</tr>
	<tr>
		<td><strong>Duration:</strong> {escape_html(paper.duration or '3 Hours')}</td>
		<td><strong>Date:</strong> {escape_html(str(paper.examination_date or ''))}</td>
		<td style="text-align: right;"><strong>Maximum Marks:</strong> {paper.total_marks}</td>
	</tr>
</table>

{'''
<table class="candidate-box-table">
	<tr>
		<td style="width: 50%;"><strong>Candidate Roll No:</strong> ________________________</td>
		<td style="width: 50%;"><strong>Candidate Name:</strong> ________________________</td>
	</tr>
	<tr>
		<td><strong>Examination Center:</strong> ____________________</td>
		<td><strong>Invigilator Signature:</strong> ________________</td>
	</tr>
</table>
''' if doc_type == "question_paper" else ""}

{f'''
<div class="instructions-box">
	<h4>General Instructions:</h4>
	<ul>
		{instructions_html}
	</ul>
</div>
''' if instructions_html else ""}

<div class="paper-content">
	{sections_html}
</div>

</body>
</html>
"""
	return html


def generate_paper_pdf_file(paper_doc_name: str, doc_type: str = "question_paper") -> bytes:
	"""Generates binary PDF data using Frappe's PDF renderer."""
	html = get_paper_html(paper_doc_name, doc_type=doc_type)
	options = {
		"page-size": "A4",
		"margin-top": "15mm",
		"margin-bottom": "18mm",
		"margin-left": "15mm",
		"margin-right": "15mm",
		"encoding": "UTF-8",
		"no-outline": None,
	}
	return get_pdf(html, options=options)

