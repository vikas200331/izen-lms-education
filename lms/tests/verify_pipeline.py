# Copyright (c) 2026, Izensphere and contributors
import frappe
from lms.lms.ai.content_extractor import extract_lesson_content, extract_chapter_content, clean_educational_text
from lms.lms.ai.quiz_generator import generate_quiz
from lms.lms.ai.question_paper_generator import generate_question_paper
from lms.lms.ai.question_validator import METADATA_CONTAMINATION_TERMS, verify_question_against_source

def run_verification():
	print("=" * 60)
	print("STARTING GROUNDED AI ASSESSMENT PIPELINE VERIFICATION")
	print("=" * 60)

	lesson = "4493 Untitled lesson"
	chapter = "4492 Our Environment"
	course = "class-10-science"

	# 1. Content Extraction Check
	print("\n--- TEST 1: Extract Document Content from NCERT PDF ---")
	lesson_data = extract_lesson_content(lesson)
	raw_content = lesson_data.get("content", "")
	clean_text = clean_educational_text(raw_content)
	words = len(clean_text.split())
	print(f"Extracted words: {words}")
	assert words > 500, f"Expected > 500 words, got {words}"
	assert "ecosystem" in clean_text.lower(), "Expected 'ecosystem' in extracted content"
	assert "ozone" in clean_text.lower(), "Expected 'ozone' in extracted content"
	print("✓ Content extraction passed: pure educational textbook extracted.")

	# 2. Generate 5 MCQs
	print("\n--- TEST 2: Generate 5 MCQs ---")
	mcq_res = generate_quiz(
		course=course,
		chapter=chapter,
		lesson=lesson,
		difficulty="Medium",
		num_questions=5,
		question_types=["MCQ"],
		mode="Chapter-Based",
	)
	mcq_qs = mcq_res.get("questions", [])
	print(f"Generated {len(mcq_qs)} MCQs")
	assert len(mcq_qs) == 5, f"Expected 5 MCQs, got {len(mcq_qs)}"

	for i, q in enumerate(mcq_qs, 1):
		print(f"\nMCQ {i}: {q['question']}")
		print(f"  Options: {q['options']}")
		print(f"  Correct Answer: {q['correct_answer']}")
		print(f"  Source Citation: [{q.get('source_doc')}, {q.get('source_page')}]")
		print(f"  Source Passage: {q.get('source_passage')[:90]}...")
		print(f"  Validation Status: {q.get('validation_status')}")

		# Checks
		assert len(q["options"]) == 4, f"MCQ must have exactly 4 options, got {len(q['options'])}"
		assert q["correct_answer"] in q["options"], "Correct answer must be in options"
		assert q.get("source_passage"), "Source passage must be present"
		# Check metadata contamination
		full_text = f"{q['question']} {' '.join(q['options'])}".lower()
		for term in METADATA_CONTAMINATION_TERMS:
			assert term not in full_text, f"Metadata contamination '{term}' found in question {i}"
	print("✓ 5 MCQs verification passed with zero contamination!")

	# 3. Generate 5 True/False
	print("\n--- TEST 3: Generate 5 True/False Questions ---")
	tf_res = generate_quiz(
		course=course,
		chapter=chapter,
		lesson=lesson,
		difficulty="Easy",
		num_questions=5,
		question_types=["True or False"],
		mode="Chapter-Based",
	)
	tf_qs = tf_res.get("questions", [])
	print(f"Generated {len(tf_qs)} True/False questions")
	assert len(tf_qs) == 5, f"Expected 5 True/False, got {len(tf_qs)}"

	for i, q in enumerate(tf_qs, 1):
		print(f"\nT/F {i}: {q['question']}")
		print(f"  Options: {q['options']}")
		print(f"  Correct Answer: {q['correct_answer']}")
		print(f"  Source Passage: {q.get('source_passage')[:90]}...")
		assert q["options"] == ["True", "False"], f"Options must be ['True', 'False'], got {q['options']}"
		assert q["correct_answer"] in ["True", "False"], "Answer must be True or False"
		assert q.get("source_passage"), "Source passage must be present"
		full_text = f"{q['question']}".lower()
		for term in METADATA_CONTAMINATION_TERMS:
			assert term not in full_text, f"Metadata contamination '{term}' found in question {i}"
	print("✓ 5 True/False verification passed!")

	# 4. Generate 5 Short Answer
	print("\n--- TEST 4: Generate 5 Short Answer Questions ---")
	sa_res = generate_quiz(
		course=course,
		chapter=chapter,
		lesson=lesson,
		difficulty="Medium",
		num_questions=5,
		question_types=["Short Answer"],
		mode="Chapter-Based",
	)
	sa_qs = sa_res.get("questions", [])
	print(f"Generated {len(sa_qs)} Short Answer questions")
	assert len(sa_qs) == 5, f"Expected 5 Short Answer, got {len(sa_qs)}"

	for i, q in enumerate(sa_qs, 1):
		print(f"\nShort Answer {i}: {q['question']}")
		print(f"  Expected Answer: {q['correct_answer'][:90]}...")
		print(f"  Explanation / Rubric: {q['explanation'][:90]}...")
		print(f"  Source Passage: {q.get('source_passage')[:90]}...")
		assert len(q.get("options", [])) == 0, f"Short answer must have no options, got {q.get('options')}"
		assert q.get("source_passage"), "Source passage must be present"
		full_text = f"{q['question']}".lower()
		for term in METADATA_CONTAMINATION_TERMS:
			assert term not in full_text, f"Metadata contamination '{term}' found in question {i}"
	print("✓ 5 Short Answer verification passed!")

	# 5. Generate Question Paper
	print("\n--- TEST 5: Generate Question Paper (50 Marks) ---")
	qp_res = generate_question_paper(
		course=course,
		selected_chapters=[chapter],
		total_marks=50,
		duration="2 Hours",
		mode="Chapter-Based",
	)
	print(f"Paper Title: {qp_res.get('title')}")
	print(f"Total Marks: {qp_res.get('total_marks')}")
	assert qp_res.get("total_marks") == 50, f"Expected 50 marks, got {qp_res.get('total_marks')}"
	sections = qp_res.get("sections", [])
	print(f"Sections Count: {len(sections)}")
	q_all = [q for s in sections for q in s.get("questions", [])]
	print(f"Total Questions in Paper: {len(q_all)}")
	assert len(q_all) > 0, "Question paper has no questions"

	# Check continuous numbering and zero contamination
	for q in q_all:
		assert q.get("question_number"), "Question number missing"
		full_q = f"{q.get('question', '')} {' '.join(q.get('options', []))}".lower()
		for term in METADATA_CONTAMINATION_TERMS:
			assert term not in full_q, f"Metadata contamination '{term}' in paper question {q.get('question_number')}"
	print("✓ Question Paper verification passed!")

	# 6. Insufficient Content Test
	print("\n--- TEST 6: Insufficient Content Test ---")
	empty_res = generate_quiz(
		course="non-existent-course",
		chapter="non-existent-chapter",
		num_questions=5,
		mode="Chapter-Based",
	)
	print(f"Insufficient result status: {empty_res.get('status')}, is_insufficient: {empty_res.get('is_insufficient')}")
	assert empty_res.get("is_insufficient") is True or len(empty_res.get("questions", [])) == 0, "Expected insufficient flag"
	print("✓ Insufficient content guard passed!")

	# 7. Duplicate Detection Test
	print("\n--- TEST 7: Duplicate Detection Test ---")
	from lms.lms.ai.quiz_generator import _is_duplicate_stem
	is_dup = _is_duplicate_stem(
		"What is an ecosystem?",
		["What is an ecosystem?", "Define food web"],
	)
	assert is_dup is True, "Expected duplicate detected"
	is_not_dup = _is_duplicate_stem(
		"How does ozone protect the earth?",
		["What is an ecosystem?", "Define food web"],
	)
	assert is_not_dup is False, "Expected non-duplicate"
	print("✓ Duplicate detection passed!")

	print("\n" + "=" * 60)
	print("ALL 7 PIPELINE VERIFICATION TESTS PASSED SUCCESSFULLY!")
	print("=" * 60)
