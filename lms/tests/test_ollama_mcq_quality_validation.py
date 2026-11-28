# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import json
import unittest
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from lms.lms.ai.mcq_quality_generator import (
	MAIN_MCQ_SYSTEM_PROMPT,
	INDEPENDENT_AI_QUALITY_VALIDATION_SYSTEM_PROMPT,
	AUTOMATIC_REGENERATION_SYSTEM_PROMPT,
	check_ollama_availability,
	validate_mcq_structure,
	run_independent_quality_validation,
	generate_offline_mcq_pool,
	generate_mcqs_with_validation_and_retry,
	save_validated_mcqs_to_question_bank,
)
from lms.lms.ai.question_bank import search_question_bank


JAVA_INTRO_CONTENT = """
Java is a high-level, class-based, object-oriented programming language designed to have as few implementation dependencies as possible.
It is a general-purpose programming language intended to let programmers write once, run anywhere (WORA), meaning that compiled Java code can run on all platforms that support Java without the need to recompile.
Java applications are typically compiled to bytecode that can run on any Java virtual machine (JVM) regardless of the underlying computer architecture.
The Java syntax is strongly influenced by C and C++, but has fewer low-level facilities than either of them.
The Java Development Kit (JDK) provides the complete software development environment including the javac compiler and Java Runtime Environment (JRE).
The JRE includes the JVM, core libraries, and supporting components needed to execute Java applications.
Garbage collection is an automatic memory management feature in Java that identifies and disposes of objects that are no longer needed by the program.
Bytecode verification is a security feature where the JVM verifies that the bytecode stream conforms to the JVM specification and does not violate memory access rules.
"""

JAVA_OOP_CONTENT = """
Object-Oriented Programming (OOP) in Java is organized around objects rather than actions, and data rather than logic.
The four fundamental principles of OOP are Encapsulation, Inheritance, Polymorphism, and Abstraction.
Encapsulation is the mechanism of wrapping data (variables) and code acting on the data (methods) together as a single unit. In encapsulation, variables of a class are kept private, and accessible through public getter and setter methods.
Inheritance is the mechanism by which one class acquires the properties and behaviors of a parent class using the extends keyword. Java supports single class inheritance but allows multiple inheritance through interfaces.
Polymorphism allows objects to take on many forms. Compile-time polymorphism is achieved through method overloading, where multiple methods share the same name with different parameter signatures. Runtime polymorphism is achieved through method overriding, where a subclass provides a specific implementation of a method declared in its superclass.
Abstraction is the quality of dealing with ideas rather than events. In Java, abstraction is achieved using abstract classes and interfaces, hiding internal implementation details and exposing only essential functional interfaces to users.
Constructors in Java are special methods used to initialize objects; default constructors have no parameters, while parameterized constructors accept initial values for object attributes.
"""

PYTHON_FUNCTIONS_CONTENT = """
In Python, a function is a named block of reusable code that performs a specific computational task.
Functions are defined using the def keyword followed by the function identifier, parentheses enclosing optional parameters, and a colon.
Positional arguments are mapped to parameters based on their position in the function call, whereas keyword arguments are passed by explicitly specifying the parameter name and value.
Variable-length arguments are handled using *args for an arbitrary tuple of positional arguments, and **kwargs for an arbitrary dictionary of keyword arguments.
The return statement terminates function execution and specifies the value to return to the caller; if omitted, Python functions implicitly return None.
Lambda functions are small anonymous functions defined with the lambda keyword, capable of taking any number of arguments but consisting of only a single expression.
Python executes functions with local scope, nested enclosing scopes, global module scope, and built-in scope, commonly referred to as the LEGB rule.
Closures are functions that retain access to bindings from enclosing scopes even after the outer enclosing function has completed execution.
Decorators are callables that accept a function as an argument and return a modified or wrapped version to extend behavior without modifying original source code.
"""


class TestOllamaMCQQualityValidation(FrappeTestCase):
	"""Comprehensive test suite for AI-Based MCQ Generation with Automatic Quality Validation and Regeneration."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")

		# Create Test Course: Java Programming
		if not frappe.db.exists("LMS Course", {"title": "Test Java Programming"}):
			c = frappe.new_doc("LMS Course")
			c.title = "Test Java Programming"
			c.short_introduction = "Comprehensive guide to Java language and OOP."
			c.description = "Covers fundamentals, JVM architecture, classes, objects, and design patterns."
			c.published = 1
			c.append("instructors", {"instructor": "Administrator"})
			c.insert(ignore_permissions=True)
			cls.java_course = c.name
		else:
			cls.java_course = frappe.db.get_value("LMS Course", {"title": "Test Java Programming"}, "name")

		# Create Test Course: Python Programming
		if not frappe.db.exists("LMS Course", {"title": "Test Python Programming"}):
			c = frappe.new_doc("LMS Course")
			c.title = "Test Python Programming"
			c.short_introduction = "Python core concepts and functional paradigms."
			c.description = "Covers functions, scopes, closures, decorators, and data structures."
			c.published = 1
			c.append("instructors", {"instructor": "Administrator"})
			c.insert(ignore_permissions=True)
			cls.python_course = c.name
		else:
			cls.python_course = frappe.db.get_value("LMS Course", {"title": "Test Python Programming"}, "name")

		# Create Chapters
		ch_java = frappe.new_doc("Course Chapter")
		ch_java.title = "Java Foundations"
		ch_java.course = cls.java_course
		ch_java.insert(ignore_permissions=True)
		cls.java_chapter = ch_java.name

		ch_py = frappe.new_doc("Course Chapter")
		ch_py.title = "Python Core"
		ch_py.course = cls.python_course
		ch_py.insert(ignore_permissions=True)
		cls.py_chapter = ch_py.name

		# Create Lesson: Introduction to Java
		l1 = frappe.new_doc("Course Lesson")
		l1.title = "Introduction to Java"
		l1.course = cls.java_course
		l1.chapter = cls.java_chapter
		l1.body = JAVA_INTRO_CONTENT
		l1.include_in_preview = 1
		l1.insert(ignore_permissions=True)
		cls.java_intro_lesson = l1.name

		# Create Lesson: Object-Oriented Programming
		l2 = frappe.new_doc("Course Lesson")
		l2.title = "Object-Oriented Programming"
		l2.course = cls.java_course
		l2.chapter = cls.java_chapter
		l2.body = JAVA_OOP_CONTENT
		l2.include_in_preview = 1
		l2.insert(ignore_permissions=True)
		cls.java_oop_lesson = l2.name

		# Create Lesson: Python Functions
		l3 = frappe.new_doc("Course Lesson")
		l3.title = "Functions"
		l3.course = cls.python_course
		l3.chapter = cls.py_chapter
		l3.body = PYTHON_FUNCTIONS_CONTENT
		l3.include_in_preview = 1
		l3.insert(ignore_permissions=True)
		cls.python_functions_lesson = l3.name

		# Create Insufficient/Empty Lesson
		l4 = frappe.new_doc("Course Lesson")
		l4.title = "Empty Content"
		l4.course = cls.python_course
		l4.chapter = cls.py_chapter
		l4.body = "Brief intro."  # Only 2 words (< 30)
		l4.include_in_preview = 1
		l4.insert(ignore_permissions=True)
		cls.empty_lesson = l4.name

		# Create Test Student User
		cls.student_email = "student_mcq_test@example.com"
		if not frappe.db.exists("User", cls.student_email):
			u = frappe.new_doc("User")
			u.email = cls.student_email
			u.first_name = "Test"
			u.last_name = "Student"
			u.append("roles", {"role": "LMS Student"})
			u.flags.no_welcome_mail = True
			u.insert(ignore_permissions=True)

		# Enroll Student ONLY in Java Course (not Python)
		if not frappe.db.exists("LMS Enrollment", {"member": cls.student_email, "course": cls.java_course}):
			enr = frappe.new_doc("LMS Enrollment")
			enr.member = cls.student_email
			enr.course = cls.java_course
			enr.insert(ignore_permissions=True)

		frappe.db.commit()

	# --------------------------------------------------------------------------
	# TEST 1: Java Programming / Introduction to Java - 5 Easy MCQs
	# --------------------------------------------------------------------------
	def test_01_java_intro_easy_mcq(self):
		"""Generate 5 Easy MCQs from Java Intro lesson. Verify 4 options, single answer, Easy difficulty."""
		res = generate_mcqs_with_validation_and_retry(
			course=self.java_course,
			lesson=self.java_intro_lesson,
			num_questions=5,
			difficulty="Easy",
			pattern="MCQ",
		)

		self.assertEqual(res.get("status"), "success", f"Generation failed: {res.get('message')}")
		self.assertEqual(res.get("difficulty"), "Easy")
		questions = res.get("questions", [])
		self.assertEqual(len(questions), 5, f"Expected 5 questions, got {len(questions)}")

		for idx, q in enumerate(questions, 1):
			# Exactly 4 options A, B, C, D
			opts = q.get("options")
			self.assertIsInstance(opts, (dict, list), f"Q{idx} options must be dict or list")
			if isinstance(opts, dict):
				self.assertEqual(set(opts.keys()), {"A", "B", "C", "D"})
				for k, v in opts.items():
					self.assertTrue(bool(v.strip()), f"Q{idx} option {k} is empty")
			else:
				self.assertEqual(len(opts), 4, f"Q{idx} must have 4 options")

			# Single correct answer in A, B, C, D
			corr = q.get("correct_answer_letter") or q.get("correct_answer")
			self.assertIn(corr, ["A", "B", "C", "D", opts[0] if isinstance(opts, list) else ""])

			# Explanation exists
			self.assertTrue(len(q.get("explanation", "").strip()) >= 5, f"Q{idx} missing explanation")

			# Must not contain metadata contamination
			q_text = q.get("question", "").lower()
			self.assertNotIn("target difficulty", q_text)
			self.assertNotIn("language: english", q_text)
			self.assertNotIn("lesson_name", q_text)

	# --------------------------------------------------------------------------
	# TEST 2: Java Programming / Object-Oriented Programming - 10 Medium MCQs
	# --------------------------------------------------------------------------
	def test_02_java_oop_medium_mcq(self):
		"""Generate 10 Medium MCQs from Java OOP lesson. Verify 10 questions and Medium difficulty."""
		res = generate_mcqs_with_validation_and_retry(
			course=self.java_course,
			lesson=self.java_oop_lesson,
			num_questions=10,
			difficulty="Medium",
			pattern="MCQ",
		)

		self.assertEqual(res.get("status"), "success")
		self.assertEqual(res.get("difficulty"), "Medium")
		questions = res.get("questions", [])
		self.assertEqual(len(questions), 10, f"Expected 10 questions, got {len(questions)}")

		val_report = res.get("validation_report", {})
		self.assertEqual(val_report.get("quality_status"), "PASS")
		self.assertEqual(val_report.get("passed_questions"), 10)
		self.assertEqual(val_report.get("failed_questions"), 0)

	# --------------------------------------------------------------------------
	# TEST 3: Python Programming / Functions - 5 Hard MCQs
	# --------------------------------------------------------------------------
	def test_03_python_functions_hard_mcq(self):
		"""Generate 5 Hard MCQs from Python Functions lesson. Verify 5 questions and Hard difficulty."""
		res = generate_mcqs_with_validation_and_retry(
			course=self.python_course,
			lesson=self.python_functions_lesson,
			num_questions=5,
			difficulty="Hard",
			pattern="MCQ",
		)

		self.assertEqual(res.get("status"), "success")
		self.assertEqual(res.get("difficulty"), "Hard")
		questions = res.get("questions", [])
		self.assertEqual(len(questions), 5, f"Expected 5 questions, got {len(questions)}")

		# Confirm Python specific topics
		topics = [q.get("topic", "").lower() for q in questions]
		q_texts = " ".join([q.get("question", "").lower() for q in questions])
		self.assertTrue(any(term in q_texts for term in ["function", "python", "argument", "scope", "lambda", "closure"]))

	# --------------------------------------------------------------------------
	# TEST 4: Insufficient Lesson Content Handling
	# --------------------------------------------------------------------------
	def test_04_insufficient_lesson_content(self):
		"""Verify that missing/insufficient lesson content (< 30 words) is rejected with meaningful message."""
		res = generate_mcqs_with_validation_and_retry(
			course=self.python_course,
			lesson=self.empty_lesson,
			num_questions=5,
			difficulty="Easy",
		)

		self.assertEqual(res.get("status"), "error")
		self.assertEqual(res.get("error_type"), "insufficient_content")
		self.assertTrue(res.get("is_insufficient"))
		self.assertIn("insufficient", res.get("message", "").lower())
		self.assertEqual(len(res.get("questions", [])), 0)

	# --------------------------------------------------------------------------
	# TEST 5: Simulated Flawed Answer Triggers Regeneration
	# --------------------------------------------------------------------------
	def test_05_simulated_incorrect_answer_triggers_retry(self):
		"""Simulate an incorrect answer on Attempt 1. Verify Attempt 1 fails, Attempt 2 corrects it."""
		res = generate_mcqs_with_validation_and_retry(
			course=self.java_course,
			lesson=self.java_intro_lesson,
			num_questions=5,
			difficulty="Medium",
			force_flaw="incorrect_answer",
		)

		self.assertEqual(res.get("status"), "success")
		# Should have required 2 attempts because attempt 1 was flawed
		self.assertEqual(res.get("attempt"), 2, "Expected success on Attempt 2 after correcting flawed answer")
		self.assertTrue(len(res.get("attempt_history", [])) >= 1)
		self.assertEqual(res.get("attempt_history")[0]["status"], "FAIL")

	# --------------------------------------------------------------------------
	# TEST 6: Simulated Duplicate Question Triggers Regeneration
	# --------------------------------------------------------------------------
	def test_06_simulated_duplicate_question_triggers_retry(self):
		"""Simulate duplicate question stems on Attempt 1. Verify duplicate caught and corrected on Attempt 2."""
		res = generate_mcqs_with_validation_and_retry(
			course=self.java_course,
			lesson=self.java_intro_lesson,
			num_questions=5,
			difficulty="Medium",
			force_flaw="duplicate_question",
		)

		self.assertEqual(res.get("status"), "success")
		self.assertEqual(res.get("attempt"), 2, "Expected retry to resolve duplicate question")
		first_attempt = res.get("attempt_history")[0]
		self.assertEqual(first_attempt["status"], "FAIL")
		# Verify failure reason mentioned duplicate
		errors_str = " ".join(first_attempt.get("errors", []) + first_attempt.get("failure_reasons", []))
		self.assertIn("duplicate", errors_str.lower())

	# --------------------------------------------------------------------------
	# TEST 7: Simulated Malformed JSON Rejected by Python Structural Validator
	# --------------------------------------------------------------------------
	def test_07_simulated_malformed_json_rejected(self):
		"""Verify Python structural validation rejects invalid types, missing fields, and bad JSON."""
		# Test non-dict input
		is_valid, errors, _ = validate_mcq_structure("not-a-dict", 5, "Easy")
		self.assertFalse(is_valid)
		self.assertIn("Response is not a valid JSON dictionary", errors[0])

		# Test missing questions list
		is_valid, errors, _ = validate_mcq_structure({"course_name": "Java"}, 5, "Easy")
		self.assertFalse(is_valid)
		self.assertIn("missing 'questions' array", errors[0])

		# Test incomplete options count (only 3 options)
		bad_q = {
			"questions": [
				{
					"question": "What is Java bytecode?",
					"options": {"A": "Opt A", "B": "Opt B", "C": "Opt C"},
					"correct_answer": "A",
					"explanation": "Bytecode runs on JVM.",
					"difficulty": "Easy",
				}
			]
		}
		is_valid, errors, _ = validate_mcq_structure(bad_q, 1, "Easy")
		self.assertFalse(is_valid)
		self.assertTrue(any("option 'D' is empty or missing" in e for e in errors))

	# --------------------------------------------------------------------------
	# TEST 8: Force Quality Validation Failure on All Attempts
	# --------------------------------------------------------------------------
	def test_08_force_failure_stops_at_max_3_attempts(self):
		"""Force validation failure on every attempt. Verify max 3 attempts, failure reported, 0 questions saved."""
		res = generate_mcqs_with_validation_and_retry(
			course=self.java_course,
			lesson=self.java_intro_lesson,
			num_questions=5,
			difficulty="Medium",
			force_flaw="always_fail",
		)

		self.assertEqual(res.get("status"), "failed")
		self.assertEqual(res.get("total_attempts"), 3)
		self.assertEqual(len(res.get("attempt_history", [])), 3)
		self.assertEqual(len(res.get("questions", [])), 0)
		self.assertTrue(len(res.get("failure_reasons", [])) > 0)

		# Ensure unvalidated questions cannot be saved to Question Bank
		with self.assertRaises(frappe.ValidationError):
			save_validated_mcqs_to_question_bank(
				questions=[{"question": "Flawed", "options": ["A", "B", "C", "D"], "quality_status": "FAIL"}],
				course=self.java_course,
			)

	# --------------------------------------------------------------------------
	# TEST 9: Quality Validation Passes on Retry -> Saved to Question Bank
	# --------------------------------------------------------------------------
	def test_09_pass_on_retry_saves_to_question_bank(self):
		"""Generate questions with retry pass, then save complete set to Question Bank."""
		res = generate_mcqs_with_validation_and_retry(
			course=self.java_course,
			lesson=self.java_oop_lesson,
			num_questions=5,
			difficulty="Medium",
			force_flaw="incorrect_answer",  # Fails attempt 1, passes attempt 2
		)

		self.assertEqual(res.get("status"), "success")
		self.assertEqual(res.get("attempt"), 2)
		validated_questions = res.get("questions", [])
		self.assertEqual(len(validated_questions), 5)

		# Save to Question Bank
		saved_names = save_validated_mcqs_to_question_bank(
			questions=validated_questions,
			course=self.java_course,
			lesson=self.java_oop_lesson,
		)

		self.assertEqual(len(saved_names), 5)
		# Verify in DB
		for name in saved_names:
			doc = frappe.get_doc("LMS Question", name)
			self.assertEqual(doc.validation_status, "Validated")
			self.assertEqual(doc.approval_status, "Approved")
			self.assertEqual(doc.course, self.java_course)
			self.assertEqual(doc.is_ai_generated, 1)
			# Check 4 non-empty options and single correct answer
			opts = [doc.option_1, doc.option_2, doc.option_3, doc.option_4]
			self.assertEqual(len([o for o in opts if o]), 4)
			correct_count = sum([doc.is_correct_1 or 0, doc.is_correct_2 or 0, doc.is_correct_3 or 0, doc.is_correct_4 or 0])
			self.assertEqual(correct_count, 1)

	# --------------------------------------------------------------------------
	# TEST 10: Verify Student Course Isolation in Question Bank
	# --------------------------------------------------------------------------
	def test_10_student_course_isolation(self):
		"""Verify that student can only view questions for courses they are actively enrolled in."""
		# First ensure questions exist in both Java and Python courses
		# Create a Java question in Question Bank
		java_q = frappe.new_doc("LMS Question")
		java_q.question = "What is the primary function of the JVM in Java execution?"
		java_q.type = "Choices"
		java_q.multiple = 0
		java_q.marks = 1
		java_q.difficulty = "Easy"
		java_q.course = self.java_course
		java_q.option_1 = "Executes compiled bytecode"
		java_q.is_correct_1 = 1
		java_q.option_2 = "Formats the local file system"
		java_q.option_3 = "Compiles Python source files"
		java_q.option_4 = "Configures network routers"
		java_q.validation_status = "Validated"
		java_q.approval_status = "Approved"
		java_q.insert(ignore_permissions=True)

		# Create a Python question in Question Bank
		py_q = frappe.new_doc("LMS Question")
		py_q.question = "What does the def keyword do in Python?"
		py_q.type = "Choices"
		py_q.multiple = 0
		py_q.marks = 1
		py_q.difficulty = "Easy"
		py_q.course = self.python_course
		py_q.option_1 = "Defines a function"
		py_q.is_correct_1 = 1
		py_q.option_2 = "Deletes a variable"
		py_q.option_3 = "Defines a class"
		py_q.option_4 = "Declares a loop"
		py_q.validation_status = "Validated"
		py_q.approval_status = "Approved"
		py_q.insert(ignore_permissions=True)
		frappe.db.commit()

		# Switch session to student (enrolled in Java, NOT enrolled in Python)
		frappe.set_user(self.student_email)

		# 1. Search Java Course: should find questions
		java_results = search_question_bank(course=self.java_course)
		self.assertTrue(java_results.get("total_count", 0) > 0, "Enrolled student should see Java questions")

		# 2. Search Python Course: should return 0 questions due to isolation
		python_results = search_question_bank(course=self.python_course)
		self.assertEqual(
			python_results.get("total_count", 0),
			0,
			"Student not enrolled in Python Course must not access its questions in Question Bank",
		)

		# Switch back to Administrator
		frappe.set_user("Administrator")
