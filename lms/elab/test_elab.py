# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

from __future__ import annotations

import base64
import unittest
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import now_datetime

from lms.elab import api, evaluation, reports
from lms.elab.execution import execution_service, judge0_adapter, piston_adapter, sql_execution_adapter
from lms.elab.execution.language_registry import SUPPORTED_LANGUAGES


def _b64(text: str) -> str:
	return base64.b64encode(text.encode("utf-8")).decode("ascii")


def _make_user(email: str, roles: list[str]) -> str:
	if frappe.db.exists("User", email):
		return email
	user = frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": email.split("@")[0].title(),
			"enabled": 1,
			"user_type": "System User",
		}
	)
	for r in roles:
		if frappe.db.exists("Role", r):
			user.append("roles", {"role": r})
	user.insert(ignore_permissions=True)
	return user.name


class TestIzensphereELab(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.teacher = _make_user("elab_teacher@example.com", ["Instructor", "Course Creator"])
		cls.student1 = _make_user("elab_student1@example.com", ["LMS Student"])
		cls.student2 = _make_user("elab_student2@example.com", ["LMS Student"])
		cls.principal = _make_user("elab_principal@example.com", ["Principal"])

		# Create a test course (Principal publishes courses in Izensphere LMS)
		frappe.set_user(cls.principal)
		cls.course = frappe.get_doc(
			{
				"doctype": "LMS Course",
				"title": "e-Lab Test Course",
				"short_introduction": "Course for e-Lab automated tests",
				"description": "Course for e-Lab automated tests",
				"published": 1,
				"instructors": [{"instructor": cls.teacher}],
			}
		).insert(ignore_permissions=True)
		frappe.set_user(cls.teacher)

		# Enroll student1 in course (student2 is NOT enrolled)
		frappe.get_doc(
			{
				"doctype": "LMS Enrollment",
				"course": cls.course.name,
				"member": cls.student1,
				"member_type": "Student",
			}
		).insert(ignore_permissions=True)

		# Create Programming Lab linked to course
		cls.lab = frappe.get_doc(
			{
				"doctype": "Programming Lab",
				"title": "Data Structures Lab",
				"course": cls.course.name,
				"instructor": cls.teacher,
				"published": 1,
			}
		).insert(ignore_permissions=True)

		# Create Standalone Lab
		cls.standalone_lab = frappe.get_doc(
			{
				"doctype": "Programming Lab",
				"title": "Standalone Python Sandbox",
				"instructor": cls.teacher,
				"is_standalone": 1,
				"published": 1,
			}
		).insert(ignore_permissions=True)

		# Create Combined-mode Experiment
		cls.experiment = frappe.get_doc(
			{
				"doctype": "Lab Experiment",
				"title": "Sum of Two Numbers",
				"programming_lab": cls.lab.name,
				"problem_statement": "<p>Read two integers and print their sum.</p>",
				"difficulty": "Beginner",
				"evaluation_mode": "Combined",
				"total_marks": 20,
				"automatic_marks": 10,
				"manual_marks": 10,
				"published": 1,
			}
		).insert(ignore_permissions=True)

		# Public and Hidden Test Cases
		frappe.get_doc(
			{
				"doctype": "Lab Test Case",
				"experiment": cls.experiment.name,
				"title": "Public Case 1",
				"is_hidden": 0,
				"input_data": "2 3",
				"expected_output": "5",
				"marks": 5,
				"sequence_order": 1,
			}
		).insert(ignore_permissions=True)

		frappe.get_doc(
			{
				"doctype": "Lab Test Case",
				"experiment": cls.experiment.name,
				"title": "Hidden Case 2",
				"is_hidden": 1,
				"input_data": "100 250",
				"expected_output": "350",
				"marks": 5,
				"sequence_order": 2,
			}
		).insert(ignore_permissions=True)

		# SQL Experiment
		cls.sql_experiment = frappe.get_doc(
			{
				"doctype": "Lab Experiment",
				"title": "SQL Students Query",
				"programming_lab": cls.lab.name,
				"problem_statement": "<p>Select names of students with score >= 80 ordered by score DESC.</p>",
				"evaluation_mode": "Automatic",
				"total_marks": 10,
				"automatic_marks": 10,
				"manual_marks": 0,
				"is_sql_exercise": 1,
				"sql_setup_script": (
					"CREATE TABLE learners (id INT, name TEXT, score INT);\n"
					"INSERT INTO learners VALUES (1, 'Alice', 92), (2, 'Bob', 75), (3, 'Charlie', 85);"
				),
				"sql_expected_query": "SELECT name FROM learners WHERE score >= 80 ORDER BY score DESC;",
				"published": 1,
			}
		).insert(ignore_permissions=True)

		frappe.get_doc(
			{
				"doctype": "Lab Test Case",
				"experiment": cls.sql_experiment.name,
				"title": "SQL Result Match",
				"is_hidden": 0,
				"input_data": "SELECT name FROM learners WHERE score >= 80 ORDER BY score DESC;",
				"expected_output": "Alice\nCharlie",
				"marks": 10,
			}
		).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_01_course_access_and_student_isolation(self):
		frappe.set_user(self.student1)
		res1 = api.get_my_labs()
		lab_names = [l["name"] for l in res1["labs"]]
		self.assertIn(self.lab.name, lab_names)

		# Enrolled student sees only public test cases
		details = api.get_experiment_details(self.experiment.name)
		self.assertEqual(len(details["public_test_cases"]), 1)
		self.assertEqual(details["public_test_cases"][0]["title"], "Public Case 1")

		# Unenrolled student2 cannot access course lab
		frappe.set_user(self.student2)
		res2 = api.get_my_labs()
		self.assertNotIn(self.lab.name, [l["name"] for l in res2["labs"]])
		with self.assertRaises(frappe.PermissionError):
			api.get_experiment_details(self.experiment.name)

		# Student2 can self-enroll in standalone lab
		api.enroll_in_lab(self.standalone_lab.name)
		res2_after = api.get_my_labs()
		self.assertIn(self.standalone_lab.name, [l["name"] for l in res2_after["labs"]])

	def test_02_experiment_marks_validation(self):
		frappe.set_user(self.teacher)
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "Lab Experiment",
					"title": "Invalid Split",
					"programming_lab": self.lab.name,
					"problem_statement": "<p>Test</p>",
					"evaluation_mode": "Combined",
					"total_marks": 20,
					"automatic_marks": 15,
					"manual_marks": 10,
				}
			).insert()

	def test_03_draft_saving_and_isolation(self):
		frappe.set_user(self.student1)
		saved = api.save_lab_draft(
			experiment=self.experiment.name,
			language="Python",
			source_code="print(sum(map(int, input().split())))",
			custom_input="2 3",
		)
		self.assertTrue(saved["draft"])
		details = api.get_experiment_details(self.experiment.name)
		self.assertEqual(len(details["drafts"]), 1)
		self.assertIn("sum", details["drafts"][0]["source_code"])

	def test_04_sql_isolated_execution_and_security(self):
		# Valid SQL query works in isolated SQLite
		res = sql_execution_adapter.execute_sql(
			student_sql="SELECT name, score FROM learners WHERE score >= 80 ORDER BY score DESC;",
			setup_script=self.sql_experiment.sql_setup_script,
		)
		self.assertEqual(res["status"], "Accepted")
		self.assertEqual(res["rows"], [["Alice", 92], ["Charlie", 85]])

		# Dangerous operations blocked
		bad_res = sql_execution_adapter.execute_sql(
			student_sql="ATTACH DATABASE '/tmp/evil.db' AS evil;",
			setup_script="",
		)
		self.assertEqual(bad_res["status"], "Runtime Error")
		self.assertIn("Disallowed", bad_res["stderr"])

		pragma_res = sql_execution_adapter.execute_sql(
			student_sql="PRAGMA table_info(learners);",
			setup_script=self.sql_experiment.sql_setup_script,
		)
		self.assertEqual(pragma_res["status"], "Runtime Error")

		# Submit SQL solution and verify automatic grading
		frappe.set_user(self.student1)
		sub = api.submit_lab_solution(
			experiment=self.sql_experiment.name,
			language="SQL",
			source_code="SELECT name FROM learners WHERE score >= 80 ORDER BY score DESC;",
		)
		self.assertEqual(sub["submission"]["automatic_marks"], 10.0)
		self.assertEqual(sub["submission"]["evaluation_status"], "Published")

	def test_05_judge0_and_piston_all_languages_and_errors(self):
		# Verify Judge0 adapter across all non-SQL languages with mocked HTTP
		for lang in [l for l in SUPPORTED_LANGUAGES if l != "SQL"]:
			mock_get = MagicMock(status_code=200, json=lambda: [{"id": 71, "name": "Python (3.8.1)"}])
			mock_post = MagicMock(
				status_code=201,
				json=lambda: {
					"token": f"tok-{lang}",
					"status": {"id": 3, "description": "Accepted"},
					"stdout": _b64("OK\n"),
					"stderr": None,
					"compile_output": None,
					"time": "0.02",
					"memory": 2048,
					"language": {"name": lang},
				},
			)
			with patch("lms.elab.execution.judge0_adapter.requests.get", return_value=mock_get), patch(
				"lms.elab.execution.judge0_adapter.requests.post", return_value=mock_post
			):
				res = judge0_adapter.execute_code(language=lang, source_code="code", stdin="")
				self.assertEqual(res["status"], "Accepted")
				self.assertEqual(res["stdout"], "OK\n")

		# Verify Piston adapter across all non-SQL languages with mocked HTTP
		for lang in [l for l in SUPPORTED_LANGUAGES if l != "SQL"]:
			mock_get = MagicMock(status_code=200, json=lambda: [{"language": lang.lower(), "version": "1.0", "aliases": []}])
			mock_post = MagicMock(
				status_code=200,
				json=lambda: {
					"language": lang.lower(),
					"version": "1.0",
					"run": {"stdout": "PISTON_OK\n", "stderr": "", "code": 0, "signal": None},
				},
			)
			with patch("lms.elab.execution.piston_adapter.requests.get", return_value=mock_get), patch(
				"lms.elab.execution.piston_adapter.requests.post", return_value=mock_post
			):
				res = piston_adapter.execute_code(language=lang, source_code="code", stdin="")
				self.assertEqual(res["status"], "Accepted")
				self.assertEqual(res["stdout"], "PISTON_OK\n")

		# Verify Compilation Error & Timeout mapping
		mock_ce = MagicMock(
			status_code=201,
			json=lambda: {
				"token": "tok-ce",
				"status": {"id": 6, "description": "Compilation Error"},
				"compile_output": _b64("error: expected ';'"),
			},
		)
		with patch("lms.elab.execution.judge0_adapter.requests.get", side_effect=Exception("skip")), patch(
			"lms.elab.execution.judge0_adapter.requests.post", return_value=mock_ce
		):
			ce_res = judge0_adapter.execute_code(language="C", source_code="int main() {")
			self.assertEqual(ce_res["status"], "Compilation Error")
			self.assertIn("expected ';'", ce_res["compile_output"])

	def test_06_provider_fallback_behavior(self):
		settings = frappe.get_doc("e-Lab Settings")
		settings.default_provider = "Judge0"
		settings.fallback_provider = "Piston"
		settings.enable_fallback = 1
		settings.allow_fallback_on_evaluation = 0
		settings.save(ignore_permissions=True)

		with patch("lms.elab.execution.judge0_adapter.execute_code", side_effect=ConnectionError("Judge0 down")), patch(
			"lms.elab.execution.piston_adapter.execute_code",
			return_value={
				"provider": "Piston",
				"language": "Python",
				"runtime_version": "python 3.11",
				"status": "Accepted",
				"stdout": "fallback_ok\n",
				"stderr": "",
				"compile_output": "",
				"execution_time_ms": 12.0,
				"memory_kb": 0.0,
				"api_latency_ms": 12.0,
			},
		):
			# Test run uses fallback when enable_fallback=1
			res = execution_service.execute_program(
				experiment=self.experiment.name,
				student=self.student1,
				language="Python",
				source_code="print('fallback_ok')",
				is_evaluation=False,
			)
			self.assertTrue(res.get("fallback_used"))
			self.assertEqual(res["provider"], "Piston")

			# Evaluation MUST NOT silently fall back when allow_fallback_on_evaluation=0
			eval_res = execution_service.execute_program(
				experiment=self.experiment.name,
				student=self.student1,
				language="Python",
				source_code="print('fallback_ok')",
				is_evaluation=True,
			)
			self.assertEqual(eval_res["status"], "Internal Error")
			self.assertIn("unavailable", eval_res["stderr"])

	def test_07_automatic_hidden_test_protection_and_combined_grading(self):
		frappe.set_user(self.student1)

		def fake_exec(language, source_code, stdin="", **kwargs):
			# Return 5 for "2 3" and 999 (wrong) for "100 250"
			out = "5\n" if stdin.strip() == "2 3" else "999\n"
			return {
				"provider": "Judge0",
				"language": language,
				"runtime_version": "Python 3.11",
				"status": "Accepted",
				"stdout": out,
				"stderr": "",
				"compile_output": "",
				"execution_time_ms": 15.0,
				"memory_kb": 1024.0,
				"api_latency_ms": 20.0,
			}

		with patch("lms.elab.execution.judge0_adapter.execute_code", side_effect=fake_exec):
			sub_res = api.submit_lab_solution(
				experiment=self.experiment.name,
				language="Python",
				source_code="print(5)",
			)

		sub = sub_res["submission"]
		# Passed 1 of 2 test cases (5 of 10 auto marks)
		self.assertEqual(sub["passed_test_cases"], 1)
		self.assertEqual(sub["total_test_cases"], 2)
		self.assertEqual(sub["automatic_marks"], 5.0)

		# Hidden test case details MUST be masked for student!
		hidden_rows = [r for r in sub_res["test_case_results"] if r["is_hidden"]]
		self.assertEqual(len(hidden_rows), 1)
		self.assertEqual(hidden_rows[0]["expected_output"], "[Hidden]")
		self.assertEqual(hidden_rows[0]["actual_output"], "[Hidden]")

		# Teacher evaluates manual marks (8 out of 10) -> Final = 5 + 8 = 13
		frappe.set_user(self.teacher)
		eval_res = api.evaluate_submission(
			submission=sub["name"],
			manual_marks=8.0,
			comments="Good logic, fix large input handling.",
			status="Published",
		)
		self.assertEqual(eval_res["final_marks"], 13.0)
		self.assertEqual(eval_res["published"], 1)

		# Exceeding manual marks limit without override must fail
		with self.assertRaises(frappe.ValidationError):
			api.evaluate_submission(submission=sub["name"], manual_marks=15.0, status="Published")

		# Student cannot view hidden test cases directly via DocType
		frappe.set_user(self.student1)
		self.assertFalse(frappe.has_permission("Lab Test Case", "read", user=self.student1))

	def test_08_principal_analytics_and_reports(self):
		frappe.set_user(self.principal)
		analytics = api.get_lab_analytics()
		self.assertIn("summary", analytics)
		self.assertGreaterEqual(analytics["summary"]["total_labs"], 2)

		report = reports.get_elab_report("language_usage")
		self.assertIn("columns", report)
		csv_data = reports.export_elab_report_csv("submission_history")
		self.assertIn("Submission", csv_data["csv"])
