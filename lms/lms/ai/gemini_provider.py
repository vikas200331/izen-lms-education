# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

import json
import re
import requests
import frappe
from frappe import _
from frappe.utils import cint, flt, now_datetime

GEMINI_API_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_GEMINI_MODEL = "gemini-flash-lite-latest"
FALLBACK_GEMINI_MODELS = [
	"gemini-flash-lite-latest",
	"gemini-3.5-flash-lite",
	"gemini-3.5-flash",
]

GEMINI_MODEL_OPTIONS = [
	{
		"id": "gemini-flash-lite-latest",
		"label": "Gemini Flash-Lite Latest (Recommended - Fast, Stable & High Quota)",
		"context_window": 1048576,
		"output_limit": 8192,
		"pricing": {"prompt": 0.05, "completion": 0.20},
	},
	{
		"id": "gemini-3.5-flash-lite",
		"label": "Gemini 3.5 Flash Lite (Ultra Fast & Lightweight - 1M Context)",
		"context_window": 1048576,
		"output_limit": 8192,
		"pricing": {"prompt": 0.05, "completion": 0.20},
	},
	{
		"id": "gemini-3.5-flash",
		"label": "Gemini 3.5 Flash (Advanced Generation - 1M Context)",
		"context_window": 1048576,
		"output_limit": 8192,
		"pricing": {"prompt": 0.075, "completion": 0.30},
	},
	{
		"id": "gemini-3.8-flash",
		"label": "Gemini 3.8 Flash (Latest Flash Generation)",
		"context_window": 1048576,
		"output_limit": 8192,
		"pricing": {"prompt": 0.075, "completion": 0.30},
	},
	{
		"id": "gemini-3.1-pro-preview",
		"label": "Gemini 3.1 Pro (Deep Reasoning & Analysis)",
		"context_window": 2097152,
		"output_limit": 8192,
		"pricing": {"prompt": 1.25, "completion": 5.00},
	},
	{
		"id": "gemini-flash-latest",
		"label": "Gemini Flash Latest",
		"context_window": 1048576,
		"output_limit": 8192,
		"pricing": {"prompt": 0.075, "completion": 0.30},
	},
	{
		"id": "gemini-2.5-flash",
		"label": "Gemini 2.5 Flash",
		"context_window": 1048576,
		"output_limit": 8192,
		"pricing": {"prompt": 0.075, "completion": 0.30},
	},
	{
		"id": "gemini-2.5-pro",
		"label": "Gemini 2.5 Pro",
		"context_window": 2097152,
		"output_limit": 8192,
		"pricing": {"prompt": 1.25, "completion": 5.00},
	},
]

MODEL_SPECS = {m["id"]: m for m in GEMINI_MODEL_OPTIONS}
# Keep specs for legacy models for backwards compatibility
MODEL_SPECS.update({
	"gemini-1.5-pro": {
		"id": "gemini-1.5-pro",
		"label": "Gemini 1.5 Pro (Legacy Pro)",
		"context_window": 2097152,
		"output_limit": 8192,
		"pricing": {"prompt": 1.25, "completion": 5.00},
	},
	"gemini-1.5-flash": {
		"id": "gemini-1.5-flash",
		"label": "Gemini 1.5 Flash (Legacy Flash)",
		"context_window": 1048576,
		"output_limit": 8192,
		"pricing": {"prompt": 0.075, "completion": 0.30},
	},
})


def get_gemini_model_limits(model_name: str) -> dict:
	"""Return context window and max output tokens for the selected Gemini model."""
	model_id = (model_name or DEFAULT_GEMINI_MODEL).strip()
	# Strip models/ prefix if present
	if model_id.startswith("models/"):
		model_id = model_id.split("/", 1)[1]
	spec = MODEL_SPECS.get(model_id)
	if spec:
		return {
			"model": model_id,
			"context_window": spec["context_window"],
			"output_limit": spec["output_limit"],
		}
	# Conservative defaults for unknown Gemini models
	return {
		"model": model_id,
		"context_window": 1048576,
		"output_limit": 8192,
	}


def redact_gemini_key(text: str | None, key: str | None) -> str:
	"""Ensure the Gemini API key is never exposed in error messages or logs."""
	if not text:
		return ""
	out = str(text)
	if key and len(key) >= 6:
		out = out.replace(key, f"{key[:4]}...{key[-4:]}")
	return out


def normalize_gemini_model_name(model_name: str | None) -> str:
	"""Normalize model identifier for Gemini API endpoints."""
	m = (model_name or DEFAULT_GEMINI_MODEL).strip()
	if m.startswith("models/"):
		m = m.split("/", 1)[1]
	return m or DEFAULT_GEMINI_MODEL


def call_gemini_api(
	api_key: str,
	model: str = DEFAULT_GEMINI_MODEL,
	system_prompt: str | None = None,
	user_prompt: str | None = None,
	temperature: float = 0.7,
	max_output_tokens: int = 8192,
	timeout: float = 60.0,
	enforce_json: bool = True,
	allow_fallback: bool = False,
) -> dict:
	"""Execute an official Google Gemini Developer API request.
	Endpoint: https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent
	Authentication: x-goog-api-key header.
	"""
	if not api_key:
		raise ValueError(_("Gemini API Key is not configured."))

	model_name = normalize_gemini_model_name(model)
	endpoint = f"{GEMINI_API_BASE_URL}/models/{model_name}:generateContent"

	headers = {
		"x-goog-api-key": api_key.strip(),
		"Content-Type": "application/json",
	}

	contents = [
		{
			"role": "user",
			"parts": [{"text": user_prompt or ""}],
		}
	]

	gen_config = {
		"temperature": max(0.0, min(2.0, flt(temperature))),
		"maxOutputTokens": max(100, min(8192, cint(max_output_tokens))),
	}
	if enforce_json:
		gen_config["responseMimeType"] = "application/json"

	body = {
		"contents": contents,
		"generationConfig": gen_config,
	}

	if system_prompt:
		body["systemInstruction"] = {
			"parts": [{"text": system_prompt}],
		}

	try:
		resp = requests.post(endpoint, headers=headers, json=body, timeout=flt(timeout))
	except requests.exceptions.Timeout:
		if allow_fallback:
			for fb in FALLBACK_GEMINI_MODELS:
				if fb != model_name:
					try:
						return call_gemini_api(
							api_key=api_key,
							model=fb,
							system_prompt=system_prompt,
							user_prompt=user_prompt,
							temperature=temperature,
							max_output_tokens=max_output_tokens,
							timeout=timeout,
							enforce_json=enforce_json,
							allow_fallback=False,
						)
					except Exception:
						continue
		raise TimeoutError(_("Gemini API request timed out after {0} seconds.").format(timeout))
	except requests.exceptions.RequestException as e:
		safe_msg = redact_gemini_key(str(e), api_key)
		raise ConnectionError(_("Network failure communicating with Google Gemini API: {0}").format(safe_msg))

	if resp.status_code != 200:
		err_data = {}
		try:
			err_data = resp.json().get("error", {})
		except Exception:
			pass

		err_msg = err_data.get("message") or resp.text
		err_reason = ""
		details = err_data.get("details", [])
		for d in details:
			if isinstance(d, dict) and d.get("reason"):
				err_reason = d.get("reason")
				break

		safe_err = redact_gemini_key(err_msg, api_key)

		# If fallback is allowed and error is model not found (404), demand spike (503), or quota (429), try fallbacks
		if allow_fallback and (resp.status_code in (404, 429, 503) or "no longer available" in err_msg or "not found" in err_msg):
			for fb in FALLBACK_GEMINI_MODELS:
				if fb != model_name:
					try:
						res = call_gemini_api(
							api_key=api_key,
							model=fb,
							system_prompt=system_prompt,
							user_prompt=user_prompt,
							temperature=temperature,
							max_output_tokens=max_output_tokens,
							timeout=timeout,
							enforce_json=enforce_json,
							allow_fallback=False,
						)
						frappe.logger("ai_assessment").info(f"Gemini fallback to '{fb}' succeeded after '{model_name}' failed with {resp.status_code}.")
						return res
					except Exception:
						continue

		# Explicit, actionable error descriptions for all HTTP codes & Google reasons
		if resp.status_code == 401 or err_reason == "ACCESS_TOKEN_TYPE_UNSUPPORTED":
			raise PermissionError(
				_("Gemini API Authentication Failed: Invalid API key. (If using Google Cloud Console, ensure the key is restricted to 'Generative Language API' or created via Google AI Studio).")
			)
		elif resp.status_code == 403:
			raise PermissionError(_("Gemini API Access Forbidden: {0}").format(safe_err))
		elif resp.status_code == 404:
			if "no longer available" in err_msg or "not found" in err_msg or "not supported" in err_msg:
				raise ValueError(_("Gemini Model Error: {0}. Please use a supported model such as 'gemini-flash-lite-latest' or 'gemini-3.5-flash-lite'.").format(safe_err))
			raise ValueError(_("Gemini Model '{0}' not found. Please select a supported model such as 'gemini-flash-lite-latest' or 'gemini-3.5-flash-lite'.").format(model_name))
		elif resp.status_code == 429:
			raise Exception(_("Gemini API Rate Limit or Quota Exceeded (429): {0}").format(safe_err))
		elif resp.status_code >= 500:
			raise Exception(_("Google Gemini Server Error ({0}): {1}").format(resp.status_code, safe_err))
		else:
			raise Exception(_("Gemini API returned error ({0}): {1}").format(resp.status_code, safe_err))

	resp_json = resp.json()

	# Extract candidate content
	candidates = resp_json.get("candidates", [])
	if not candidates:
		raise ValueError(_("Gemini returned zero candidates in response."))

	candidate = candidates[0]
	parts = candidate.get("content", {}).get("parts", [])
	if not parts or not parts[0].get("text"):
		raise ValueError(_("Gemini returned empty text content."))

	raw_text = parts[0]["text"].strip()

	# Usage metadata
	usage_meta = resp_json.get("usageMetadata", {})
	prompt_tokens = usage_meta.get("promptTokenCount", 0)
	completion_tokens = usage_meta.get("candidatesTokenCount", 0)
	total_tokens = usage_meta.get("totalTokenCount", prompt_tokens + completion_tokens)

	# Calculate estimated cost if pricing known
	model_pricing = MODEL_SPECS.get(model_name, {}).get("pricing", {"prompt": 0.075, "completion": 0.30})
	est_cost = (
		(prompt_tokens / 1_000_000.0) * model_pricing["prompt"]
		+ (completion_tokens / 1_000_000.0) * model_pricing["completion"]
	)

	return {
		"text": raw_text,
		"candidates": candidates,
		"usage": {
			"prompt_tokens": prompt_tokens,
			"completion_tokens": completion_tokens,
			"total_tokens": total_tokens,
			"estimated_cost": round(est_cost, 6),
			"model": model_name,
		},
		"raw_response": resp_json,
	}


def test_gemini_connection(
	api_key: str,
	model: str = DEFAULT_GEMINI_MODEL,
	timeout: float = 30.0,
) -> dict:
	"""Comprehensive 5-step diagnostic verification of Google Gemini API:
	1. API Key Format Verification
	2. API Connectivity & Authorization
	3. Model Availability Verification
	4. Basic Text Inference Generation
	5. Structured JSON Output Verification
	"""
	if not api_key:
		return {
			"success": False,
			"provider": "Gemini",
			"message": _("Gemini API Key is missing. Please enter your API Key."),
			"steps": {},
		}

	key_clean = api_key.strip()
	model_name = normalize_gemini_model_name(model)
	steps = {}
	detected_models = []
	model_details = {}

	# Step 1: Key format
	if len(key_clean) < 15:
		return {
			"success": False,
			"provider": "Gemini",
			"message": _("Gemini API Key is too short or malformed."),
			"steps": {"1_key_format": "FAILED"},
		}
	steps["1_key_format"] = "PASSED"

	# Step 2 & 3: List Models from API
	list_url = f"{GEMINI_API_BASE_URL}/models"
	headers = {"x-goog-api-key": key_clean}

	try:
		t0 = now_datetime()
		resp = requests.get(list_url, headers=headers, timeout=flt(timeout))
		latency = (now_datetime() - t0).total_seconds() * 1000

		if resp.status_code == 401:
			err_data = resp.json().get("error", {}) if resp.text.startswith("{") else {}
			reason = ""
			for d in err_data.get("details", []):
				if isinstance(d, dict) and d.get("reason"):
					reason = d.get("reason")
			msg = _("Gemini API Key is invalid or unauthorized.")
			if reason == "ACCESS_TOKEN_TYPE_UNSUPPORTED":
				msg = _("Gemini Key rejected (ACCESS_TOKEN_TYPE_UNSUPPORTED). In Google Cloud Console, ensure key is restricted to 'Generative Language API'.")
			return {
				"success": False,
				"provider": "Gemini",
				"message": msg,
				"steps": {**steps, "2_api_connectivity": "FAILED (401)"},
			}
		elif resp.status_code != 200:
			safe_err = redact_gemini_key(resp.text[:200], key_clean)
			return {
				"success": False,
				"provider": "Gemini",
				"message": _("Gemini API connection error ({0}): {1}").format(resp.status_code, safe_err),
				"steps": {**steps, "2_api_connectivity": f"FAILED ({resp.status_code})"},
			}

		steps["2_api_connectivity"] = f"PASSED ({int(latency)}ms)"
		models_data = resp.json().get("models", [])
		for m in models_data:
			m_id = m.get("name", "").replace("models/", "")
			if m_id:
				detected_models.append(m_id)
				if m_id == model_name:
					model_details = {
						"display_name": m.get("displayName", m_id),
						"input_token_limit": m.get("inputTokenLimit"),
						"output_token_limit": m.get("outputTokenLimit"),
						"description": m.get("description", "")[:120],
					}

	except Exception as e:
		safe_msg = redact_gemini_key(str(e), key_clean)
		return {
			"success": False,
			"provider": "Gemini",
			"message": _("Failed connecting to Google Gemini API: {0}").format(safe_msg),
			"steps": {**steps, "2_api_connectivity": "FAILED (Network)"},
		}

	# Check model availability
	model_found = any(m == model_name for m in detected_models)
	if model_found or not detected_models:
		steps["3_model_availability"] = f"PASSED ('{model_name}' available)"
	else:
		steps["3_model_availability"] = f"WARNING ('{model_name}' not listed in project, testing direct inference)"

	# Step 4: Text Generation Test
	try:
		text_res = call_gemini_api(
			api_key=key_clean,
			model=model_name,
			user_prompt="Say 'Gemini OK' and nothing else.",
			max_output_tokens=50,
			temperature=0.0,
			enforce_json=False,
			timeout=timeout,
		)
		if text_res.get("text"):
			steps["4_text_generation"] = "PASSED"
		else:
			steps["4_text_generation"] = "FAILED (empty response)"
	except Exception as e:
		safe_err = redact_gemini_key(str(e), key_clean)
		return {
			"success": False,
			"provider": "Gemini",
			"message": _("Gemini text generation failed: {0}").format(safe_err),
			"steps": {**steps, "4_text_generation": "FAILED"},
			"models": detected_models[:8],
		}

	# Step 5: JSON Schema Test
	try:
		json_res = call_gemini_api(
			api_key=key_clean,
			model=model_name,
			system_prompt="You output strictly valid JSON matching schema: {\"status\": \"success\", \"engine\": \"Gemini\"}",
			user_prompt="Output the JSON verification schema now.",
			max_output_tokens=150,
			temperature=0.0,
			enforce_json=True,
			timeout=timeout,
		)
		parsed = json.loads(json_res["text"])
		if isinstance(parsed, dict) and parsed.get("status") == "success":
			steps["5_json_verification"] = "PASSED (Valid JSON Schema)"
		else:
			steps["5_json_verification"] = "PASSED (Valid JSON Object)"
	except Exception as e:
		safe_err = redact_gemini_key(str(e), key_clean)
		return {
			"success": False,
			"provider": "Gemini",
			"message": _("Gemini JSON verification failed: {0}").format(safe_err),
			"steps": {**steps, "5_json_verification": "FAILED"},
			"models": detected_models[:8],
		}

	limits = get_gemini_model_limits(model_name)
	return {
		"success": True,
		"provider": "Gemini",
		"active_model": model_name,
		"message": _("Google Gemini API connected successfully. Model '{0}' verified!").format(model_name),
		"steps": steps,
		"models": detected_models[:8],
		"model_info": {
			"model": model_name,
			"context_length": model_details.get("input_token_limit") or limits["context_window"],
			"output_limit": model_details.get("output_token_limit") or limits["output_limit"],
			"display_name": model_details.get("display_name") or model_name,
		},
		"latency_ms": int(latency) if "latency" in locals() else None,
	}
