#!/usr/bin/env python3
"""
Izensphere LMS – Lightweight Local IDE Connector (izensphere:// protocol handler).

Supports Windows, Linux, and WSL:
- Registers `izensphere://` custom URL protocol (`--install`).
- Handles `izensphere://launch?ticket=...&url=...&ide=vscode`.
- Validates the single-use ticket with Frappe LMS, opens the detected IDE
  on the local workspace folder, and reports connection status back to LMS.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path


SUPPORTED_IDES = {
	"vscode": ["code", "code-insiders"],
}


def detect_ide(ide: str) -> str | None:
	for cmd in SUPPORTED_IDES.get(ide, []):
		path = shutil.which(cmd)
		if path:
			return path
	if ide == "vscode":
		wsl_code = Path("/mnt/c/Users/HP/AppData/Local/Programs/Microsoft VS Code/bin/code")
		if wsl_code.exists():
			return str(wsl_code)
	return None


def post_json(base_url: str, method_path: str, payload: dict) -> dict:
	url = urllib.parse.urljoin(base_url.rstrip("/") + "/", method_path.lstrip("/"))
	data = json.dumps(payload).encode("utf-8")
	req = urllib.request.Request(
		url,
		data=data,
		headers={"Content-Type": "application/json"},
		method="POST",
	)
	with urllib.request.urlopen(req, timeout=15) as resp:
		parsed = json.loads(resp.read().decode("utf-8"))
		return parsed.get("message", parsed)


def handle_uri(raw_uri: str) -> int:
	parsed = urllib.parse.urlparse(raw_uri)
	if parsed.scheme != "izensphere":
		print(f"Unsupported scheme: {parsed.scheme}", file=sys.stderr)
		return 1

	params = urllib.parse.parse_qs(parsed.query)
	ticket = (params.get("ticket") or [""])[0]
	base_url = (params.get("url") or ["https://izensphere.lms.com"])[0]
	ide = (params.get("ide") or ["vscode"])[0]

	if not ticket:
		print("Missing launch ticket in URI.", file=sys.stderr)
		return 1

	session = post_json(
		base_url,
		"/api/method/lms.ide_integration.api.launch.validate_ide_launch_ticket",
		{"ticket": ticket},
	)

	safe_course = "".join(c if c.isalnum() or c in "-_" else "_" for c in session["course"])
	safe_batch = "".join(c if c.isalnum() or c in "-_" else "_" for c in (session.get("batch") or "course-only"))
	workspace_dir = (Path.home() / "izensphere-workspaces" / safe_course / safe_batch).resolve()
	workspace_dir.mkdir(parents=True, exist_ok=True)

	(workspace_dir / ".izensphere-context.json").write_text(
		json.dumps(
			{
				"course": session["course"],
				"batch": session.get("batch") or "course-only",
				"workspace": session["workspace"],
				"environment": ide,
			},
			indent=2,
		),
		encoding="utf-8",
	)

	binary = detect_ide(ide)
	if not binary:
		post_json(
			base_url,
			"/api/method/lms.ide_integration.api.launch.report_ide_connection_status",
			{"session_id": session["session_id"], "status": "Error", "details": f"{ide} not installed"},
		)
		print(f"{ide} executable not found. Please install {ide} and try again.", file=sys.stderr)
		return 1

	subprocess.Popen([binary, str(workspace_dir)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
	post_json(
		base_url,
		"/api/method/lms.ide_integration.api.launch.report_ide_connection_status",
		{"session_id": session["session_id"], "status": "Connected", "details": f"Opened {workspace_dir}"},
	)
	print(f"Connected {ide} to {workspace_dir}")
	return 0


def install_protocol() -> int:
	script_path = Path(__file__).resolve()
	if sys.platform.startswith("linux"):
		apps_dir = Path.home() / ".local" / "share" / "applications"
		apps_dir.mkdir(parents=True, exist_ok=True)
		desktop_file = apps_dir / "izensphere-connector.desktop"
		desktop_file.write_text(
			f"[Desktop Entry]\n"
			f"Name=Izensphere IDE Connector\n"
			f"Exec={sys.executable} {script_path} %u\n"
			f"Type=Application\n"
			f"Terminal=false\n"
			f"MimeType=x-scheme-handler/izensphere;\n",
			encoding="utf-8",
		)
		subprocess.run(["xdg-mime", "default", "izensphere-connector.desktop", "x-scheme-handler/izensphere"], check=False)
		print(f"Registered izensphere:// protocol via {desktop_file}")
		return 0

	print("On Windows, register HKCU\\Software\\Classes\\izensphere\\shell\\open\\command to run this script with \"%1\".")
	return 0


def main() -> int:
	parser = argparse.ArgumentParser(description="Izensphere Local IDE Connector")
	parser.add_argument("uri", nargs="?", help="izensphere://launch?... URI")
	parser.add_argument("--install", action="store_true", help="Register izensphere:// protocol handler")
	args = parser.parse_args()

	if args.install:
		return install_protocol()
	if args.uri:
		try:
			return handle_uri(args.uri)
		except Exception as exc:
			log_path = Path.home() / "izensphere-connector.log"
			log_path.write_text(f"URI: {args.uri}\nError: {exc}\n", encoding="utf-8")
			print(f"Error: {exc}", file=sys.stderr)
			return 1
	parser.print_help()
	return 0


if __name__ == "__main__":
	sys.exit(main())
