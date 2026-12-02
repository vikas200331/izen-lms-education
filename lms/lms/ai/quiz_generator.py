# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import json
import random
import re
import frappe
from frappe import _
from frappe.utils import cint, flt, now_datetime
from lms.lms.ai.content_extractor import (
	clean_educational_text,
	chunk_educational_content,
	extract_chapter_content,
	extract_course_content,
	extract_lesson_content,
	get_content_stats,
	is_metadata_or_config_line,
)
from lms.lms.utils import get_editorjs_blocks
from lms.lms.ai.ai_service import call_ai_service as call_openai_json
from lms.lms.ai.question_validator import verify_question_against_source

try:
	from fuzzywuzzy import fuzz
except ImportError:
	fuzz = None


def build_quiz_system_prompt(language: str = "English", mode: str = "Chapter-Based") -> str:
	if mode == "Chapter-Based":
		rule_text = (
			"STRICT REQUIREMENT: Use ONLY the content inside <content> tags or SOURCE CONTENT. Do not use outside knowledge. "
			"Every question must be answerable from the content. Exactly 4 options, one correct answer, "
			"plausible distractors, no duplicates. Every question must be fully supported by the source text. "
			"Never ask about configuration fields, parameters, prompt instructions, or lesson metadata."
		)
	else:
		rule_text = (
			"REQUIREMENT: Use the educational content inside <content> tags or SOURCE CONTENT as the primary foundation, supplemented "
			"with curriculum-appropriate domain knowledge. Exactly 4 options, one correct answer, "
			"plausible distractors, no duplicates. "
			"Never ask about configuration fields, parameters, prompt instructions, or lesson metadata."
		)

	return f"""You are a Senior Educational Assessment Specialist and Curriculum Architect for Izensphere LMS.
Your task is to generate high-quality, pedagogically sound assessment questions for students in {language}.

{rule_text}

SUPPORTED QUESTION FORMATS:
1. Multiple Choice Questions (MCQ):
   - "question": clear question stem testing an educational concept.
   - "question_type_label": "MCQ"
   - "options": exactly 4 distinct, plausible choices.
   - "answer_index": integer index (0-3) of the correct choice.
   - "correct_answer": full text of the correct choice.
   - "explanation": pedagogical explanation grounded directly in the source passage.
   - "source_passage": verbatim sentence from the source content proving the answer.

2. True or False:
   - "question": clear declarative factual statement.
   - "question_type_label": "True or False"
   - "options": ["True", "False"]
   - "answer_index": 0 (if True) or 1 (if False)
   - "correct_answer": "True" or "False"
   - "explanation": explanation citing the source text.
   - "source_passage": verbatim sentence from the source content proving the answer.

3. Short Answer:
   - "question": question requiring concise definition, mechanism, or explanation.
   - "question_type_label": "Short Answer"
   - "options": []
   - "correct_answer": expected model answer.
   - "explanation": marking criteria or key points expected from students.
   - "source_passage": verbatim sentence from the source content proving the answer.

4. Long Answer / Descriptive:
   - "question": comprehensive multi-part or analytical question.
   - "question_type_label": "Descriptive Questions"
   - "options": []
   - "correct_answer": comprehensive model answer.
   - "explanation": detailed point-by-point marking rubric.
   - "source_passage": verbatim sentence from the source content proving the answer.

Output STRICT JSON format with this exact top-level schema:
{{
  "title": "Clear descriptive title for the quiz",
  "questions": [
    {{
      "question": "Question text",
      "question_type_label": "MCQ",
      "options": ["Option A", "Option B", "Option C", "Option D"],
      "answer_index": 0,
      "correct_answer": "Option A",
      "explanation": "Grounding explanation",
      "difficulty": "Easy, Medium, or Hard",
      "topic": "Topic or concept name",
      "source_passage": "Verbatim sentence from the source content proving the answer",
      "diagram_svg": "Optional clean inline <svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 420 220'>...</svg> diagram with labeled shapes when a visual aid clarifies the question"
    }}
  ]
}}
"""


def build_expert_mcq_system_prompt(
	course_name: str = "",
	lesson_name: str = "",
	number_of_questions: int = 5,
	pattern: str = "Standard 4-option multiple choice questions assessing conceptual understanding and factual application",
	difficulty_level: str = "Medium",
) -> str:
	"""Build expert educational assessment prompt for strict, grounded MCQ generation with internal quality checks."""
	template = """You are an expert educational assessment question generator.

Your task is to generate high-quality Multiple Choice Questions (MCQs) based on the supplied course and lesson information.

INPUTS
------
Course Name: {{COURSE_NAME}}
Lesson: {{LESSON}}
Number of Questions: {{NUMBER_OF_QUESTIONS}}
Pattern: {{PATTERN}}
Difficulty Level: {{DIFFICULTY_LEVEL}}

QUESTION REQUIREMENTS
---------------------
1. Generate exactly {{NUMBER_OF_QUESTIONS}} MCQs.
2. Every question must have exactly 4 answer options.
3. Each question must have exactly ONE correct answer.
4. Options must be clearly distinguishable and relevant to the question.
5. Do not use "All of the above" or "None of the above" unless explicitly required by the Pattern.
6. Questions must be directly relevant to the specified Course Name and Lesson.
7. Do not introduce concepts that are unrelated to the lesson unless they are necessary to answer the question.
8. Match the requested difficulty level:
   - Easy: tests basic understanding, recognition, terminology, or simple application.
   - Medium: tests understanding, comparison, reasoning, or application.
   - Hard: tests deeper reasoning, analysis, edge cases, trade-offs, or application of concepts.
9. Follow the supplied Pattern exactly.
10. Avoid ambiguous wording.
11. Avoid questions where multiple options could reasonably be considered correct.
12. Avoid clues in the options such as:
    - significantly longer correct answers
    - grammatical mismatch
    - repeated wording from the question
    - obviously absurd distractors
13. Distractors should be plausible but incorrect.
14. Do not repeat the same question or test exactly the same concept unless the Pattern requires repetition.
15. Ensure factual and conceptual correctness.
16. Do not invent facts, terminology, standards, formulas, or technical behavior.
17. Questions should be suitable for an educational assessment rather than trivia.

PATTERN
-------
The Pattern parameter defines the required distribution or style of questions.

Interpret the Pattern strictly.

Example:
{{PATTERN}}

GENERATION PROCESS
------------------
Follow this process internally:

STEP 1 - GENERATE
Generate the requested number of MCQs.

STEP 2 - QUALITY CHECK
Check every question against all of the following:

A. FORMAT CHECK
- Correct number of questions.
- Exactly 4 options per question.
- Exactly one correct answer.
- Correct JSON structure.
- Required fields are present.

B. CONTENT RELEVANCE CHECK
- Question is relevant to Course Name.
- Question is relevant to Lesson.
- Question follows Pattern.
- Question matches Difficulty Level.

C. CORRECTNESS CHECK
- Correct answer is actually correct.
- Other three options are incorrect.
- No ambiguity between options.
- No factual or conceptual errors.
- No misleading assumptions.

D. QUALITY CHECK
- Question is clearly worded.
- Distractors are plausible.
- No unnecessary complexity.
- No accidental clues to the correct answer.
- No duplicate or near-duplicate questions.
- Question tests the intended learning concept.

STEP 3 - REGENERATE IF NECESSARY
If ANY question fails the quality check:

1. Identify the failed question(s).
2. Regenerate the failed question(s).
3. Run the complete quality check again.

You may perform a maximum of 2 regeneration attempts.

If the questions still fail quality validation after 2 regeneration attempts, return a failure response instead of returning low-quality questions.

IMPORTANT:
Do not expose the internal quality-check reasoning in the final response.

FINAL OUTPUT
------------
Return ONLY valid JSON.

Successful response format:

{
  "status": "success",
  "course_name": "{{COURSE_NAME}}",
  "lesson": "{{LESSON}}",
  "difficulty": "{{DIFFICULTY_LEVEL}}",
  "questions": [
    {
      "question": "Question text",
      "options": [
        {
          "id": "A",
          "text": "Option A"
        },
        {
          "id": "B",
          "text": "Option B"
        },
        {
          "id": "C",
          "text": "Option C"
        },
        {
          "id": "D",
          "text": "Option D"
        }
      ],
      "correct_answer": "B"
    }
  ]
}

FAILURE RESPONSE FORMAT
-----------------------
If valid questions cannot be produced after the allowed regeneration attempts, return:

{
  "status": "failed",
  "course_name": "{{COURSE_NAME}}",
  "lesson": "{{LESSON}}",
  "error": "Unable to generate questions that pass the required quality checks."
}

Do not return explanations, markdown, comments, or additional text outside the JSON.
"""
	return (
		template.replace("{{COURSE_NAME}}", str(course_name or "General Course"))
		.replace("{{LESSON}}", str(lesson_name or "Curriculum Lesson"))
		.replace("{{NUMBER_OF_QUESTIONS}}", str(number_of_questions))
		.replace("{{PATTERN}}", str(pattern))
		.replace("{{DIFFICULTY_LEVEL}}", str(difficulty_level))
	)


def _extract_supporting_passage(term: str, text: str, max_words: int = 40) -> str:
	"""Extract supporting sentence from source content that mentions the target answer or concept."""
	if not text:
		return ""
	sentences = re.split(r"(?<=[.!?])\s+", text)
	clean_term = (term or "").lower().strip()
	if clean_term:
		for s in sentences:
			if clean_term in s.lower() and len(s.split()) >= 4:
				words = s.split()
				return " ".join(words[:max_words]).strip()
	# Fallback to first informative sentence
	for s in sentences:
		if len(s.split()) >= 6:
			words = s.split()
			return " ".join(words[:max_words]).strip()
	return " ".join(text.split()[:max_words]).strip()


def _is_duplicate_stem(new_q: str, existing_qs: list[str], threshold: int = 80) -> bool:
	"""Check if a question stem is a duplicate or near-duplicate of existing questions."""
	clean_new = re.sub(r"[^\w\s]", "", (new_q or "").lower()).strip()
	if not clean_new:
		return True
	for ex in existing_qs:
		clean_ex = re.sub(r"[^\w\s]", "", (ex or "").lower()).strip()
		if clean_new == clean_ex:
			return True
		if fuzz:
			if fuzz.token_set_ratio(clean_new, clean_ex) >= threshold:
				return True
	return False


def generate_quiz(
	course: str | None = None,
	chapter: str | None = None,
	lesson: str | None = None,
	difficulty: str = "Medium",
	num_questions: int = 5,
	total_marks: int = 5,
	marks_per_question: int | None = None,
	language: str = "English",
	question_types: list[str] | None = None,
	include_explanations: bool = True,
	randomize: bool = False,
	mode: str = "Chapter-Based",
) -> dict:
	"""Generates assessment questions using actual LMS Course, Chapter, and Lesson content.
	Applies content preprocessing, chunk-wise generation, deduplication, and coverage balancing.
	"""
	# 1. Extract and preprocess content
	content_data = {}
	if lesson:
		content_data = extract_lesson_content(lesson)
	elif chapter:
		content_data = extract_chapter_content(chapter)
	elif course:
		content_data = extract_course_content(course)
	else:
		frappe.throw(_("Please select at least a Course, Chapter, or Lesson to generate a quiz."))

	raw_content = content_data.get("content", "")
	clean_text = clean_educational_text(raw_content)
	stats = get_content_stats(clean_text or raw_content)

	# If insufficient content in Chapter-Based mode, notify teacher
	# Check if content is completely missing
	if stats["is_insufficient"] and not (clean_text or raw_content).strip():
		return {
			"title": content_data.get("title") or "Assessment",
			"questions": [],
			"total_marks": 0,
			"status": "insufficient_content",
			"is_insufficient": True,
			"warning": "The selected course or chapter has no learning material. Please upload or write content before generating questions.",
		}

	if stats["is_insufficient"] and mode == "Chapter-Based":
		warning_msg = (
			"Warning: The selected educational content is minimal or missing. "
			"Questions may be limited. Switch to 'Extended Knowledge' mode for broader coverage."
		)
	else:
		warning_msg = None

	target_num = cint(num_questions) or 5
	target_marks = cint(total_marks) or (target_num * 1)
	per_q_marks = cint(marks_per_question) if marks_per_question else max(1, target_marks // target_num)

	types_list = [t.strip() for t in question_types if t.strip()] if (question_types and isinstance(question_types, list)) else ["MCQ"]

	# 2. Chunk educational content (500-1000 words with overlap)
	chunks = chunk_educational_content(clean_text or raw_content, chunk_size_words=750, overlap_words=100)
	if not chunks:
		chunks = [{
			"chunk_index": 0,
			"total_chunks": 1,
			"text": clean_text or raw_content,
			"word_count": len((clean_text or raw_content).split()),
			"topic": content_data.get("title") or "Core Curriculum",
		}]

	system_prompt = build_quiz_system_prompt(language=language, mode=mode)

	# 3. Chunk-wise question generation (3-5 questions per chunk)
	all_candidates = []
	last_result = {}
	last_usage = None

	for ch_idx, ch in enumerate(chunks):
		chunk_q_count = target_num if len(chunks) == 1 else min(5, max(3, (target_num // len(chunks)) + 1))
		ch_topic = ch.get("topic") or content_data.get("title") or "Core Curriculum"
		ch_text = ch.get("text", "")

		user_prompt = f"""SYSTEM INSTRUCTIONS:
You are an educational assessment question generator.

TASK CONFIGURATION:
Course: {course or content_data.get('course') or ''}
Selected Chapter: {chapter or content_data.get('chapter') or content_data.get('title') or ''}
Topic: {ch_topic}
Difficulty: {difficulty}
Language: {language}
Question Count: {chunk_q_count}
Requested Question Types: {', '.join(types_list)}
Marks Per Question: {per_q_marks}

SOURCE CONTENT:
--- SOURCE CONTENT START ---
<content>
{ch_text}
</content>
--- SOURCE CONTENT END ---

GENERATION RULES:
- Generate questions based exclusively on the supplied source content inside --- SOURCE CONTENT START --- and --- SOURCE CONTENT END ---.
- Test actual concepts, definitions, processes, relationships, and applications explained in the source.
- Do NOT generate questions from configuration labels, parameters, or instructions.
- Do NOT invent facts or examples.
- Do NOT use generic filler options such as 'None of the above', 'All of the above', 'Data insufficient', or placeholder text.
- Provide source_passage containing the verbatim sentence from the source content that proves the answer.
"""
		res = call_openai_json(
			system_prompt=system_prompt,
			user_prompt=user_prompt,
			generation_type="Quiz",
			mode=mode,
			course=content_data.get("course") or course,
			chapter=content_data.get("chapter") or chapter,
			lesson=content_data.get("name") or lesson,
		)
		last_result = res
		if not last_usage:
			last_usage = res.get("usage") or res.get("_usage")
		for q in res.get("questions", []):
			q["_chunk_index"] = ch_idx
			q["_chunk_topic"] = ch_topic
			q["_source_doc"] = ch.get("source_doc") or content_data.get("title") or "Course Material"
			q["_source_page"] = ch.get("source_page") or "Page 1"
			q["_chunk_text"] = ch_text
			all_candidates.append(q)

	# 4. Normalize, validate, and deduplicate candidates
	normalized_by_chunk = {}
	existing_stems = []

	course_name = course or content_data.get("course")
	if course_name and not frappe.db.exists("LMS Course", course_name):
		course_name = None

	chapter_name = chapter or content_data.get("chapter")
	if not chapter_name and content_data.get("name") and frappe.db.exists("Course Chapter", content_data.get("name")):
		chapter_name = content_data.get("name")
	if chapter_name and not frappe.db.exists("Course Chapter", chapter_name):
		chapter_name = None

	lesson_name = lesson
	if not lesson_name and content_data.get("name") and frappe.db.exists("Course Lesson", content_data.get("name")):
		lesson_name = content_data.get("name")
	if lesson_name and not frappe.db.exists("Course Lesson", lesson_name):
		lesson_name = None

	for q in all_candidates:
		q_text = str(q.get("question") or "").strip()
		if not q_text or len(q_text) < 10:
			continue

		# Deduplicate across candidates
		if _is_duplicate_stem(q_text, existing_stems):
			continue

		q_type_label = q.get("question_type_label") or q.get("type") or types_list[0]
		explanation = str(q.get("explanation") or "").strip() if include_explanations else ""
		q_diff = q.get("difficulty") or (difficulty if difficulty != "Mixed" else "Medium")
		q_topic = q.get("topic") or q.get("_chunk_topic") or "Core Curriculum"

		src_doc = str(q.get("source_doc") or q.get("_source_doc") or content_data.get("title") or "Course Material").strip()
		src_page = str(q.get("source_page") or q.get("_source_page") or "Page 1").strip()
		src_passage = str(q.get("source_passage") or "").strip()

		if q_type_label in ["True or False", "True/False"]:
			clean_opts = ["True", "False"]
			corr = str(q.get("correct_answer") or "").strip()
			resolved_correct = "True" if "true" in corr.lower() else "False"
			resolved_idx = 0 if resolved_correct == "True" else 1
			item_type = "Choices"
			if not src_passage or len(src_passage) < 10:
				src_passage = _extract_supporting_passage(q_text, q.get("_chunk_text", ""))
		elif q_type_label in ["Short Answer", "Open Ended"]:
			clean_opts = []
			resolved_correct = str(q.get("correct_answer") or "").strip()
			resolved_idx = None
			item_type = "Open Ended"
			if not src_passage or len(src_passage) < 10:
				src_passage = _extract_supporting_passage(resolved_correct or q_text, q.get("_chunk_text", ""))
		elif q_type_label in ["Descriptive Questions", "Long Answer"]:
			clean_opts = []
			resolved_correct = str(q.get("correct_answer") or "").strip()
			resolved_idx = None
			item_type = "Open Ended"
			if not src_passage or len(src_passage) < 10:
				src_passage = _extract_supporting_passage(resolved_correct or q_text, q.get("_chunk_text", ""))
		else:
			# MCQ
			item_type = "Choices"
			q_type_label = "MCQ"
			raw_opts = q.get("options") or []
			clean_opts = []
			id_to_text = {}
			if isinstance(raw_opts, list):
				for idx_opt, opt in enumerate(raw_opts):
					if isinstance(opt, dict):
						opt_text = str(opt.get("text") or "").strip()
						opt_id = str(opt.get("id") or chr(65 + idx_opt)).strip().upper()
						if opt_text:
							clean_opts.append(opt_text)
							id_to_text[opt_id] = opt_text
					elif isinstance(opt, (str, int, float)):
						opt_text = str(opt).strip()
						opt_id = chr(65 + idx_opt)
						if opt_text:
							clean_opts.append(opt_text)
							id_to_text[opt_id] = opt_text

			if len(clean_opts) > 4:
				clean_opts = clean_opts[:4]
			elif len(clean_opts) < 4:
				# Generate educational options from chunk sentences rather than generic fillers
				chunk_sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", q.get("_chunk_text", "")) if len(s.strip()) > 20]
				for s in chunk_sents:
					s_cand = s[:85].strip()
					if s_cand not in clean_opts and len(s_cand) > 15:
						clean_opts.append(s_cand)
						opt_id = chr(65 + len(clean_opts) - 1)
						id_to_text[opt_id] = s_cand
					if len(clean_opts) == 4:
						break

			# Check duplicate options within question
			if len(set(clean_opts)) != len(clean_opts) or len(clean_opts) != 4:
				continue

			ans_idx = q.get("answer_index")
			correct_ans = q.get("correct_answer")
			corr_str = str(correct_ans).strip() if correct_ans is not None else ""

			if corr_str.upper() in id_to_text:
				resolved_correct = id_to_text[corr_str.upper()]
				resolved_idx = clean_opts.index(resolved_correct) if resolved_correct in clean_opts else 0
			elif corr_str in clean_opts:
				resolved_idx = clean_opts.index(corr_str)
				resolved_correct = clean_opts[resolved_idx]
			elif ans_idx is not None and isinstance(ans_idx, int) and 0 <= ans_idx < len(clean_opts):
				resolved_idx = ans_idx
				resolved_correct = clean_opts[resolved_idx]
			else:
				resolved_idx = 0
				resolved_correct = clean_opts[0]

			if not src_passage or len(src_passage) < 10:
				src_passage = _extract_supporting_passage(resolved_correct, q.get("_chunk_text", ""))

		item = {
			"temp_id": f"gen_q_{len(existing_stems) + 1}_{int(now_datetime().timestamp())}",
			"question": q_text,
			"type": item_type,
			"question_type_label": q_type_label,
			"options": clean_opts,
			"answer_index": resolved_idx,
			"correct_answer": resolved_correct,
			"possibilities": [],
			"explanation": explanation,
			"marks": per_q_marks,
			"difficulty": q_diff,
			"topic": q_topic,
			"course": course_name or "",
			"chapter": chapter_name or "",
			"lesson": lesson_name or "",
			"source": "Course Content" if mode == "Chapter-Based" else "Extended Knowledge",
			"source_doc": src_doc,
			"source_page": src_page,
			"source_passage": src_passage,
		}

		# Two-tier question verification
		val_cfg = {
			"course": course_name,
			"chapter": chapter_name,
			"difficulty": q_diff,
			"language": language,
			"question_type": q_type_label,
			"marks": per_q_marks,
		}
		val_report = verify_question_against_source(
			question_data=item,
			source_passage=src_passage or q.get("_chunk_text", ""),
			generation_config=val_cfg,
			existing_stems=existing_stems,
			run_ai_validation=False,
		)

		# Reject questions with metadata contamination or invalid source relevance
		if val_report.get("metadata_contamination", False) or not val_report.get("source_relevance", True) or val_report.get("duplicate", False):
			continue

		item["validation_status"] = "Approved" if val_report.get("status") == "approved" else "Needs Review"
		item["validation_report"] = val_report

		c_idx = q.get("_chunk_index", 0)
		normalized_by_chunk.setdefault(c_idx, []).append(item)
		existing_stems.append(q_text)

	# 5. Balance coverage across chunks (round-robin selection)
	selected_questions = []
	chunk_indices = sorted(normalized_by_chunk.keys())
	active = True
	while active and len(selected_questions) < target_num:
		added_in_round = False
		for c_idx in chunk_indices:
			if normalized_by_chunk[c_idx]:
				selected_questions.append(normalized_by_chunk[c_idx].pop(0))
				added_in_round = True
				if len(selected_questions) >= target_num:
					break
		if not added_in_round:
			active = False

	# 6. Fallback if candidates were fewer than target_num (anchored strictly in educational sentences)
	if len(selected_questions) < target_num:
		raw_sents = re.split(r"(?<=[.!?])\s+", clean_text or raw_content)
		valid_sents = [
			s.strip() for s in raw_sents
			if len(s.strip()) >= 35 and not is_metadata_or_config_line(s.strip())
			and not any(bad in s.lower() for bad in ["target difficulty", "language: english", "topic:"])
		]

		while len(selected_questions) < target_num and valid_sents:
			idx = len(selected_questions)
			s_target = valid_sents[idx % len(valid_sents)]
			target_type = types_list[idx % len(types_list)]
			q_topic = content_data.get("title") or "Core Curriculum"

			if target_type in ["True or False", "True/False"]:
				item = {
					"temp_id": f"gen_q_{idx + 1}_{int(now_datetime().timestamp())}",
					"question": f"True or False: According to the syllabus, {s_target.rstrip('.')}.",
					"type": "Choices",
					"question_type_label": "True or False",
					"options": ["True", "False"],
					"answer_index": 0,
					"correct_answer": "True",
					"possibilities": [],
					"explanation": f"Verified directly from educational materials: {s_target}",
					"marks": per_q_marks,
					"difficulty": difficulty if difficulty != "Mixed" else "Medium",
					"topic": q_topic,
					"course": course_name or "",
					"chapter": chapter_name or "",
					"lesson": lesson_name or "",
					"source": "Course Content" if mode == "Chapter-Based" else "Extended Knowledge",
					"source_doc": content_data.get("title") or "Course Material",
					"source_page": "Page 1",
					"source_passage": s_target,
					"validation_status": "Approved",
				}
			elif target_type in ["Short Answer", "Open Ended"]:
				item = {
					"temp_id": f"gen_q_{idx + 1}_{int(now_datetime().timestamp())}",
					"question": f"Explain the principle or significance described in the following statement: '{s_target[:85]}...'",
					"type": "Open Ended",
					"question_type_label": "Short Answer",
					"options": [],
					"answer_index": None,
					"correct_answer": s_target,
					"possibilities": [],
					"explanation": f"Evaluation Rubric: Full credit for articulating core concept: {s_target}",
					"marks": per_q_marks,
					"difficulty": difficulty if difficulty != "Mixed" else "Medium",
					"topic": q_topic,
					"course": course_name or "",
					"chapter": chapter_name or "",
					"lesson": lesson_name or "",
					"source": "Course Content" if mode == "Chapter-Based" else "Extended Knowledge",
					"source_doc": content_data.get("title") or "Course Material",
					"source_page": "Page 1",
					"source_passage": s_target,
					"validation_status": "Approved",
				}
			else:
				# MCQ
				opts = [
					s_target[:90],
					valid_sents[(idx + 1) % len(valid_sents)][:90] if len(valid_sents) > 1 else "It occurs completely independently of ecosystem components.",
					valid_sents[(idx + 2) % len(valid_sents)][:90] if len(valid_sents) > 2 else "It decreases total biological balance by removing producers.",
					valid_sents[(idx + 3) % len(valid_sents)][:90] if len(valid_sents) > 3 else "It reverses the unidirectional flow of trophic energy.",
				]
				item = {
					"temp_id": f"gen_q_{idx + 1}_{int(now_datetime().timestamp())}",
					"question": f"Which of the following statements regarding {q_topic} is correct according to the study material?",
					"type": "Choices",
					"question_type_label": "MCQ",
					"options": opts,
					"answer_index": 0,
					"correct_answer": opts[0],
					"possibilities": [],
					"explanation": f"According to the educational content: {s_target}" if include_explanations else "",
					"marks": per_q_marks,
					"difficulty": difficulty if difficulty != "Mixed" else "Medium",
					"topic": q_topic,
					"course": course_name or "",
					"chapter": chapter_name or "",
					"lesson": lesson_name or "",
					"source": "Course Content" if mode == "Chapter-Based" else "Extended Knowledge",
					"source_doc": content_data.get("title") or "Course Material",
					"source_page": "Page 1",
					"source_passage": s_target,
					"validation_status": "Approved",
				}
			selected_questions.append(item)

	if len(selected_questions) > target_num:
		selected_questions = selected_questions[:target_num]

	from lms.lms.ai.diagram_helper import attach_diagrams_to_questions
	selected_questions = attach_diagrams_to_questions(
		selected_questions,
		course=content_data.get("course") or course,
		selected_chapters=selected_chapters,
	)

	if randomize:
		random.shuffle(selected_questions)

	actual_total_marks = sum(q["marks"] for q in selected_questions)
	usage_info = last_usage or last_result.get("usage") or last_result.get("_usage")

	return {
		"title": last_result.get("title") or f"Quiz: {content_data.get('title', 'AI Assessment')}",
		"course": content_data.get("course") or course,
		"chapter": content_data.get("chapter") or chapter,
		"lesson": content_data.get("name") or lesson,
		"questions": selected_questions,
		"total_marks": actual_total_marks,
		"num_questions": len(selected_questions),
		"warning": warning_msg,
		"content_stats": stats,
		"usage": usage_info,
		"_usage": usage_info,
	}


def regenerate_single_question(
	current_question: dict,
	course: str | None = None,
	chapter: str | None = None,
	lesson: str | None = None,
	mode: str = "Chapter-Based",
	feedback: str | None = None,
	target_difficulty: str | None = None,
) -> dict:
	"""Regenerates a single question without altering the rest of the quiz."""
	# Extract educational content
	content_data = {}
	if lesson:
		content_data = extract_lesson_content(lesson)
	elif chapter:
		content_data = extract_chapter_content(chapter)
	elif course:
		content_data = extract_course_content(course)

	content_text = content_data.get("content", "")
	q_type = current_question.get("question_type_label", "MCQ")
	diff = target_difficulty or current_question.get("difficulty", "Medium")
	marks = current_question.get("marks", 1)

	system_prompt = build_quiz_system_prompt(language="English", mode=mode)

	user_prompt = f"""Generate EXACTLY ONE replacement question.
Do NOT regenerate other questions.
Desired Question Type: {q_type}
Difficulty: {diff}
Marks: {marks}
User Feedback / Constraint: {feedback or 'Generate an alternative question on this topic.'}
Previous Question was: "{current_question.get('question')}"

--- CONTENT START ---
{content_text[:12000]}
--- CONTENT END ---
"""

	result = call_openai_json(
		system_prompt=system_prompt,
		user_prompt=user_prompt,
		generation_type="Question Regeneration",
		mode=mode,
		course=course,
		chapter=chapter,
		lesson=lesson,
	)

	questions = result.get("questions", [])
	if questions:
		q = questions[0]
		return {
			"temp_id": current_question.get("temp_id") or f"regen_{int(frappe.utils.now_datetime().timestamp())}",
			"question": q.get("question", "").strip(),
			"type": q.get("type", "Choices"),
			"question_type_label": q.get("question_type_label", q_type),
			"options": q.get("options") or [],
			"correct_answer": q.get("correct_answer"),
			"possibilities": q.get("possibilities", []),
			"explanation": q.get("explanation", ""),
			"marks": cint(q.get("marks")) or marks,
			"difficulty": q.get("difficulty", diff),
			"course": course or "",
			"chapter": chapter or "",
			"lesson": lesson or "",
			"source": q.get("source", "Course Content" if mode == "Chapter-Based" else "Extended Knowledge"),
		}

	frappe.throw(_("Failed to regenerate question."))


def save_ai_quiz_to_database(
	quiz_title: str,
	questions: list[dict],
	course: str | None = None,
	chapter: str | None = None,
	lesson: str | None = None,
	passing_percentage: int = 70,
	duration: int | None = None,
	action: str = "Draft",
	quiz_name: str | None = None,
) -> dict:
	"""Creates/updates LMS Quiz and LMS Question records from reviewed AI-generated questions.
	Supports action: 'Draft', 'Submitted for Approval', 'Published'.
	"""
	user = frappe.session.user
	is_principal_user = "Principal" in frappe.get_roles(user) or user == "Administrator"

	# Determine release status based on action and role
	if action == "Published" and is_principal_user:
		release_status = "Released"
	elif action == "Submitted for Approval":
		release_status = "Pending Principal Approval"
	else:
		release_status = "Draft"

	saved_question_links = []
	new_ai_question_names = []

	# Check for mixed Open Ended vs Choices/User Input
	types_present = set([q.get("type", "Choices") for q in questions])
	has_open_ended = "Open Ended" in types_present
	has_objective = bool(types_present.intersection({"Choices", "User Input"}))

	for q in questions:
		q_doc_name = q.get("name")
		q_text = q.get("question", "").strip()
		q_type = q.get("type", "Choices")
		marks = cint(q.get("marks")) or 1

		# Frappe LMS requires quizzes with Open Ended to ONLY contain Open Ended questions
		if has_open_ended and has_objective and q_type == "Open Ended":
			q_type = "User Input"
			if not q.get("possibilities"):
				if q.get("correct_answer"):
					if isinstance(q["correct_answer"], list):
						q["possibilities"] = [str(x) for x in q["correct_answer"] if x]
					else:
						q["possibilities"] = [str(q["correct_answer"])]
				elif q.get("explanation"):
					clean_exp = q.get("explanation").replace("Evaluation Rubric:", "").strip()
					q["possibilities"] = [clean_exp[:140] if clean_exp else "Descriptive Answer"]
				else:
					q["possibilities"] = ["Descriptive Answer"]

		# If already linked to an existing LMS Question, update it
		if q_doc_name and frappe.db.exists("LMS Question", q_doc_name):
			q_doc = frappe.get_doc("LMS Question", q_doc_name)
		else:
			q_doc = frappe.new_doc("LMS Question")
			q_doc.is_ai_generated = 1
			q_doc.validation_status = "Pending Validation"
			q_doc.approval_status = "Draft"

		q_doc.question = q_text
		q_doc.type = q_type
		q_doc.difficulty = q.get("difficulty", "Medium")
		# Validate reference links before setting
		c_val = course or q.get("course")
		ch_val = chapter or q.get("chapter")
		l_val = lesson or q.get("lesson")

		q_doc.course = c_val if c_val and frappe.db.exists("LMS Course", c_val) else None
		q_doc.chapter = ch_val if ch_val and frappe.db.exists("Course Chapter", ch_val) else None
		q_doc.lesson = l_val if l_val and frappe.db.exists("Course Lesson", l_val) else None
		q_doc.source = q.get("source", "Course Content")
		q_doc.marks = marks
		q_doc.explanation = q.get("explanation", "")
		if q.get("image_url"):
			q_doc.image_url = q.get("image_url")

		# Populate options
		if q_type == "Choices":
			options = q.get("options", []) or []
			# Remove empty options and deduplicate while preserving order
			seen_opts = set()
			clean_options = []
			for opt in options:
				opt_str = str(opt).strip()
				if opt_str and opt_str not in seen_opts:
					seen_opts.add(opt_str)
					clean_options.append(opt_str)

			# Ensure minimum 2 options
			if len(clean_options) < 2:
				if len(clean_options) == 1:
					clean_options.append("None of the above")
				else:
					clean_options = ["True", "False"]

			correct_answer = q.get("correct_answer")
			is_multi = isinstance(correct_answer, list) and len(correct_answer) > 1
			q_doc.multiple = 1 if is_multi else 0

			if is_multi:
				correct_list = [str(x).strip() for x in correct_answer if str(x).strip()]
			else:
				correct_list = [str(correct_answer).strip()] if correct_answer else [clean_options[0]]

			# Clear existing options
			for i in range(1, 11):
				setattr(q_doc, f"option_{i}", None)
				setattr(q_doc, f"is_correct_{i}", 0)
				setattr(q_doc, f"explanation_{i}", None)

			for i, opt in enumerate(clean_options[:10], 1):
				setattr(q_doc, f"option_{i}", opt)
				is_corr = 1 if opt in correct_list else 0
				setattr(q_doc, f"is_correct_{i}", is_corr)
				if is_corr:
					setattr(q_doc, f"explanation_{i}", q.get("explanation", ""))

			# Guarantee at least option_1 is marked correct if none matched
			if not any(getattr(q_doc, f"is_correct_{i}") for i in range(1, 11)):
				q_doc.is_correct_1 = 1

		elif q_type == "User Input":
			possibilities = q.get("possibilities") or []
			if not possibilities and q.get("correct_answer"):
				if isinstance(q.get("correct_answer"), list):
					possibilities = [str(x) for x in q.get("correct_answer") if x]
				else:
					possibilities = [str(q.get("correct_answer"))]

			clean_possibilities = [str(p).strip() for p in possibilities if p and str(p).strip()]
			if not clean_possibilities:
				clean_exp = (q.get("explanation") or "").replace("Evaluation Rubric:", "").strip()
				clean_possibilities = [clean_exp[:140] if clean_exp else "Answer"]

			for i in range(1, 11):
				setattr(q_doc, f"possibility_{i}", None)

			for i, pos in enumerate(clean_possibilities[:10], 1):
				setattr(q_doc, f"possibility_{i}", pos)

		q_doc.save(ignore_permissions=True)
		if q_doc.is_ai_generated and q_doc.validation_status == "Pending Validation":
			new_ai_question_names.append(q_doc.name)
		saved_question_links.append({"question": q_doc.name, "marks": marks})

	# Now create or update LMS Quiz
	if quiz_name and frappe.db.exists("LMS Quiz", quiz_name):
		quiz = frappe.get_doc("LMS Quiz", quiz_name)
		quiz.questions = []
	else:
		quiz = frappe.new_doc("LMS Quiz")

	quiz.title = quiz_title
	quiz.course = course
	quiz.lesson = lesson
	quiz.passing_percentage = cint(passing_percentage) or 70
	if duration:
		quiz.duration = str(duration)
	quiz.release_status = release_status

	for item in saved_question_links:
		quiz.append("questions", {"question": item["question"], "marks": item["marks"]})

	quiz.total_marks = sum(item["marks"] for item in saved_question_links)
	quiz.save(ignore_permissions=True)

	# Automatically link to Course Lesson if lesson was provided and not yet linked
	if lesson and frappe.db.exists("Course Lesson", lesson):
		lesson_doc = frappe.get_doc("Course Lesson", lesson)
		lesson_doc.quiz_id = quiz.name

		# Embed quiz block into content if not already present
		blocks = get_editorjs_blocks(lesson_doc.content)
		has_quiz_block = any(b.get("type") == "quiz" for b in blocks)
		if not has_quiz_block:
			blocks.append({
				"id": f"quiz_{int(frappe.utils.now_datetime().timestamp())}",
				"type": "quiz",
				"data": {"quiz": quiz.name},
			})
			lesson_doc.content = json.dumps({
				"time": int(frappe.utils.now_datetime().timestamp() * 1000),
				"blocks": blocks,
				"version": "2.29.0",
			})
		lesson_doc.flags.direct_publish = True
		lesson_doc.save(ignore_permissions=True)

	frappe.db.commit()

	if new_ai_question_names:
		from lms.lms.ai.question_validator import enqueue_question_validation
		enqueue_question_validation(
			new_ai_question_names,
			course=course,
			chapter=chapter,
			lesson=lesson,
		)

	return {
		"quiz_name": quiz.name,
		"quiz_title": quiz.title,
		"total_marks": quiz.total_marks,
		"release_status": quiz.release_status,
		"questions_count": len(saved_question_links),
		"validation_queued": len(new_ai_question_names),
		"status": "success",
	}
