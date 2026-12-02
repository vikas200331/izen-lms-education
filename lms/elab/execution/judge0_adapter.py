# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

from __future__ import annotations

import base64
import time
from typing import Any

import frappe
import requests

from lms.elab.execution.language_registry import get_language_spec, resolve_judge0_language_id

JUDGE0_STATUS_MAP = {
	1: "Queued",
	2: "Running",
	3: "Accepted",
	4: "Wrong Answer",
	5: "Time Limit Exceeded",
	6: "Compilation Error",
	7: "Runtime Error",
	8: "Runtime Error",
	9: "Runtime Error",
	10: "Runtime Error",
	11: "Runtime Error",
	12: "Runtime Error",
	13: "Internal Error",
	14: "Internal Error",
}


def _b64_encode(text: str | None) -> str:
	if not text:
		return ""
	return base64.b64encode(text.encode("utf-8")).decode("ascii")


def _b64_decode(text: str | None) -> str:
	if not text:
		return ""
	try:
		return base64.b64decode(text).decode("utf-8", errors="replace")
	except Exception:
		return text


def _get_judge0_config() -> tuple[str, dict[str, str]]:
	settings = frappe.get_cached_doc("e-Lab Settings")
	base_url = (
		frappe.conf.get("elab_judge0_base_url")
		or settings.judge0_base_url
		or "https://ce.judge0.com"
	).rstrip("/")
	api_key = frappe.conf.get("elab_judge0_api_key")
	if not api_key:
		try:
			api_key = settings.get_password("judge0_api_key", raise_exception=False)
		except Exception:
			api_key = None

	headers = {"Content-Type": "application/json"}
	if api_key:
		auth_header = settings.judge0_auth_header or "X-Auth-Token"
		headers[auth_header] = api_key
		if "rapidapi.com" in base_url:
			from urllib.parse import urlparse
			headers["X-RapidAPI-Host"] = urlparse(base_url).netloc
	return base_url, headers


def get_supported_languages() -> list[dict[str, Any]]:
	base_url, headers = _get_judge0_config()
	resp = requests.get(f"{base_url}/languages", headers=headers, timeout=10)
	resp.raise_for_status()
	return resp.json()


def check_engine_health() -> dict[str, Any]:
	base_url, headers = _get_judge0_config()
	started = time.perf_counter()
	try:
		resp = requests.get(f"{base_url}/about", headers=headers, timeout=8)
		latency_ms = round((time.perf_counter() - started) * 1000, 2)
		if resp.status_code == 200:
			info = resp.json() if resp.content else {}
			return {
				"provider": "Judge0",
				"healthy": True,
				"latency_ms": latency_ms,
				"version": info.get("version") or info.get("homepage") or "Judge0 CE",
				"base_url": base_url,
			}
		return {
			"provider": "Judge0",
			"healthy": False,
			"latency_ms": latency_ms,
			"error": f"HTTP {resp.status_code}",
			"base_url": base_url,
		}
	except Exception as exc:
		latency_ms = round((time.perf_counter() - started) * 1000, 2)
		return {
			"provider": "Judge0",
			"healthy": False,
			"latency_ms": latency_ms,
			"error": str(exc),
			"base_url": base_url,
		}


def _normalize_result(raw: dict[str, Any], language: str, latency_ms: float) -> dict[str, Any]:
	status_obj = raw.get("status") or {}
	status_id = int(status_obj.get("id") or 13)
	mapped_status = JUDGE0_STATUS_MAP.get(status_id, "Internal Error")
	stderr = _b64_decode(raw.get("stderr"))
	compile_output = _b64_decode(raw.get("compile_output"))
	stdout = _b64_decode(raw.get("stdout"))
	message = _b64_decode(raw.get("message"))
	if mapped_status == "Runtime Error" and message and not stderr:
		stderr = message

	exec_time_s = raw.get("time")
	exec_time_ms = round(float(exec_time_s) * 1000, 2) if exec_time_s is not None else 0.0
	memory_kb = float(raw.get("memory") or 0.0)
	lang_info = raw.get("language") or {}

	return {
		"provider": "Judge0",
		"provider_token": raw.get("token"),
		"language": language,
		"runtime_version": lang_info.get("name") or f"Judge0-{resolve_judge0_language_id(language)}",
		"status": mapped_status,
		"stdout": stdout,
		"stderr": stderr,
		"compile_output": compile_output,
		"execution_time_ms": exec_time_ms,
		"memory_kb": memory_kb,
		"api_latency_ms": latency_ms,
	}


def submit_execution(
	language: str,
	source_code: str,
	stdin: str = "",
	time_limit: float = 5.0,
	memory_limit_mb: int = 256,
	additional_files: list[dict[str, str]] | None = None,
	wait: bool = False,
) -> dict[str, Any]:
	base_url, headers = _get_judge0_config()
	try:
		available = get_supported_languages()
	except Exception:
		available = None

	language_id = resolve_judge0_language_id(language, available)
	if not language_id:
		raise ValueError(f"Language {language} is not supported by Judge0")

	payload: dict[str, Any] = {
		"language_id": language_id,
		"source_code": _b64_encode(source_code),
		"stdin": _b64_encode(stdin),
		"cpu_time_limit": min(float(time_limit or 5.0), 15.0),
		"wall_time_limit": min(float(time_limit or 5.0) * 2.0, 20.0),
		"memory_limit": min(int(memory_limit_mb or 256) * 1024, 512000),
	}

	started = time.perf_counter()
	resp = requests.post(
		f"{base_url}/submissions",
		params={"base64_encoded": "true", "wait": "true" if wait else "false"},
		json=payload,
		headers=headers,
		timeout=30,
	)
	latency_ms = round((time.perf_counter() - started) * 1000, 2)
	resp.raise_for_status()
	data = resp.json()
	if wait:
		return _normalize_result(data, language, latency_ms)
	return {"provider": "Judge0", "token": data.get("token"), "api_latency_ms": latency_ms}


def get_execution_result(token: str, language: str = "Python") -> dict[str, Any]:
	base_url, headers = _get_judge0_config()
	started = time.perf_counter()
	resp = requests.get(
		f"{base_url}/submissions/{token}",
		params={"base64_encoded": "true"},
		headers=headers,
		timeout=15,
	)
	latency_ms = round((time.perf_counter() - started) * 1000, 2)
	resp.raise_for_status()
	return _normalize_result(resp.json(), language, latency_ms)


def execute_code(
	language: str,
	source_code: str,
	stdin: str = "",
	time_limit: float = 5.0,
	memory_limit_mb: int = 256,
	additional_files: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
	result = submit_execution(
		language=language,
		source_code=source_code,
		stdin=stdin,
		time_limit=time_limit,
		memory_limit_mb=memory_limit_mb,
		additional_files=additional_files,
		wait=True,
	)
	if result.get("status") in ("Queued", "Running") and result.get("provider_token"):
		token = result["provider_token"]
		for _ in range(15):
			time.sleep(0.5)
			result = get_execution_result(token, language=language)
			if result.get("status") not in ("Queued", "Running"):
				break
	return result


def submit_batch(submissions: list[dict[str, Any]]) -> list[str]:
	base_url, headers = _get_judge0_config()
	resp = requests.post(
		f"{base_url}/submissions/batch",
		params={"base64_encoded": "true"},
		json={"submissions": submissions},
		headers=headers,
		timeout=30,
	)
	resp.raise_for_status()
	return [item.get("token") for item in resp.json() if item.get("token")]
