# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

"""Secondary AI + Structural Quality Validator for AI-generated questions.

Workflow:
AI Question Generation -> Background Validation -> Validation Result -> Teacher Review -> Question Bank Publication.
"""

import json
import re
import requests
import frappe
from frappe import _
from frappe.utils import cint, flt, now_datetime
from fuzzywuzzy import fuzz

from lms.lms.ai.content_extractor import (
	extract_chapter_content,
	extract_course_content,
	extract_lesson_content,
)

VALIDATION_STATUSES = (
	"Pending Validation",
	"Validated",
	"Needs Review",
	"Rejected",
	"Manually Approved",
)

BLOCKED_FROM_AUTO_PUBLISH = ("Pending Validation", "Needs Review", "Rejected")

# 10 Validation Scenario Keys
SCENARIO_LABELS = {
	"incorrect_wording": "Incorrect question wording",
	"ambiguous_question": "Ambiguous question",
	"multiple_correct_answers": "Multiple correct answers in single-answer MCQ",
	"incorrect_answer_key": "Incorrect answer key",
	"incorrect_explanation": "Incorrect explanation",
	"duplicate_question": "Duplicate question",
	"unrelated_to_topic": "Unrelated to selected course or chapter",
	"missing_options": "Missing answer options",
	"no_valid_correct_answer": "No valid correct answer",
	"inconsistent_difficulty": "Inconsistent difficulty level",
}

VAGUE_PHRASES = (
	"something like",
	"etc.",
	"all of the above maybe",
	"which one is good",
	"what is this",
	"which thing",
	"usually sometimes",
)


def build_validation_system_prompt() -> str:
	"""Dedicated secondary-review prompt, strictly separate from question generation prompts."""
	return """You are an Independent Academic Quality Assurance Reviewer for an educational Question Bank.
Your ONLY job is to critically audit an already-generated question, its options, marked answer key, explanation, difficulty tag, and syllabus alignment — NOT to generate new questions.

Evaluate the question strictly against these 10 failure modes:
1. incorrect_wording: grammatical errors, incomplete prompt, placeholder text, or malformed blanks.
2. ambiguous_question: vague wording or multiple plausible interpretations without sufficient specification.
3. multiple_correct_answers: in a single-choice MCQ, more than one option is factually correct.
4. incorrect_answer_key: the marked correct_answer is factually wrong or does not match the stated options.
5. incorrect_explanation: the explanation contradicts the marked correct_answer, is factually wrong, or fails to justify the answer.
6. duplicate_question: repeats an already-supplied question.
7. unrelated_to_topic: the question does not relate to the selected course, chapter, or reference content.
8. missing_options: fewer than 2 meaningful options for Choices, or empty/duplicate options, or no accepted answer for User Input.
9. no_valid_correct_answer: none of the provided options is valid or marked correct.
10. inconsistent_difficulty: the claimed difficulty (Easy/Medium/Hard) clearly mismatches the cognitive complexity.

Return ONLY a valid JSON object matching this schema:
{
  "is_valid": true | false,
  "recommended_status": "Validated" | "Needs Review" | "Rejected",
  "confidence_score": 0-100,
  "detected_ambiguity": true | false,
  "ambiguity_details": "Brief explanation if ambiguous, else empty string",
  "correct_answer_verification": "Verified" | "Mismatch" | "Multiple Correct" | "No Valid Answer",
  "topic_relevance_ok": true | false,
  "difficulty_consistent": true | false,
  "issues": [
    {
      "scenario": "incorrect_wording | ambiguous_question | multiple_correct_answers | incorrect_answer_key | incorrect_explanation | duplicate_question | unrelated_to_topic | missing_options | no_valid_correct_answer | inconsistent_difficulty",
      "severity": "critical" | "warning",
      "message": "Clear explanation of the problem found"
    }
  ],
  "remarks": "Concise human-readable summary for the teacher reviewer"
}"""


def get_validation_settings() -> dict:
	"""Return secondary validation AI configuration (defaults to local Ollama; supports optional GLM)."""
	cfg = {
		"enabled": 1,
		"provider": "Ollama",
		"model": "llama3.2",
		"base_url": "http://localhost:11434",
	}
	try:
		doc = frappe.get_doc("LMS Settings", "LMS Settings")
		rows = frappe.db.sql(
			"SELECT `value` FROM `tabSingles` WHERE `doctype` = %s AND `field` = %s LIMIT 1",
			("LMS Settings", "enable_ai_question_validation"),
		)
		if rows and rows[0][0] is not None:
			cfg["enabled"] = cint(rows[0][0])
		if doc.get("validation_ai_provider"):
			cfg["provider"] = doc.validation_ai_provider
		base_url = (doc.get("validation_base_url") or doc.get("ollama_base_url") or "http://localhost:11434").strip().rstrip("/")
		cfg["base_url"] = base_url
		model = (doc.get("validation_ollama_model") or "").strip()
		if not model:
			if cfg["provider"] == "GLM (Ollama Local)":
				model = "glm4"
			else:
				model = (doc.get("ollama_model") or "llama3.2").strip()
		cfg["model"] = model
	except Exception:
		pass
	return cfg


def _extract_question_snapshot(q_doc) -> dict:
	"""Normalize an LMS Question doc or dict into a clean snapshot dict."""
	if hasattr(q_doc, "as_dict"):
		raw = q_doc.as_dict()
	else:
		raw = dict(q_doc)

	q_type = raw.get("type", "Choices")
	options = []
	correct_answers = []
	possibilities = []

	if q_type == "Choices":
		if isinstance(raw.get("options"), list) and raw.get("options"):
			options = [str(o).strip() for o in raw["options"] if o is not None and str(o).strip()]
			ca = raw.get("correct_answer")
			if isinstance(ca, list):
				correct_answers = [str(x).strip() for x in ca if str(x).strip()]
			elif ca:
				correct_answers = [str(ca).strip()]
		else:
			for i in range(1, 11):
				opt = raw.get(f"option_{i}")
				if opt is not None and str(opt).strip():
					opt_str = str(opt).strip()
					options.append(opt_str)
					if cint(raw.get(f"is_correct_{i}")):
						correct_answers.append(opt_str)
	elif q_type == "User Input":
		if isinstance(raw.get("possibilities"), list):
			possibilities = [str(p).strip() for p in raw["possibilities"] if p is not None and str(p).strip()]
		else:
			for i in range(1, 11):
				pos = raw.get(f"possibility_{i}")
				if pos is not None and str(pos).strip():
					possibilities.append(str(pos).strip())
		correct_answers = possibilities[:]
	else:
		if raw.get("correct_answer"):
			correct_answers = [str(raw.get("correct_answer")).strip()]

	return {
		"name": raw.get("name"),
		"question": str(raw.get("question") or "").strip(),
		"type": q_type,
		"multiple": cint(raw.get("multiple", 0)),
		"difficulty": str(raw.get("difficulty") or "Medium").strip(),
		"marks": cint(raw.get("marks") or 1),
		"options": options,
		"correct_answers": correct_answers,
		"possibilities": possibilities,
		"explanation": str(raw.get("explanation") or "").strip(),
		"course": raw.get("course"),
		"chapter": raw.get("chapter"),
		"lesson": raw.get("lesson"),
		"subject": raw.get("subject"),
		"source_doc": raw.get("source_doc"),
		"source_page": raw.get("source_page"),
		"source_passage": raw.get("source_passage"),
	}


def _find_duplicate_excluding_self(question_text: str, self_name: str | None = None, threshold: int = 85) -> dict:
	"""Check LMS Question for duplicate wording excluding the current question document itself."""
	clean_new = re.sub(r"[^\w\s]", "", (question_text or "").lower()).strip()
	if not clean_new:
		return {"is_duplicate": False, "similarity": 0}

	filters = {}
	if self_name:
		filters["name"] = ["!=", self_name]

	existing = frappe.get_all("LMS Question", filters=filters, fields=["name", "question"], limit=200)
	best = {"is_duplicate": False, "similarity": 0}
	for row in existing:
		clean_existing = re.sub(r"[^\w\s]", "", (row.question or "").lower()).strip()
		if not clean_existing:
			continue
		sim = fuzz.ratio(clean_new, clean_existing)
		if sim >= threshold and sim > best.get("similarity", 0):
			best = {
				"is_duplicate": True,
				"similarity": sim,
				"matched_question": row.name,
				"matched_text": row.question,
			}
	return best


def _run_deterministic_checks(snapshot: dict, context_text: str = "") -> dict:
	"""Perform fast deterministic structural, duplicate, answer-key, and heuristic quality checks."""
	issues = []
	q_text = snapshot["question"]
	q_lower = q_text.lower()
	q_type = snapshot["type"]
	options = snapshot["options"]
	correct_answers = snapshot["correct_answers"]
	explanation = snapshot["explanation"]
	difficulty = snapshot["difficulty"]

	correct_verification = "Verified"
	detected_ambiguity = False
	ambiguity_details = ""
	duplicate_detected = False
	duplicate_reference = None
	topic_relevance_ok = True
	difficulty_consistent = True

	# 1. Incorrect wording check
	plain_text = re.sub(r"<[^>]+>", "", q_text).strip()
	if len(plain_text) < 10 or any(tok in q_lower for tok in ("todo", "placeholder", "enter statement here", "lorem ipsum")):
		issues.append({
			"scenario": "incorrect_wording",
			"severity": "critical",
			"message": "Question wording is incomplete, too short, or contains placeholder text.",
		})

	# 2. Ambiguous question heuristic
	if any(phrase in q_lower for phrase in VAGUE_PHRASES) or ("?" not in plain_text and "_______" not in plain_text and len(plain_text.split()) < 5):
		detected_ambiguity = True
		ambiguity_details = "Question phrasing appears vague or underspecified."
		issues.append({
			"scenario": "ambiguous_question",
			"severity": "warning",
			"message": ambiguity_details,
		})

	# 3, 8, 9. Choices / User Input structural checks
	if q_type == "Choices":
		if len(options) < 2:
			correct_verification = "No Valid Answer"
			issues.append({
				"scenario": "missing_options",
				"severity": "critical",
				"message": f"Multiple-choice question has only {len(options)} option(s); at least 2 distinct options are required.",
			})
		else:
			norm_opts = [o.strip().lower() for o in options]
			if len(set(norm_opts)) != len(norm_opts):
				issues.append({
					"scenario": "missing_options",
					"severity": "warning",
					"message": "Duplicate answer options detected.",
				})

		if not correct_answers:
			correct_verification = "No Valid Answer"
			issues.append({
				"scenario": "no_valid_correct_answer",
				"severity": "critical",
				"message": "No correct answer is marked for this question.",
			})
		else:
			# Check that correct answers actually match options
			missing_in_opts = [ans for ans in correct_answers if ans not in options]
			if missing_in_opts and options:
				correct_verification = "Mismatch"
				issues.append({
					"scenario": "incorrect_answer_key",
					"severity": "critical",
					"message": f"Marked correct answer '{missing_in_opts[0]}' does not match any listed option.",
				})
			# Check multiple correct answers in single-answer MCQ
			if not snapshot["multiple"] and len(correct_answers) > 1:
				correct_verification = "Multiple Correct"
				issues.append({
					"scenario": "multiple_correct_answers",
					"severity": "warning",
					"message": f"Single-answer MCQ has {len(correct_answers)} answers marked correct.",
				})

	elif q_type == "User Input":
		if not snapshot["possibilities"]:
			correct_verification = "No Valid Answer"
			issues.append({
				"scenario": "no_valid_correct_answer",
				"severity": "critical",
				"message": "Fill-in-the-blank / User Input question has no accepted answers configured.",
			})

	# 5. Explanation check
	if explanation and correct_answers and q_type == "Choices" and options:
		exp_lower = explanation.lower()
		# Detect blatant contradiction: explanation states another option letter/text is correct while contradicting marked answer
		if "incorrect" in exp_lower and correct_answers[0].lower() in exp_lower and f"{correct_answers[0].lower()} is incorrect" in exp_lower:
			issues.append({
				"scenario": "incorrect_explanation",
				"severity": "warning",
				"message": "Explanation appears to contradict the marked correct answer.",
			})

	# 6. Duplicate question check
	dup = _find_duplicate_excluding_self(plain_text, self_name=snapshot.get("name"))
	if dup.get("is_duplicate"):
		duplicate_detected = True
		duplicate_reference = dup.get("matched_question")
		issues.append({
			"scenario": "duplicate_question",
			"severity": "warning",
			"message": f"Duplicate or near-duplicate ({dup.get('similarity')}% match) of existing question {duplicate_reference}.",
		})

	# 7. Topic relevance check (if syllabus context exists)
	if context_text:
		ctx_words = {
			w for w in re.findall(r"[a-zA-Z]{4,}", context_text.lower())
			if w not in {"which", "what", "that", "this", "with", "from", "have", "been", "were", "will", "about"}
		}
		q_words = {
			w for w in re.findall(r"[a-zA-Z]{4,}", plain_text.lower())
			if w not in {"which", "following", "statement", "correct", "true", "false", "what", "explain", "describe"}
		}
		if ctx_words and len(q_words) >= 3 and not (ctx_words & q_words):
			# Zero keyword overlap with chapter/course text -> flag for secondary AI / teacher check
			topic_relevance_ok = False
			issues.append({
				"scenario": "unrelated_to_topic",
				"severity": "warning",
				"message": "Question terminology shows no overlap with the selected course/chapter content.",
			})

	# 10. Difficulty consistency heuristic
	word_count = len(plain_text.split())
	if difficulty == "Hard" and q_type == "Choices" and len(options) == 2 and word_count < 8:
		difficulty_consistent = False
		issues.append({
			"scenario": "inconsistent_difficulty",
			"severity": "warning",
			"message": "Question is tagged 'Hard' but appears to be a short 2-option recall item.",
		})

	return {
		"issues": issues,
		"correct_answer_verification": correct_verification,
		"detected_ambiguity": detected_ambiguity,
		"ambiguity_details": ambiguity_details,
		"duplicate_detected": duplicate_detected,
		"duplicate_reference": duplicate_reference,
		"topic_relevance_ok": topic_relevance_ok,
		"difficulty_consistent": difficulty_consistent,
	}


def _call_validation_ai(snapshot: dict, context_text: str = "") -> dict | None:
	"""Call secondary local AI (Ollama default or optional GLM) using a dedicated validation prompt."""
	val_cfg = get_validation_settings()
	if not val_cfg.get("enabled"):
		return None

	base_url = val_cfg["base_url"]
	model_name = val_cfg["model"]

	user_prompt = json.dumps(
		{
			"question": snapshot["question"],
			"type": snapshot["type"],
			"is_multiple_select": bool(snapshot["multiple"]),
			"options": snapshot["options"],
			"marked_correct_answer": snapshot["correct_answers"],
			"explanation": snapshot["explanation"],
			"claimed_difficulty": snapshot["difficulty"],
			"course": snapshot.get("course") or "",
			"chapter": snapshot.get("chapter") or "",
			"reference_syllabus_excerpt": (context_text or "")[:3500],
		},
		ensure_ascii=False,
	)

	payload = {
		"model": model_name,
		"messages": [
			{"role": "system", "content": build_validation_system_prompt()},
			{"role": "user", "content": f"Audit this generated question and return strict JSON:\n{user_prompt}"},
		],
		"format": "json",
		"stream": False,
		"options": {"temperature": 0.1, "num_predict": 1000},
	}

	try:
		resp = requests.post(f"{base_url}/api/chat", json=payload, timeout=45.0)
		if resp.status_code != 200:
			return None
		raw = (resp.json().get("message") or {}).get("content", "").strip()
		if raw.startswith("```json"):
			raw = raw[7:]
		elif raw.startswith("```"):
			raw = raw[3:]
		if raw.endswith("```"):
			raw = raw[:-3]
		parsed = json.loads(raw.strip())
		if isinstance(parsed, dict):
			parsed["_model"] = f"ollama:{model_name}"
			parsed["_provider"] = val_cfg["provider"]
			return parsed
	except Exception as exc:
		frappe.logger("ai_assessment").info(f"Secondary AI validation model unavailable ({model_name}): {exc}")
	return None


def _get_context_text(course: str | None, chapter: str | None, lesson: str | None) -> str:
	try:
		if lesson and frappe.db.exists("Course Lesson", lesson):
			return (extract_lesson_content(lesson) or {}).get("content", "")
		if chapter and frappe.db.exists("Course Chapter", chapter):
			return (extract_chapter_content(chapter) or {}).get("content", "")
		if course and frappe.db.exists("LMS Course", course):
			return (extract_course_content(course) or {}).get("content", "")
	except Exception:
		pass
	return ""


def validate_question_record(question_name: str, context_text: str | None = None) -> dict:
	"""Run full secondary validation (deterministic + secondary AI) on a saved LMS Question and persist AI Question Validation."""
	if not frappe.db.exists("LMS Question", question_name):
		frappe.throw(_("Question {0} not found.").format(question_name), frappe.DoesNotExistError)

	q_doc = frappe.get_doc("LMS Question", question_name)
	snapshot = _extract_question_snapshot(q_doc)

	if context_text is None:
		context_text = _get_context_text(snapshot.get("course"), snapshot.get("chapter"), snapshot.get("lesson"))

	det = _run_deterministic_checks(snapshot, context_text=context_text)
	ai_res = _call_validation_ai(snapshot, context_text=context_text)

	val_cfg = get_validation_settings()
	issues = list(det["issues"])
	correct_ver = det["correct_answer_verification"]
	detected_ambiguity = det["detected_ambiguity"]
	ambiguity_details = det["ambiguity_details"]
	topic_ok = det["topic_relevance_ok"]
	diff_ok = det["difficulty_consistent"]
	validation_model = f"ollama:{val_cfg['model']} (structural-check)"
	validation_provider = val_cfg["provider"]
	ai_remarks = ""
	score = 100.0

	if ai_res:
		validation_model = ai_res.get("_model") or f"ollama:{val_cfg['model']}"
		validation_provider = ai_res.get("_provider") or val_cfg["provider"]
		if ai_res.get("detected_ambiguity"):
			detected_ambiguity = True
			ambiguity_details = ai_res.get("ambiguity_details") or ambiguity_details or "Secondary AI detected ambiguous phrasing."
		if ai_res.get("correct_answer_verification") in ("Mismatch", "Multiple Correct", "No Valid Answer"):
			if correct_ver == "Verified":
				correct_ver = ai_res["correct_answer_verification"]
		if ai_res.get("topic_relevance_ok") is False:
			topic_ok = False
			# Remove heuristic keyword-only false positive if handled cleanly, or add AI topic flag
		elif ai_res.get("topic_relevance_ok") is True and not det["topic_relevance_ok"]:
			# Secondary AI verified semantic relevance even when exact keywords differed
			topic_ok = True
			issues = [i for i in issues if i.get("scenario") != "unrelated_to_topic"]
		if ai_res.get("difficulty_consistent") is False:
			diff_ok = False

		for ai_issue in ai_res.get("issues") or []:
			if isinstance(ai_issue, dict) and ai_issue.get("message"):
				issues.append({
					"scenario": ai_issue.get("scenario", "incorrect_wording"),
					"severity": ai_issue.get("severity", "warning"),
					"message": ai_issue["message"],
				})
		ai_remarks = str(ai_res.get("remarks") or "").strip()
		if ai_res.get("confidence_score") is not None:
			score = flt(ai_res.get("confidence_score"))

	# Determine final validation status & AI validation result
	critical_scenarios = {"no_valid_correct_answer", "missing_options", "incorrect_answer_key"}
	has_critical = any(
		i.get("severity") == "critical" or i.get("scenario") in critical_scenarios
		for i in issues
	)
	if has_critical or (ai_res and ai_res.get("recommended_status") == "Rejected"):
		final_status = "Rejected"
		ai_result = "Fail"
		score = min(score, 35.0)
	elif issues or detected_ambiguity or not topic_ok or not diff_ok or (ai_res and ai_res.get("recommended_status") == "Needs Review"):
		final_status = "Needs Review"
		ai_result = "Flagged"
		score = min(score, 65.0)
	else:
		final_status = "Validated"
		ai_result = "Pass"

	remarks_parts = []
	if ai_remarks:
		remarks_parts.append(ai_remarks)
	for i in issues:
		label = SCENARIO_LABELS.get(i.get("scenario", ""), i.get("scenario", "Issue"))
		remarks_parts.append(f"[{label}] {i.get('message')}")
	if not remarks_parts:
		remarks_parts.append("All 10 quality, ambiguity, answer-key, duplicate, and syllabus checks passed.")
	remarks_text = "\n".join(dict.fromkeys(remarks_parts))

	# Update or create AI Question Validation record
	existing_val = frappe.db.get_value(
		"AI Question Validation",
		{"question": question_name, "validation_status": "Pending Validation"},
		"name",
		order_by="creation desc",
	)
	if existing_val:
		val_doc = frappe.get_doc("AI Question Validation", existing_val)
	else:
		val_doc = frappe.new_doc("AI Question Validation")

	val_doc.update(
		{
			"question": question_name,
			"validation_status": final_status,
			"ai_validation_result": ai_result,
			"validation_score": score,
			"course": snapshot.get("course"),
			"chapter": snapshot.get("chapter"),
			"lesson": snapshot.get("lesson"),
			"question_type": snapshot.get("type"),
			"difficulty": snapshot.get("difficulty"),
			"original_question": snapshot["question"],
			"generated_answer": ", ".join(snapshot["correct_answers"]),
			"options_snapshot": json.dumps(snapshot["options"]),
			"explanation_snapshot": snapshot["explanation"],
			"correct_answer_verification": correct_ver,
			"detected_ambiguity": 1 if detected_ambiguity else 0,
			"ambiguity_details": ambiguity_details[:500],
			"duplicate_detected": 1 if det["duplicate_detected"] else 0,
			"duplicate_reference": det["duplicate_reference"],
			"topic_relevance_ok": 1 if topic_ok else 0,
			"difficulty_consistent": 1 if diff_ok else 0,
			"validation_model": validation_model,
			"validation_provider": validation_provider,
			"validation_timestamp": now_datetime(),
			"validation_remarks": remarks_text,
			"detected_issues": json.dumps(issues),
			"teacher_approval_status": "Pending",
		}
	)
	val_doc.save(ignore_permissions=True)

	# Sync status back to LMS Question; NEVER auto-publish Needs Review or Rejected
	q_updates = {
		"validation_status": final_status,
		"validation_remarks": remarks_text[:1000],
		"latest_validation": val_doc.name,
	}
	if final_status in BLOCKED_FROM_AUTO_PUBLISH and q_doc.approval_status == "Approved":
		q_updates["approval_status"] = "Draft"
	frappe.db.set_value("LMS Question", question_name, q_updates)
	frappe.db.commit()

	return {
		"validation_name": val_doc.name,
		"question": question_name,
		"validation_status": final_status,
		"ai_validation_result": ai_result,
		"correct_answer_verification": correct_ver,
		"detected_ambiguity": bool(detected_ambiguity),
		"validation_remarks": remarks_text,
		"validation_model": validation_model,
		"issues": issues,
	}


def run_background_question_validation(
	question_names: list[str],
	course: str | None = None,
	chapter: str | None = None,
	lesson: str | None = None,
) -> list[dict]:
	"""Background job worker: validates a batch of LMS Question records asynchronously."""
	context_text = _get_context_text(course, chapter, lesson)
	results = []
	for q_name in question_names or []:
		if not q_name or not frappe.db.exists("LMS Question", q_name):
			continue
		try:
			res = validate_question_record(q_name, context_text=context_text if (course or chapter or lesson) else None)
			results.append(res)
		except Exception as exc:
			frappe.logger("ai_assessment").error(f"Background question validation failed for {q_name}: {exc}")
	return results


def enqueue_question_validation(
	question_names: list[str],
	course: str | None = None,
	chapter: str | None = None,
	lesson: str | None = None,
) -> dict:
	"""Mark questions Pending Validation and enqueue background validation without blocking the UI."""
	clean_names = [q for q in (question_names or []) if q and frappe.db.exists("LMS Question", q)]
	if not clean_names:
		return {"queued": 0, "question_names": []}

	for q_name in clean_names:
		q_doc = frappe.get_doc("LMS Question", q_name)
		snapshot = _extract_question_snapshot(q_doc)

		val_doc = frappe.new_doc("AI Question Validation")
		val_doc.update(
			{
				"question": q_name,
				"validation_status": "Pending Validation",
				"ai_validation_result": "Pending",
				"course": snapshot.get("course") or course,
				"chapter": snapshot.get("chapter") or chapter,
				"lesson": snapshot.get("lesson") or lesson,
				"question_type": snapshot.get("type"),
				"difficulty": snapshot.get("difficulty"),
				"original_question": snapshot["question"],
				"generated_answer": ", ".join(snapshot["correct_answers"]),
				"options_snapshot": json.dumps(snapshot["options"]),
				"explanation_snapshot": snapshot["explanation"],
				"correct_answer_verification": "Pending",
				"teacher_approval_status": "Pending",
			}
		)
		val_doc.insert(ignore_permissions=True)

		frappe.db.set_value(
			"LMS Question",
			q_name,
			{
				"validation_status": "Pending Validation",
				"approval_status": "Draft",
				"latest_validation": val_doc.name,
			},
		)

	frappe.db.commit()

	frappe.enqueue(
		"lms.lms.ai.question_validator.run_background_question_validation",
		queue="default",
		timeout=300,
		question_names=clean_names,
		course=course,
		chapter=chapter,
		lesson=lesson,
	)

	return {"queued": len(clean_names), "question_names": clean_names, "validation_status": "Pending Validation"}


def teacher_review_question(
	question_name: str,
	action: str,
	updated_data: dict | None = None,
	teacher_remarks: str = "",
) -> dict:
	"""Teacher review & publication workflow: approve, correct & approve, publish, or reject."""
	if not frappe.db.exists("LMS Question", question_name):
		frappe.throw(_("Question {0} not found.").format(question_name), frappe.DoesNotExistError)

	q_doc = frappe.get_doc("LMS Question", question_name)
	action_norm = (action or "").strip().lower()
	user = frappe.session.user

	if updated_data and isinstance(updated_data, dict):
		if updated_data.get("question") is not None:
			q_doc.question = str(updated_data["question"]).strip()
		if updated_data.get("difficulty"):
			q_doc.difficulty = updated_data["difficulty"]
		if updated_data.get("marks"):
			q_doc.marks = cint(updated_data["marks"]) or 1
		if updated_data.get("explanation") is not None:
			q_doc.explanation = updated_data["explanation"]
		if q_doc.type == "Choices" and updated_data.get("options"):
			opts = [str(o).strip() for o in updated_data["options"] if str(o).strip()]
			correct = updated_data.get("correct_answer")
			is_multi = isinstance(correct, list) and len(correct) > 1
			q_doc.multiple = 1 if is_multi else 0
			for i in range(1, 11):
				setattr(q_doc, f"option_{i}", None)
				setattr(q_doc, f"is_correct_{i}", 0)
			for i, opt in enumerate(opts[:10], 1):
				setattr(q_doc, f"option_{i}", opt)
				is_corr = (opt in correct) if is_multi else (opt == correct)
				setattr(q_doc, f"is_correct_{i}", 1 if is_corr else 0)

	if action_norm in ("approve", "correct_and_approve", "manually_approve"):
		q_doc.validation_status = "Manually Approved"
		q_doc.approval_status = "Approved"
		teacher_status = "Corrected & Approved" if updated_data else "Approved"
	elif action_norm == "publish":
		if q_doc.is_ai_generated and q_doc.validation_status in BLOCKED_FROM_AUTO_PUBLISH:
			frappe.throw(
				_(
					"Cannot publish question with status '{0}'. Flagged or rejected questions must be corrected and manually approved first."
				).format(q_doc.validation_status),
				frappe.ValidationError,
			)
		q_doc.approval_status = "Approved"
		teacher_status = "Approved"
	elif action_norm == "reject":
		q_doc.validation_status = "Rejected"
		q_doc.approval_status = "Rejected"
		teacher_status = "Rejected"
	else:
		frappe.throw(_("Invalid review action: {0}").format(action), frappe.ValidationError)

	if teacher_remarks:
		q_doc.validation_remarks = teacher_remarks

	q_doc.flags.allow_manual_publish = True
	q_doc.save(ignore_permissions=True)

	# Update latest AI Question Validation record if present
	val_name = q_doc.get("latest_validation") or frappe.db.get_value(
		"AI Question Validation", {"question": question_name}, "name", order_by="creation desc"
	)
	if val_name and frappe.db.exists("AI Question Validation", val_name):
		frappe.db.set_value(
			"AI Question Validation",
			val_name,
			{
				"validation_status": q_doc.validation_status,
				"teacher_approval_status": teacher_status,
				"reviewed_by": user,
				"reviewed_on": now_datetime(),
				"teacher_remarks": teacher_remarks,
			},
		)

	frappe.db.commit()
	return {
		"status": "success",
		"question": q_doc.name,
		"validation_status": q_doc.validation_status,
		"approval_status": q_doc.approval_status,
		"teacher_approval_status": teacher_status,
	}
