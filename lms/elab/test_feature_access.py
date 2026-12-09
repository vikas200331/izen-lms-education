# Copyright (c) 2026, Izensphere and Contributors
# See license.txt

import frappe
from frappe.utils import add_days, nowdate

from lms.elab.feature_access import (
	get_course_lab_access,
	resolve_course_batch_lab_access,
	update_batch_lab_config,
	update_course_lab_config,
)
from lms.lms.test_helpers import BaseTestUtils


class TestCourseBatchLabFeatureAccess(BaseTestUtils):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		self.principal = self._create_user("fa-principal@example.com", "FA", "Principal", ["Principal"])
		self.instructor = self._create_user("fa-inst@example.com", "FA", "Instructor", ["Instructor", "Course Creator"])
		self.student = self._create_user("fa-student@example.com", "FA", "Student", ["LMS Student"])
		self.outsider = self._create_user("fa-outsider@example.com", "FA", "Outsider", ["LMS Student"])

		self.math_course = self._create_course(title="FA Math Course", instructor=self.instructor.name)
		self.py_course = self._create_course(title="FA Python Course", instructor=self.instructor.name)

		self._create_evaluator(evaluator_email=self.instructor.name)
		self.batch_inherit = self._create_batch(
			self.py_course.name,
			instructor=self.instructor.name,
			title="FA Batch Inherit",
			evaluator=self.instructor.name,
		)
		self.batch_custom = self._create_batch(
			self.py_course.name,
			instructor=self.instructor.name,
			title="FA Batch Custom",
			evaluator=self.instructor.name,
		)
		self.batch_disabled = self._create_batch(
			self.py_course.name,
			instructor=self.instructor.name,
			title="FA Batch Disabled",
			evaluator=self.instructor.name,
		)

		for b in (self.batch_inherit.name, self.batch_custom.name, self.batch_disabled.name):
			enr = frappe.get_doc({"doctype": "LMS Batch Enrollment", "member": self.student.name, "batch": b})
			enr.insert(ignore_permissions=True)
			self.cleanup_items.append(("LMS Batch Enrollment", enr.name))

		math_enr = frappe.get_doc({"doctype": "LMS Enrollment", "member": self.student.name, "course": self.math_course.name})
		math_enr.insert(ignore_permissions=True)
		self.cleanup_items.append(("LMS Enrollment", math_enr.name))

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def test_course_and_batch_resolution_rules(self):
		frappe.set_user(self.principal.name)

		# 1. Non-programming course (Math): e-Lab OFF -> IDE cannot be enabled
		with self.assertRaises(frappe.ValidationError):
			update_course_lab_config(
				course=self.math_course.name,
				enable_elab=0,
				enable_ide_workspace=1,
			)

		math_res = resolve_course_batch_lab_access(self.math_course.name, user=self.student.name)
		self.assertFalse(math_res["enable_elab"])
		self.assertFalse(math_res["enable_ide"])
		self.assertEqual(math_res["modules"], [])

		# 2. Python course: e-Lab ON, IDE ON, languages Python & SQL
		update_course_lab_config(
			course=self.py_course.name,
			enable_elab=1,
			enable_ide_workspace=1,
			supported_programming_languages="Python, SQL",
			allow_batch_level_customization=1,
		)

		# Batch Inherit -> gets e-Lab ON, IDE ON, [Python, SQL]
		res_inh = resolve_course_batch_lab_access(self.py_course.name, self.batch_inherit.name, user=self.student.name)
		self.assertTrue(res_inh["enable_elab"])
		self.assertTrue(res_inh["enable_ide"])
		self.assertEqual(res_inh["allowed_languages"], ["Python", "SQL"])
		self.assertEqual(res_inh["modules"], ["Practical Lab", "IDE Workspace"])

		# Batch Custom -> restricts IDE OFF and languages to Python only (C++ ignored because not in course)
		update_batch_lab_config(
			batch=self.batch_custom.name,
			lab_config_mode="Customize Batch Settings",
			enable_elab=1,
			enable_ide_workspace=0,
			allowed_programming_languages="Python, C++",
		)
		res_cust = resolve_course_batch_lab_access(self.py_course.name, self.batch_custom.name, user=self.student.name)
		self.assertTrue(res_cust["enable_elab"])
		self.assertFalse(res_cust["enable_ide"])
		self.assertEqual(res_cust["allowed_languages"], ["Python"])
		self.assertEqual(res_cust["modules"], ["Practical Lab", "Practical Assignments"])

		# Batch Disabled -> both hidden & denied
		update_batch_lab_config(batch=self.batch_disabled.name, lab_config_mode="Disable for This Batch")
		res_dis = resolve_course_batch_lab_access(self.py_course.name, self.batch_disabled.name, user=self.student.name)
		self.assertFalse(res_dis["enable_elab"])
		self.assertFalse(res_dis["enable_ide"])
		self.assertEqual(res_dis["modules"], [])

		# Outsider (not enrolled) -> denied
		res_out = resolve_course_batch_lab_access(self.py_course.name, self.batch_inherit.name, user=self.outsider.name)
		self.assertFalse(res_out["has_access"])

		# Date window expired -> denied
		update_batch_lab_config(
			batch=self.batch_inherit.name,
			lab_config_mode="Inherit Course Settings",
			lab_access_end_date=add_days(nowdate(), -1),
		)
		res_exp = resolve_course_batch_lab_access(self.py_course.name, self.batch_inherit.name, user=self.student.name)
		self.assertFalse(res_exp["enable_elab"])

	def test_student_cannot_modify_configs(self):
		frappe.set_user(self.student.name)
		with self.assertRaises(frappe.PermissionError):
			update_course_lab_config(course=self.py_course.name, enable_elab=1)
		with self.assertRaises(frappe.PermissionError):
			update_batch_lab_config(batch=self.batch_inherit.name, lab_config_mode="Disable for This Batch")
		res = get_course_lab_access(self.math_course.name)
		self.assertFalse(res["enable_elab"])
