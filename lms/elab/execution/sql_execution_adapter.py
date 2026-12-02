# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

from __future__ import annotations

import json
import re
import sqlite3
import time
from typing import Any

import frappe

# Block dangerous SQLite directives that could access host files, attach DBs, or load extensions.
FORBIDDEN_SQL_PATTERNS = [
	re.compile(r"\bATTACH\b", re.IGNORECASE),
	re.compile(r"\bDETACH\b", re.IGNORECASE),
	re.compile(r"\bPRAGMA\b", re.IGNORECASE),
	re.compile(r"\bLOAD_EXTENSION\b", re.IGNORECASE),
	re.compile(r"\bVACUUM\b", re.IGNORECASE),
	re.compile(r"\bsqlite_master\b", re.IGNORECASE),
	re.compile(r"\bsqlite_schema\b", re.IGNORECASE),
]


def _validate_student_sql(sql: str) -> None:
	for pattern in FORBIDDEN_SQL_PATTERNS:
		if pattern.search(sql):
			raise ValueError(f"Disallowed SQL operation detected: {pattern.pattern}")


def _split_statements(sql: str) -> list[str]:
	# Simple statement splitter respecting single-quoted strings and -- comments
	statements: list[str] = []
	buf: list[str] = []
	in_single = False
	i = 0
	n = len(sql)
	while i < n:
		ch = sql[i]
		if ch == "-" and i + 1 < n and sql[i + 1] == "-" and not in_single:
			while i < n and sql[i] != "\n":
				i += 1
			continue
		if ch == "'":
			in_single = not in_single
			buf.append(ch)
		elif ch == ";" and not in_single:
			stmt = "".join(buf).strip()
			if stmt:
				statements.append(stmt)
			buf = []
		else:
			buf.append(ch)
		i += 1
	tail = "".join(buf).strip()
	if tail:
		statements.append(tail)
	return statements


def _run_in_isolated_sqlite(
	setup_script: str,
	student_sql: str,
	max_rows: int = 500,
	timeout_seconds: float = 3.0,
) -> tuple[list[str], list[list[Any]], str]:
	"""Execute SQL against a fresh, isolated in-memory SQLite database.

	Never connects to MariaDB or any production LMS database.
	"""
	conn = sqlite3.connect(":memory:", isolation_level=None)
	started = time.monotonic()

	def _progress_check() -> int:
		if time.monotonic() - started > timeout_seconds:
			return 1
		return 0

	conn.set_progress_handler(_progress_check, 10000)

	try:
		cur = conn.cursor()
		if setup_script and setup_script.strip():
			conn.executescript(setup_script)

		last_columns: list[str] = []
		last_rows: list[list[Any]] = []
		messages: list[str] = []

		for stmt in _split_statements(student_sql):
			cur.execute(stmt)
			if cur.description:
				last_columns = [col[0] for col in cur.description]
				fetched = cur.fetchmany(max_rows)
				last_rows = [list(r) for r in fetched]
			else:
				if cur.rowcount is not None and cur.rowcount >= 0:
					messages.append(f"Query OK, {cur.rowcount} row(s) affected")

		if last_columns:
			output_lines = [" | ".join(last_columns)]
			output_lines.append("-" * len(output_lines[0]))
			for row in last_rows:
				output_lines.append(" | ".join("NULL" if v is None else str(v) for v in row))
			formatted = "\n".join(output_lines)
		else:
			formatted = "\n".join(messages) if messages else "Query executed successfully."

		return last_columns, last_rows, formatted
	finally:
		conn.close()


def check_engine_health() -> dict[str, Any]:
	return {
		"provider": "SQLite",
		"healthy": True,
		"latency_ms": 0.5,
		"version": sqlite3.sqlite_version,
	}


def get_supported_languages() -> list[dict[str, Any]]:
	return [{"id": "sqlite", "name": f"SQLite ({sqlite3.sqlite_version})"}]


def execute_sql(
	student_sql: str,
	setup_script: str = "",
	time_limit: float = 3.0,
	max_rows: int = 500,
) -> dict[str, Any]:
	started = time.perf_counter()
	try:
		_validate_student_sql(student_sql)
		columns, rows, formatted = _run_in_isolated_sqlite(
			setup_script=setup_script,
			student_sql=student_sql,
			max_rows=max_rows,
			timeout_seconds=min(float(time_limit or 3.0), 10.0),
		)
		duration_ms = round((time.perf_counter() - started) * 1000, 2)
		return {
			"provider": "SQLite",
			"provider_token": "",
			"language": "SQL",
			"runtime_version": f"SQLite {sqlite3.sqlite_version}",
			"status": "Accepted",
			"stdout": formatted,
			"stderr": "",
			"compile_output": "",
			"columns": columns,
			"rows": rows,
			"rows_json": json.dumps({"columns": columns, "rows": rows}),
			"execution_time_ms": duration_ms,
			"memory_kb": 0.0,
			"api_latency_ms": duration_ms,
		}
	except sqlite3.OperationalError as exc:
		duration_ms = round((time.perf_counter() - started) * 1000, 2)
		msg = str(exc)
		status = "Time Limit Exceeded" if "interrupted" in msg.lower() else "Runtime Error"
		return {
			"provider": "SQLite",
			"provider_token": "",
			"language": "SQL",
			"runtime_version": f"SQLite {sqlite3.sqlite_version}",
			"status": status,
			"stdout": "",
			"stderr": msg,
			"compile_output": "",
			"columns": [],
			"rows": [],
			"execution_time_ms": duration_ms,
			"memory_kb": 0.0,
			"api_latency_ms": duration_ms,
		}
	except Exception as exc:
		duration_ms = round((time.perf_counter() - started) * 1000, 2)
		return {
			"provider": "SQLite",
			"provider_token": "",
			"language": "SQL",
			"runtime_version": f"SQLite {sqlite3.sqlite_version}",
			"status": "Runtime Error",
			"stdout": "",
			"stderr": str(exc),
			"compile_output": "",
			"columns": [],
			"rows": [],
			"execution_time_ms": duration_ms,
			"memory_kb": 0.0,
			"api_latency_ms": duration_ms,
		}


def evaluate_sql_query(
	student_sql: str,
	setup_script: str,
	expected_query: str = "",
	expected_output: str = "",
	time_limit: float = 3.0,
) -> tuple[bool, dict[str, Any], str]:
	student_res = execute_sql(student_sql=student_sql, setup_script=setup_script, time_limit=time_limit)
	if student_res["status"] != "Accepted":
		return False, student_res, student_res.get("stderr") or student_res["status"]

	if expected_query and expected_query.strip():
		exp_res = execute_sql(student_sql=expected_query, setup_script=setup_script, time_limit=time_limit)
		if exp_res["status"] == "Accepted":
			student_rows = [[str(c) if c is not None else None for c in r] for r in student_res.get("rows", [])]
			exp_rows = [[str(c) if c is not None else None for c in r] for r in exp_res.get("rows", [])]
			matched = student_rows == exp_rows
			return matched, student_res, exp_res.get("stdout", "")

	matched = (student_res.get("stdout") or "").strip() == (expected_output or "").strip()
	return matched, student_res, expected_output
