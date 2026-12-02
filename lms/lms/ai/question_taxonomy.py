# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

from __future__ import annotations

from typing import Any

QUESTION_TYPES: dict[str, dict[str, Any]] = {
	"Multiple Choice": {"lms_type": "Choices", "multiple": 0, "requires_image": False},
	"Multiple Select": {"lms_type": "Choices", "multiple": 1, "requires_image": False},
	"True or False": {"lms_type": "Choices", "multiple": 0, "requires_image": False},
	"Fill in the Blanks": {"lms_type": "User Input", "multiple": 0, "requires_image": False},
	"Matching": {"lms_type": "Open Ended", "multiple": 0, "requires_image": False},
	"Short Answer": {"lms_type": "Open Ended", "multiple": 0, "requires_image": False},
	"Long Answer": {"lms_type": "Open Ended", "multiple": 0, "requires_image": False},
	"Assertion and Reasoning": {"lms_type": "Choices", "multiple": 0, "requires_image": False},
	"Case-Based": {"lms_type": "Open Ended", "multiple": 0, "requires_image": False},
	"Scenario-Based": {"lms_type": "Open Ended", "multiple": 0, "requires_image": False},
	"Diagram-Based": {"lms_type": "Open Ended", "multiple": 0, "requires_image": True},
	"Image Interpretation": {"lms_type": "Choices", "multiple": 0, "requires_image": True},
	"Graph Interpretation": {"lms_type": "Choices", "multiple": 0, "requires_image": True},
	"Code Analysis": {"lms_type": "Choices", "multiple": 0, "requires_image": False},
	"Output Prediction": {"lms_type": "User Input", "multiple": 0, "requires_image": False},
	"Debugging": {"lms_type": "Open Ended", "multiple": 0, "requires_image": False},
	"Application-Based": {"lms_type": "Open Ended", "multiple": 0, "requires_image": False},
}

COGNITIVE_LEVELS = [
	"Remember",
	"Understand",
	"Apply",
	"Analyse",
	"Evaluate",
	"Create",
]

DIFFICULTY_LEVELS = ["Easy", "Medium", "Hard"]


def get_taxonomy_metadata() -> dict[str, Any]:
	return {
		"question_types": list(QUESTION_TYPES.keys()),
		"cognitive_levels": COGNITIVE_LEVELS,
		"difficulty_levels": DIFFICULTY_LEVELS,
	}


def map_to_lms_question_type(subtype: str) -> tuple[str, int]:
	spec = QUESTION_TYPES.get(subtype)
	if not spec:
		return "Choices", 0
	return spec["lms_type"], int(spec["multiple"])


def validate_examination_blueprint(blueprint: dict[str, Any]) -> dict[str, Any]:
	"""Validate an examination blueprint (section totals, marks, difficulty & cognitive splits)."""
	errors: list[str] = []
	warnings: list[str] = []

	max_marks = int(blueprint.get("total_marks") or 0)
	sections = blueprint.get("sections") or []
	if max_marks <= 0:
		errors.append("Maximum marks must be greater than 0.")
	if not sections:
		errors.append("Blueprint must define at least one section.")

	computed_total = 0
	for idx, sec in enumerate(sections, start=1):
		q_count = int(sec.get("question_count") or 0)
		q_marks = float(sec.get("marks_per_question") or 0)
		sec_total = q_count * q_marks
		computed_total += sec_total
		if q_count <= 0 or q_marks <= 0:
			errors.append(f"Section {idx} ({sec.get('title', 'Untitled')}) must have positive question count and marks.")
		q_type = sec.get("question_type")
		if q_type and q_type not in QUESTION_TYPES:
			warnings.append(f"Section {idx} uses custom question type '{q_type}'.")

	if sections and max_marks > 0 and abs(computed_total - max_marks) > 0.01:
		errors.append(
			f"Section marks sum ({computed_total}) does not match maximum paper marks ({max_marks})."
		)

	diff = blueprint.get("difficulty_distribution") or {}
	if diff:
		diff_sum = sum(float(diff.get(k) or 0) for k in DIFFICULTY_LEVELS)
		if abs(diff_sum - 100) > 1:
			errors.append(f"Difficulty distribution must sum to 100% (got {diff_sum}%).")

	cog = blueprint.get("cognitive_distribution") or {}
	if cog:
		cog_sum = sum(float(cog.get(k) or 0) for k in COGNITIVE_LEVELS)
		if abs(cog_sum - 100) > 1:
			errors.append(f"Cognitive level distribution must sum to 100% (got {cog_sum}%).")

	return {"valid": len(errors) == 0, "errors": errors, "warnings": warnings, "computed_total_marks": computed_total}
