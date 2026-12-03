# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

from __future__ import annotations

from typing import Any

import frappe
from frappe import _

from lms.elab.execution import judge0_adapter, piston_adapter, sql_execution_adapter
from lms.elab.execution.language_registry import SUPPORTED_LANGUAGES, is_supported_language

PROVIDERS = {
	"Judge0": judge0_adapter,
	"Piston": piston_adapter,
}


def get_elab_settings():
	return frappe.get_cached_doc("e-Lab Settings")


def check_rate_limit(user: str) -> None:
	settings = get_elab_settings()
	limit = int(settings.rate_limit_per_minute or 30)
	if limit <= 0:
		return
	key = f"elab_rate_limit:{user}"
	cache = frappe.cache()
	count = cache.get_value(key) or 0
	if int(count) >= limit:
		frappe.throw(
			_("Execution rate limit exceeded ({0} requests/minute). Please wait a moment.").format(limit),
			frappe.RateLimitExceededError,
		)
	cache.set_value(key, int(count) + 1, expires_in_sec=60)


def validate_code_payload(language: str, source_code: str) -> None:
	if not is_supported_language(language):
		frappe.throw(_("Unsupported programming language: {0}").format(language))
	if not source_code or not source_code.strip():
		frappe.throw(_("Source code cannot be empty."))
	settings = get_elab_settings()
	max_kb = int(settings.max_source_size_kb or 64)
	if len(source_code.encode("utf-8")) > max_kb * 1024:
		frappe.throw(_("Source code exceeds maximum allowed size of {0} KB.").format(max_kb))


def _truncate_output(text: str | None, max_kb: int) -> str:
	if not text:
		return ""
	encoded = text.encode("utf-8")
	limit = max_kb * 1024
	if len(encoded) <= limit:
		return text
	return encoded[:limit].decode("utf-8", errors="ignore") + "\n... [output truncated]"


def _record_execution(
	experiment: str,
	student: str,
	language: str,
	source_code: str,
	stdin: str,
	result: dict[str, Any],
	is_test_run: bool = True,
	submission: str | None = None,
) -> str:
	settings = get_elab_settings()
	max_out_kb = int(settings.max_output_size_kb or 128)
	doc = frappe.get_doc(
		{
			"doctype": "Lab Execution",
			"experiment": experiment,
			"student": student,
			"submission": submission,
			"language": language,
			"provider": result.get("provider") or "Judge0",
			"runtime_version": result.get("runtime_version") or "",
			"provider_token": result.get("provider_token") or "",
			"source_code": source_code,
			"stdin": stdin or "",
			"stdout": _truncate_output(result.get("stdout"), max_out_kb),
			"stderr": _truncate_output(result.get("stderr"), max_out_kb),
			"compile_output": _truncate_output(result.get("compile_output"), max_out_kb),
			"status": result.get("status") or "Internal Error",
			"execution_time_ms": float(result.get("execution_time_ms") or 0),
			"memory_kb": float(result.get("memory_kb") or 0),
			"api_latency_ms": float(result.get("api_latency_ms") or 0),
			"is_test_run": 1 if is_test_run else 0,
		}
	)
	doc.insert(ignore_permissions=True, ignore_mandatory=True)
	return doc.name


def execute_program(
	experiment: str,
	student: str,
	language: str,
	source_code: str,
	stdin: str = "",
	time_limit: float = 5.0,
	memory_limit_mb: int = 256,
	additional_files: list[dict[str, str]] | None = None,
	provider_override: str | None = None,
	is_evaluation: bool = False,
	submission: str | None = None,
) -> dict[str, Any]:
	validate_code_payload(language, source_code)
	check_rate_limit(student)

	settings = get_elab_settings()

	# SQL has a dedicated isolated SQLite execution workflow
	if language == "SQL":
		setup_script = frappe.db.get_value("Lab Experiment", experiment, "sql_setup_script") or ""
		result = sql_execution_adapter.execute_sql(
			student_sql=source_code,
			setup_script=setup_script,
			time_limit=time_limit or float(settings.default_timeout_seconds or 5.0),
			max_rows=int(settings.sql_max_rows or 500),
		)
		exec_name = _record_execution(
			experiment=experiment,
			student=student,
			language=language,
			source_code=source_code,
			stdin=stdin,
			result=result,
			is_test_run=not is_evaluation,
			submission=submission,
		)
		result["execution_id"] = exec_name
		return result

	primary_name = provider_override or settings.default_provider or "Judge0"
	if primary_name not in PROVIDERS:
		primary_name = "Judge0"

	fallback_name = settings.fallback_provider or ""
	fallback_allowed = bool(
		fallback_name
		and fallback_name != primary_name
		and fallback_name in PROVIDERS
		and (
			(is_evaluation and settings.allow_fallback_on_evaluation)
			or (not is_evaluation and settings.enable_fallback)
		)
	)

	primary_adapter = PROVIDERS[primary_name]
	result: dict[str, Any] | None = None
	primary_error: str | None = None

	try:
		result = primary_adapter.execute_code(
			language=language,
			source_code=source_code,
			stdin=stdin,
			time_limit=time_limit or float(settings.default_timeout_seconds or 5.0),
			memory_limit_mb=memory_limit_mb or int(settings.default_memory_limit_mb or 256),
			additional_files=additional_files,
		)
	except Exception as exc:
		primary_error = str(exc)

	# Only trigger fallback on infrastructure/transport failure when explicitly permitted
	if result is None and fallback_allowed:
		try:
			fallback_adapter = PROVIDERS[fallback_name]
			result = fallback_adapter.execute_code(
				language=language,
				source_code=source_code,
				stdin=stdin,
				time_limit=time_limit or float(settings.default_timeout_seconds or 5.0),
				memory_limit_mb=memory_limit_mb or int(settings.default_memory_limit_mb or 256),
				additional_files=additional_files,
			)
			result["fallback_used"] = True
			result["primary_error"] = primary_error
		except Exception as fb_exc:
			result = {
				"provider": primary_name,
				"language": language,
				"runtime_version": "",
				"status": "Internal Error",
				"stdout": "",
				"stderr": f"Primary ({primary_name}) error: {primary_error}; Fallback ({fallback_name}) error: {fb_exc}",
				"compile_output": "",
				"execution_time_ms": 0.0,
				"memory_kb": 0.0,
				"api_latency_ms": 0.0,
			}
	elif result is None:
		result = {
			"provider": primary_name,
			"language": language,
			"runtime_version": "",
			"status": "Internal Error",
			"stdout": "",
			"stderr": f"Execution provider {primary_name} unavailable: {primary_error}",
			"compile_output": "",
			"execution_time_ms": 0.0,
			"memory_kb": 0.0,
			"api_latency_ms": 0.0,
		}

	exec_name = _record_execution(
		experiment=experiment,
		student=student,
		language=language,
		source_code=source_code,
		stdin=stdin,
		result=result,
		is_test_run=not is_evaluation,
		submission=submission,
	)
	result["execution_id"] = exec_name
	return result


def get_all_engine_health() -> dict[str, Any]:
	return {
		"Judge0": judge0_adapter.check_engine_health(),
		"Piston": piston_adapter.check_engine_health(),
		"SQLite": sql_execution_adapter.check_engine_health(),
	}


def compare_execution_engines() -> dict[str, Any]:
	health = get_all_engine_health()

	# Aggregate historical execution stats from Lab Execution
	stats_rows = frappe.db.sql(
		"""
		SELECT
			provider,
			COUNT(*) AS total_runs,
			SUM(CASE WHEN status = 'Accepted' THEN 1 ELSE 0 END) AS accepted_runs,
			SUM(CASE WHEN status IN ('Internal Error') THEN 1 ELSE 0 END) AS infra_errors,
			AVG(execution_time_ms) AS avg_exec_ms,
			AVG(api_latency_ms) AS avg_latency_ms
		FROM `tabLab Execution`
		GROUP BY provider
		""",
		as_dict=True,
	)
	stats_by_provider = {r["provider"]: r for r in stats_rows}

	def _build_provider_summary(name: str, capabilities: dict[str, Any]) -> dict[str, Any]:
		h = health.get(name, {})
		s = stats_by_provider.get(name, {})
		total = int(s.get("total_runs") or 0)
		accepted = int(s.get("accepted_runs") or 0)
		return {
			"provider": name,
			"healthy": bool(h.get("healthy")),
			"api_latency_ms": h.get("latency_ms"),
			"error": h.get("error"),
			"total_executions": total,
			"success_rate_pct": round((accepted / total) * 100, 1) if total else None,
			"avg_execution_ms": round(float(s.get("avg_exec_ms") or 0), 2) if total else None,
			"avg_api_latency_ms": round(float(s.get("avg_latency_ms") or 0), 2) if total else None,
			**capabilities,
		}

	settings = get_elab_settings()
	return {
		"default_provider": settings.default_provider or "Judge0",
		"fallback_provider": settings.fallback_provider or "",
		"enable_fallback": bool(settings.enable_fallback),
		"allow_fallback_on_evaluation": bool(settings.allow_fallback_on_evaluation),
		"supported_languages": SUPPORTED_LANGUAGES,
		"providers": [
			_build_provider_summary(
				"Judge0",
				{
					"language_availability": "60+ languages (all 7 e-Lab languages supported)",
					"error_handling": "Structured status IDs (CE, RE, TLE, MLE, Accepted)",
					"concurrent_execution": "Queue-based worker pool with Redis/PostgreSQL",
					"timeout_enforcement": "Strict CPU & wall-time limits (isolate sandbox)",
					"memory_restrictions": "Per-submission cgroup memory limit (KB)",
					"operational_cost": "Free self-hosted CE / RapidAPI metered cloud",
					"hosting_requirements": "Docker + isolate (Linux cgroups v1/v2)",
				},
			),
			_build_provider_summary(
				"Piston",
				{
					"language_availability": "Dynamic runtime packages (Python, Java, C, C++, JS, PHP, SQLite)",
					"error_handling": "Separate compile and run stage exit codes & signals",
					"concurrent_execution": "Stateless HTTP /execute with configurable job concurrency",
					"timeout_enforcement": "Compile timeout & run timeout (ms) with SIGKILL",
					"memory_restrictions": "run_memory_limit (bytes) per execution",
					"operational_cost": "Free self-hosted / public emkc.org rate-limited API",
					"hosting_requirements": "Docker container + Piston package manager",
				},
			),
			_build_provider_summary(
				"SQLite",
				{
					"language_availability": "SQL (in-memory isolated SQLite per exercise)",
					"error_handling": "SQLite OperationalError / syntax & timeout detection",
					"concurrent_execution": "Per-request isolated :memory: DB, zero shared state",
					"timeout_enforcement": "SQLite progress handler interrupt",
					"memory_restrictions": "Row limit (sql_max_rows) & in-memory isolation",
					"operational_cost": "Zero external cost (built into Python stdlib)",
					"hosting_requirements": "None (runs in isolated in-memory SQLite)",
				},
			),
		],
	}
