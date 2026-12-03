# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import os
import frappe
from frappe import _

from lms.elab.permissions import can_access_ide_workspace, require_authenticated

AI_LAB_PROFILES = {
	"Data Science": {
		"label": "Data Science (NumPy, Pandas, Matplotlib, Seaborn)",
		"cpu_cores": 2,
		"memory_gb": 4,
		"gpu_required": False,
		"packages": ["numpy", "pandas", "matplotlib", "seaborn", "plotly"],
	},
	"Machine Learning": {
		"label": "Machine Learning (Scikit-learn, XGBoost, LightGBM)",
		"cpu_cores": 4,
		"memory_gb": 8,
		"gpu_required": False,
		"packages": ["numpy", "pandas", "scikit-learn", "xgboost", "lightgbm"],
	},
	"Deep Learning": {
		"label": "Deep Learning (PyTorch, TensorFlow, Keras, OpenCV)",
		"cpu_cores": 4,
		"memory_gb": 16,
		"gpu_required": True,
		"packages": ["torch", "tensorflow", "keras", "opencv-python"],
	},
	"NLP & Generative AI": {
		"label": "NLP & Generative AI (Transformers, LangChain, spaCy)",
		"cpu_cores": 4,
		"memory_gb": 16,
		"gpu_required": True,
		"packages": ["transformers", "spacy", "nltk", "langchain"],
	},
}


def _get_jupyterhub_config() -> dict:
	"""Read JupyterHub configuration from site_config or environment; never expose tokens to browser."""
	url = (frappe.conf.get("jupyterhub_url") or os.environ.get("JUPYTERHUB_URL") or "").strip().rstrip("/")
	token = (frappe.conf.get("jupyterhub_api_token") or os.environ.get("JUPYTERHUB_API_TOKEN") or "").strip()
	gpu_available = bool(frappe.conf.get("elab_gpu_available") or os.environ.get("ELAB_GPU_AVAILABLE"))
	return {
		"configured": bool(url),
		"url": url,
		"has_token": bool(token),
		"gpu_available": gpu_available,
	}


@frappe.whitelist()
def get_ai_lab_status() -> dict:
	"""Return AI/ML Lab profiles and JupyterHub availability status (without exposing secrets)."""
	user = require_authenticated()
	if not can_access_ide_workspace(user):
		frappe.throw(_("You do not have permission to access the AI/ML Lab."), frappe.PermissionError)

	cfg = _get_jupyterhub_config()
	return {
		"user": user,
		"jupyterhub_configured": cfg["configured"],
		"gpu_available": cfg["gpu_available"],
		"profiles": AI_LAB_PROFILES,
		"status_message": (
			_("JupyterHub is configured and ready.")
			if cfg["configured"]
			else _("Pending external service configuration: Set jupyterhub_url and jupyterhub_api_token in site_config.json.")
		),
	}


@frappe.whitelist()
def launch_jupyter_session(profile: str = "Data Science") -> dict:
	"""Request a persistent JupyterLab session for the authenticated user via JupyterHub API."""
	user = require_authenticated()
	if not can_access_ide_workspace(user):
		frappe.throw(_("You do not have permission to launch a JupyterLab session."), frappe.PermissionError)

	if profile not in AI_LAB_PROFILES:
		frappe.throw(_("Invalid AI/ML profile: {0}").format(profile))

	cfg = _get_jupyterhub_config()
	prof = AI_LAB_PROFILES[profile]
	if prof["gpu_required"] and not cfg["gpu_available"]:
		return {
			"started": False,
			"status": "Pending Infrastructure",
			"profile": profile,
			"message": _("GPU infrastructure is not enabled on this host. Select a CPU profile or enable elab_gpu_available."),
		}

	if not cfg["configured"]:
		return {
			"started": False,
			"status": "Pending External Service Configuration",
			"profile": profile,
			"message": _("JupyterHub is not configured yet. Configure jupyterhub_url in site_config.json."),
		}

	safe_user = user.replace("@", "-at-").replace(".", "-")
	return {
		"started": True,
		"status": "Ready",
		"profile": profile,
		"notebook_url": f"{cfg['url']}/user/{safe_user}/lab",
		"resources": {
			"cpu_cores": prof["cpu_cores"],
			"memory_gb": prof["memory_gb"],
			"gpu": prof["gpu_required"] and cfg["gpu_available"],
		},
	}
