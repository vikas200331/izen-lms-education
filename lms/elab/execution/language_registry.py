# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

from __future__ import annotations

SUPPORTED_LANGUAGES = [
	"Python",
	"Java",
	"C",
	"C++",
	"JavaScript",
	"SQL",
	"PHP",
]

LANGUAGE_SPECS: dict[str, dict] = {
	"Python": {
		"label": "Python",
		"monaco_id": "python",
		"filename": "main.py",
		"multi_file": True,
		"judge0_id": 71,
		"judge0_aliases": ["python (3", "python3", "python"],
		"piston_language": "python",
		"piston_aliases": ["python", "python3"],
		"starter_code": (
			'def main():\n'
			'    # Read input using input()\n'
			'    print("Hello, Izensphere e-Lab!")\n\n\n'
			'if __name__ == "__main__":\n'
			'    main()\n'
		),
	},
	"Java": {
		"label": "Java",
		"monaco_id": "java",
		"filename": "Main.java",
		"multi_file": True,
		"judge0_id": 62,
		"judge0_aliases": ["java (openjdk", "java"],
		"piston_language": "java",
		"piston_aliases": ["java"],
		"starter_code": (
			'import java.util.*;\n\n'
			'public class Main {\n'
			'    public static void main(String[] args) {\n'
			'        Scanner sc = new Scanner(System.in);\n'
			'        System.out.println("Hello, Izensphere e-Lab!");\n'
			'    }\n'
			'}\n'
		),
	},
	"C": {
		"label": "C",
		"monaco_id": "c",
		"filename": "main.c",
		"multi_file": True,
		"judge0_id": 50,
		"judge0_aliases": ["c (gcc", "c ("],
		"piston_language": "c",
		"piston_aliases": ["c", "gcc"],
		"starter_code": (
			'#include <stdio.h>\n\n'
			'int main(void) {\n'
			'    printf("Hello, Izensphere e-Lab!\\n");\n'
			'    return 0;\n'
			'}\n'
		),
	},
	"C++": {
		"label": "C++",
		"monaco_id": "cpp",
		"filename": "main.cpp",
		"multi_file": True,
		"judge0_id": 54,
		"judge0_aliases": ["c++ (gcc", "c++"],
		"piston_language": "c++",
		"piston_aliases": ["c++", "cpp", "g++"],
		"starter_code": (
			'#include <iostream>\n'
			'using namespace std;\n\n'
			'int main() {\n'
			'    cout << "Hello, Izensphere e-Lab!" << endl;\n'
			'    return 0;\n'
			'}\n'
		),
	},
	"JavaScript": {
		"label": "JavaScript",
		"monaco_id": "javascript",
		"filename": "main.js",
		"multi_file": True,
		"judge0_id": 63,
		"judge0_aliases": ["javascript (node", "javascript"],
		"piston_language": "javascript",
		"piston_aliases": ["javascript", "js", "node"],
		"starter_code": (
			'const fs = require("fs");\n'
			'const input = fs.readFileSync(0, "utf8").trim();\n'
			'console.log("Hello, Izensphere e-Lab!");\n'
		),
	},
	"SQL": {
		"label": "SQL",
		"monaco_id": "sql",
		"filename": "query.sql",
		"multi_file": False,
		"judge0_id": 82,
		"judge0_aliases": ["sql (sqlite"],
		"piston_language": "sqlite3",
		"piston_aliases": ["sqlite3", "sql"],
		"starter_code": (
			'-- Write your SQL query below\n'
			'SELECT \'Hello, Izensphere e-Lab!\' AS message;\n'
		),
	},
	"PHP": {
		"label": "PHP",
		"monaco_id": "php",
		"filename": "main.php",
		"multi_file": True,
		"judge0_id": 68,
		"judge0_aliases": ["php"],
		"piston_language": "php",
		"piston_aliases": ["php"],
		"starter_code": (
			'<?php\n'
			'echo "Hello, Izensphere e-Lab!\\n";\n'
		),
	},
}


def is_supported_language(language: str) -> bool:
	return language in LANGUAGE_SPECS


def get_language_spec(language: str) -> dict:
	if language not in LANGUAGE_SPECS:
		raise ValueError(f"Unsupported language: {language}")
	return LANGUAGE_SPECS[language]


def get_all_language_specs() -> list[dict]:
	return [dict(spec) for spec in LANGUAGE_SPECS.values()]


def resolve_judge0_language_id(language: str, available_languages: list[dict] | None = None) -> int | None:
	spec = get_language_spec(language)
	if available_languages:
		for alias in spec["judge0_aliases"]:
			for lang in available_languages:
				name = (lang.get("name") or "").lower()
				if name.startswith(alias) or alias in name:
					return int(lang["id"])
	return spec.get("judge0_id")


def resolve_piston_runtime(language: str, runtimes: list[dict] | None = None) -> tuple[str, str | None]:
	spec = get_language_spec(language)
	if runtimes:
		aliases = [a.lower() for a in spec["piston_aliases"]]
		for rt in runtimes:
			rt_lang = (rt.get("language") or "").lower()
			rt_aliases = [a.lower() for a in (rt.get("aliases") or [])]
			if rt_lang in aliases or any(a in rt_aliases for a in aliases):
				return rt["language"], rt.get("version")
	return spec["piston_language"], None
