# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import frappe


def get_context(context):
	# Smoothly redirect visitors to the multi-role login portal
	role = frappe.form_dict.get("role")
	target = f"/portal?role={role}" if role else "/portal"
	frappe.local.flags.redirect_location = target
	raise frappe.Redirect
