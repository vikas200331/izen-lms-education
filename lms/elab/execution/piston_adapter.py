# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

from __future__ import annotations

import time
from typing import Any

import frappe
import requests

from lms.elab.execution.language_registry import get_language_spec, resolve_piston_runtime


def _get_piston_config() -> tuple[str, dict[str, str]]:
	settings = frappe.get_cached_doc("e-Lab Settings")
	base_url = (
		frappe.conf.get("elab_piston_base_url")
		or settings.piston_base_url
		or "https://emkc.org/api/v2/piston"
	).rstrip("/")
	api_key = frappe.conf.get("elab_piston_api_key")
	if not api_key:
		try:
			api_key = settings.get_password("piston_api_key", raise_exception=False)
		except Exception:
			api_key = None

	headers = {"Content-Type": "application/json"}
	if api_key:
		headers["Authorization"] = f"Bearer {api_key}"
	return base_url, headers


def get_supported_languages() -> list[dict[str, Any]]:
	base_url, headers = _get_piston_config()
	resp = requests.get(f"{base_url}/runtimes", headers=headers, timeout=10)
	resp.raise_for_status()
	return resp.json()


def check_engine_health() -> dict[str, Any]:
	base_url, headers = _get_piston_config()
	started = time.perf_counter()
	try:
		resp = requests.get(f"{base_url}/runtimes", headers=headers, timeout=8)
		latency_ms = round((time.perf_counter() - started) * 1000, 2)
		if resp.status_code == 200:
			runtimes = resp.json()
			return {
				"provider": "Piston",
				"healthy": True,
				"latency_ms": latency_ms,
				"runtime_count": len(runtimes) if isinstance(runtimes, list) else 0,
				"base_url": base_url,
			}
		return {
			"provider": "Piston",
			"healthy": False,
			"latency_ms": latency_ms,
			"error": f"HTTP {resp.status_code}",
			"base_url": base_url,
		}
	except Exception as exc:
		latency_ms = round((time.perf_counter() - started) * 1000, 2)
		return {
			"provider": "Piston",
			"healthy": False,
			"latency_ms": latency_ms,
			"error": str(exc),
			"base_url": base_url,
		}


def submit_execution(
	language: str,
	source_code: str,
	stdin: str = "",
	time_limit: float = 5.0,
	memory_limit_mb: int = 256,
	additional_files: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
	return execute_code(
		language=language,
		source_code=source_code,
		stdin=stdin,
		time_limit=time_limit,
		memory_limit_mb=memory_limit_mb,
		additional_files=additional_files,
	)


def get_execution_result(token: str, language: str = "Python") -> dict[str, Any]:
	# Piston v2 /execute is synchronous; token lookup is not used.
	return {"provider": "Piston", "provider_token": token, "language": language, "status": "Internal Error"}


def execute_code(
	language: str,
	source_code: str,
	stdin: str = "",
	time_limit: float = 5.0,
	memory_limit_mb: int = 256,
	additional_files: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
	base_url, headers = _get_piston_config()
	spec = get_language_spec(language)

	try:
		runtimes = get_supported_languages()
	except Exception:
		runtimes = None

	piston_lang, version = resolve_piston_runtime(language, runtimes)
	files = [{"name": spec["filename"], "content": source_code}]
	for extra in additional_files or []:
		if extra.get("filename") and extra.get("content") is not None:
			files.append({"name": extra["filename"], "content": extra["content"]})

	timeout_ms = int(min(float(time_limit or 5.0), 15.0) * 1000)
	memory_bytes = int(min(int(memory_limit_mb or 256), 512) * 1024 * 1024)

	payload: dict[str, Any] = {
		"language": piston_lang,
		"version": version or "*",
		"files": files,
		"stdin": stdin or "",
		"compile_timeout": 10000,
		"run_timeout": timeout_ms,
		"run_memory_limit": memory_bytes,
	}

	started = time.perf_counter()
	resp = requests.post(f"{base_url}/execute", json=payload, headers=headers, timeout=30)
	latency_ms = round((time.perf_counter() - started) * 1000, 2)
	resp.raise_for_status()
	data = resp.json()

	compile_stage = data.get("compile") or {}
	run_stage = data.get("run") or {}
	compile_out = (compile_stage.get("stderr") or compile_stage.get("output") or "").strip()
	compile_code = compile_stage.get("code")

	status = "Accepted"
	if compile_stage and compile_code not in (0, None):
		status = "Compilation Error"
	elif run_stage.get("signal") == "SIGKILL":
		status = "Time Limit Exceeded"
	elif run_stage.get("code") not in (0, None):
		status = "Runtime Error"

	return {
		"provider": "Piston",
		"provider_token": "",
		"language": language,
		"runtime_version": f"{data.get('language', piston_lang)} {data.get('version', version or '')}".strip(),
		"status": status,
		"stdout": run_stage.get("stdout") or "",
		"stderr": run_stage.get("stderr") or "",
		"compile_output": compile_out,
		"execution_time_ms": latency_ms,
		"memory_kb": 0.0,
		"api_latency_ms": latency_ms,
	}
