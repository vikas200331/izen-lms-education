#!/usr/bin/env python3
"""Lightweight Piston API v2-compatible sandboxed execution service using Linux Bubblewrap (bwrap).

Runs as an independent OS process, executing untrusted code inside an isolated
namespace sandbox (--unshare-net, --unshare-pid, --unshare-ipc, read-only system
binds, ephemeral workspace, resource limits, and strict wall-clock timeouts).
"""

from __future__ import annotations

import json
import os
import resource
import shutil
import subprocess
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

HOST = os.environ.get("PISTON_SANDBOX_HOST", "127.0.0.1")
PORT = int(os.environ.get("PISTON_SANDBOX_PORT", "2000"))

BWRAP_BIN = shutil.which("bwrap") or "/usr/bin/bwrap"
PYTHON_BIN = "/usr/bin/python3" if Path("/usr/bin/python3").exists() else shutil.which("python3")
GCC_BIN = shutil.which("gcc")
GPP_BIN = shutil.which("g++")
NODE_BIN = shutil.which("node")
JAVA_BIN = shutil.which("java")
JAVAC_BIN = shutil.which("javac")
PHP_BIN = shutil.which("php")


def discover_runtimes() -> list[dict[str, Any]]:
	runtimes: list[dict[str, Any]] = []
	if PYTHON_BIN:
		runtimes.append({"language": "python", "version": "3.x", "aliases": ["python3", "py"]})
	if GCC_BIN:
		runtimes.append({"language": "c", "version": "gcc", "aliases": ["gcc"]})
	if GPP_BIN:
		runtimes.append({"language": "c++", "version": "g++", "aliases": ["cpp", "g++"]})
	if NODE_BIN:
		runtimes.append({"language": "javascript", "version": "node", "aliases": ["js", "node"]})
	if JAVA_BIN and JAVAC_BIN:
		runtimes.append({"language": "java", "version": "openjdk", "aliases": []})
	if PHP_BIN:
		runtimes.append({"language": "php", "version": "8.x", "aliases": []})
	return runtimes


def _bwrap_cmd(workdir: str, cmd: list[str], extra_ro_binds: list[str] | None = None) -> list[str]:
	args = [
		BWRAP_BIN,
		"--die-with-parent",
		"--unshare-net",
		"--unshare-pid",
		"--unshare-ipc",
		"--unshare-uts",
		"--proc", "/proc",
		"--dev", "/dev",
		"--tmpfs", "/tmp",
		"--bind", workdir, "/work",
		"--chdir", "/work",
	]
	for sys_dir in ("/usr", "/bin", "/lib", "/lib64", "/etc/alternatives"):
		if Path(sys_dir).exists():
			args.extend(["--ro-bind", sys_dir, sys_dir])
	for extra in extra_ro_binds or []:
		if extra and Path(extra).exists():
			args.extend(["--ro-bind", extra, extra])
	args.extend(["--setenv", "HOME", "/work", "--setenv", "PATH", "/usr/bin:/bin"])
	args.extend(cmd)
	return args


def _set_limits(memory_bytes: int, cpu_seconds: int) -> None:
	if memory_bytes > 0:
		try:
			resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
		except Exception:
			pass
	if cpu_seconds > 0:
		try:
			resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds))
		except Exception:
			pass
	try:
		resource.setrlimit(resource.RLIMIT_FSIZE, (10 * 1024 * 1024, 10 * 1024 * 1024))
	except Exception:
		pass


def _run_sandboxed(
	workdir: str,
	cmd: list[str],
	stdin_data: str = "",
	timeout_sec: float = 5.0,
	memory_bytes: int = 256 * 1024 * 1024,
	extra_ro_binds: list[str] | None = None,
) -> dict[str, Any]:
	full_cmd = _bwrap_cmd(workdir, cmd, extra_ro_binds=extra_ro_binds)
	cpu_lim = max(1, int(timeout_sec) + 1)
	try:
		proc = subprocess.run(
			full_cmd,
			input=stdin_data,
			text=True,
			capture_output=True,
			timeout=max(1.0, float(timeout_sec)),
			preexec_fn=lambda: _set_limits(memory_bytes, cpu_lim),
		)
		return {
			"stdout": proc.stdout or "",
			"stderr": proc.stderr or "",
			"output": (proc.stdout or "") + (proc.stderr or ""),
			"code": proc.returncode,
			"signal": None,
		}
	except subprocess.TimeoutExpired as exc:
		return {
			"stdout": (exc.stdout or "") if isinstance(exc.stdout, str) else "",
			"stderr": f"Execution timed out after {timeout_sec}s",
			"output": f"Execution timed out after {timeout_sec}s",
			"code": 137,
			"signal": "SIGKILL",
		}


def execute_piston_request(payload: dict[str, Any]) -> dict[str, Any]:
	language = (payload.get("language") or "").lower()
	files = payload.get("files") or []
	if not files:
		return {"run": {"stdout": "", "stderr": "No files provided", "code": 1, "signal": None}}

	stdin_data = payload.get("stdin") or ""
	run_timeout_s = min(float(payload.get("run_timeout") or 5000) / 1000.0, 15.0)
	compile_timeout_s = min(float(payload.get("compile_timeout") or 10000) / 1000.0, 15.0)
	memory_bytes = int(payload.get("run_memory_limit") or 256 * 1024 * 1024)

	with tempfile.TemporaryDirectory(prefix="elab_bwrap_") as tmpdir:
		os.chmod(tmpdir, 0o755)
		main_file = None
		for idx, f in enumerate(files):
			fname = os.path.basename(f.get("name") or f"file_{idx}")
			if idx == 0:
				main_file = fname
			(Path(tmpdir) / fname).write_text(f.get("content") or "", encoding="utf-8")

		if language in ("python", "python3", "py"):
			if not PYTHON_BIN:
				return {"run": {"stdout": "", "stderr": "Python runtime not found", "code": 1}}
			run_res = _run_sandboxed(tmpdir, [PYTHON_BIN, f"/work/{main_file}"], stdin_data, run_timeout_s, memory_bytes)
			return {"language": "python", "version": "3.x", "run": run_res}

		if language in ("c", "gcc"):
			if not GCC_BIN:
				return {"run": {"stdout": "", "stderr": "GCC not found", "code": 1}}
			comp = _run_sandboxed(tmpdir, [GCC_BIN, f"/work/{main_file}", "-O2", "-o", "/work/a.out"], "", compile_timeout_s, 512 * 1024 * 1024)
			if comp["code"] != 0:
				return {"language": "c", "version": "gcc", "compile": comp, "run": {"stdout": "", "stderr": "", "code": 1}}
			run_res = _run_sandboxed(tmpdir, ["/work/a.out"], stdin_data, run_timeout_s, memory_bytes)
			return {"language": "c", "version": "gcc", "compile": comp, "run": run_res}

		if language in ("c++", "cpp", "g++"):
			if not GPP_BIN:
				return {"run": {"stdout": "", "stderr": "G++ not found", "code": 1}}
			comp = _run_sandboxed(tmpdir, [GPP_BIN, f"/work/{main_file}", "-std=c++17", "-O2", "-o", "/work/a.out"], "", compile_timeout_s, 512 * 1024 * 1024)
			if comp["code"] != 0:
				return {"language": "c++", "version": "g++", "compile": comp, "run": {"stdout": "", "stderr": "", "code": 1}}
			run_res = _run_sandboxed(tmpdir, ["/work/a.out"], stdin_data, run_timeout_s, memory_bytes)
			return {"language": "c++", "version": "g++", "compile": comp, "run": run_res}

		if language in ("javascript", "js", "node"):
			if not NODE_BIN:
				return {"run": {"stdout": "", "stderr": "Node.js not found", "code": 1}}
			node_dir = str(Path(NODE_BIN).parent.parent)
			max_mb = max(64, int(memory_bytes / (1024 * 1024)))
			run_res = _run_sandboxed(
				tmpdir,
				[NODE_BIN, f"--max-old-space-size={max_mb}", f"/work/{main_file}"],
				stdin_data,
				run_timeout_s,
				0,  # V8 reserves large virtual address space; heap capped via --max-old-space-size
				extra_ro_binds=[node_dir],
			)
			return {"language": "javascript", "version": "node", "run": run_res}

		if language == "java" and JAVA_BIN and JAVAC_BIN:
			comp = _run_sandboxed(tmpdir, [JAVAC_BIN, f"/work/{main_file}"], "", compile_timeout_s, 512 * 1024 * 1024)
			if comp["code"] != 0:
				return {"language": "java", "version": "openjdk", "compile": comp, "run": {"stdout": "", "stderr": "", "code": 1}}
			cls_name = Path(main_file).stem
			run_res = _run_sandboxed(tmpdir, [JAVA_BIN, "-cp", "/work", cls_name], stdin_data, run_timeout_s, max(memory_bytes, 512 * 1024 * 1024))
			return {"language": "java", "version": "openjdk", "compile": comp, "run": run_res}

		if language == "php" and PHP_BIN:
			run_res = _run_sandboxed(tmpdir, [PHP_BIN, f"/work/{main_file}"], stdin_data, run_timeout_s, memory_bytes)
			return {"language": "php", "version": "8.x", "run": run_res}

		return {"run": {"stdout": "", "stderr": f"Runtime '{language}' is not installed on this sandbox host.", "code": 1}}


class PistonHandler(BaseHTTPRequestHandler):
	def _send_json(self, code: int, data: Any) -> None:
		body = json.dumps(data).encode("utf-8")
		self.send_response(code)
		self.send_header("Content-Type", "application/json")
		self.send_header("Content-Length", str(len(body)))
		self.end_headers()
		self.wfile.write(body)

	def do_GET(self) -> None:
		if self.path.rstrip("/").endswith("/runtimes"):
			self._send_json(200, discover_runtimes())
		else:
			self._send_json(404, {"message": "Not found"})

	def do_POST(self) -> None:
		if self.path.rstrip("/").endswith("/execute"):
			length = int(self.headers.get("Content-Length") or 0)
			raw = self.rfile.read(length) if length > 0 else b"{}"
			try:
				payload = json.loads(raw.decode("utf-8"))
			except Exception:
				self._send_json(400, {"message": "Invalid JSON"})
				return
			result = execute_piston_request(payload)
			self._send_json(200, result)
		else:
			self._send_json(404, {"message": "Not found"})

	def log_message(self, format: str, *args: Any) -> None:
		pass


if __name__ == "__main__":
	server = ThreadingHTTPServer((HOST, PORT), PistonHandler)
	print(f"Izensphere e-Lab Bubblewrap Piston Sandbox listening on http://{HOST}:{PORT}/api/v2/piston", flush=True)
	server.serve_forever()
