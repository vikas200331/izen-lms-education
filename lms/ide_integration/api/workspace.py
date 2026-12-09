import frappe
from frappe import _


@frappe.whitelist()
def get_workspace(workspace_name: str) -> dict:
	"""Return workspace details only to the owner or authorized staff."""
	user = frappe.session.user
	if user == "Guest":
		frappe.throw(_("Authentication required."), frappe.PermissionError)

	doc = frappe.get_doc("IDE Workspace", workspace_name)
	roles = set(frappe.get_roles(user))
	is_staff = bool(roles & {"System Manager", "Administrator"})

	if doc.user != user and not is_staff:
		frappe.throw(
			_("You are not authorized to access another user's workspace."),
			frappe.PermissionError,
		)
	return doc.as_dict()
