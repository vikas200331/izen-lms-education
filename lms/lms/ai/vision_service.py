# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

from __future__ import annotations

import base64
import hashlib
import json
import mimetypes
import os
from pathlib import Path
from typing import Any

import frappe
import requests

from lms.lms.ai.ai_service import (
	_parse_ai_json_response,
	get_ai_settings,
	get_claude_api_key,
	get_gemini_api_key,
	get_openai_api_key,
)
from lms.lms.ai.document_extractor import get_file_absolute_path
from lms.lms.ai.provider_capabilities import resolve_capability_provider

VISION_PROMPT = (
	"You are an educational visual analysis engine. Inspect the image carefully and return ONLY valid JSON with:\n"
	'{"visual_type": "Diagram|Flowchart|Chart|Graph|Table|Mathematical Diagram|Scientific Illustration|Circuit Diagram|UML Diagram|Code Illustration|Other", '
	'"detected_labels": ["label1", "label2"], '
	'"educational_summary": "concise factual description of what the visual depicts", '
	'"key_concepts": ["concept1", "concept2"], '
	'"suggested_question_angles": ["angle1", "angle2"]}'
)


def _load_image_base64(image_url: str) -> tuple[str, str] | tuple[None, None]:
	abs_path = get_file_absolute_path(image_url)
	if not abs_path or not os.path.exists(abs_path):
		return None, None
	mime, _ = mimetypes.guess_type(abs_path)
	if not mime or not mime.startswith("image/"):
		mime = "image/png"
	b64 = base64.b64encode(Path(abs_path).read_bytes()).decode("ascii")
	return b64, mime


def _call_gemini_vision(b64: str, mime: str, prompt: str, model: str) -> str:
	api_key = get_gemini_api_key()
	url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
	payload = {
		"contents": [
			{
				"parts": [
					{"text": prompt},
					{"inlineData": {"mimeType": mime, "data": b64}},
				]
			}
		]
	}
	resp = requests.post(url, json=payload, timeout=45)
	resp.raise_for_status()
	data = resp.json()
	return data["candidates"][0]["content"]["parts"][0]["text"]


def _call_openai_vision(b64: str, mime: str, prompt: str, model: str) -> str:
	api_key = get_openai_api_key()
	resp = requests.post(
		"https://api.openai.com/v1/chat/completions",
		headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
		json={
			"model": model,
			"messages": [
				{
					"role": "user",
					"content": [
						{"type": "text", "text": prompt},
						{"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
					],
				}
			],
			"max_tokens": 800,
		},
		timeout=45,
	)
	resp.raise_for_status()
	return resp.json()["choices"][0]["message"]["content"]


def _call_claude_vision(b64: str, mime: str, prompt: str, model: str) -> str:
	api_key = get_claude_api_key()
	resp = requests.post(
		"https://api.anthropic.com/v1/messages",
		headers={
			"x-api-key": api_key,
			"anthropic-version": "2023-06-01",
			"Content-Type": "application/json",
		},
		json={
			"model": model,
			"max_tokens": 800,
			"messages": [
				{
					"role": "user",
					"content": [
						{"type": "image", "source": {"type": "base64", "media_type": mime, "data": b64}},
						{"type": "text", "text": prompt},
					],
				}
			],
		},
		timeout=45,
	)
	resp.raise_for_status()
	return resp.json()["content"][0]["text"]


def _call_ollama_vision(b64: str, prompt: str, model: str, ollama_url: str) -> str:
	resp = requests.post(
		f"{ollama_url.rstrip('/')}/api/generate",
		json={"model": model, "prompt": prompt, "images": [b64], "stream": False},
		timeout=60,
	)
	resp.raise_for_status()
	return resp.json().get("response", "")


def analyze_visual_asset(
	image_url: str,
	context_hint: str = "",
	preferred_provider: str | None = None,
) -> dict[str, Any]:
	"""Analyze an image/diagram using a vision-capable AI provider."""
	b64, mime = _load_image_base64(image_url)
	if not b64 or not mime:
		return {
			"image_url": image_url,
			"visual_type": "Other",
			"detected_labels": [],
			"educational_summary": context_hint or os.path.basename(image_url),
			"key_concepts": [],
			"vision_provider": None,
			"error": "Image file not found on disk",
		}

	provider_info = resolve_capability_provider("vision_understanding", preferred_provider)
	if not provider_info:
		return {
			"image_url": image_url,
			"visual_type": "Diagram",
			"detected_labels": [],
			"educational_summary": context_hint or f"Visual asset: {os.path.basename(image_url)}",
			"key_concepts": [],
			"vision_provider": None,
			"requires_manual_caption": True,
		}

	prompt = VISION_PROMPT
	if context_hint:
		prompt += f"\n\nCourse/Lesson Context: {context_hint[:600]}"

	pname = provider_info["provider"]
	model = provider_info["model"]
	settings = get_ai_settings()

	try:
		if pname == "Gemini":
			raw = _call_gemini_vision(b64, mime, prompt, model)
		elif pname == "OpenAI":
			raw = _call_openai_vision(b64, mime, prompt, model)
		elif pname == "Claude":
			raw = _call_claude_vision(b64, mime, prompt, model)
		else:
			raw = _call_ollama_vision(b64, prompt, model, settings.get("ollama_url") or "http://localhost:11434")

		parsed = _parse_ai_json_response(raw, "vision_analysis") or {}
		return {
			"image_url": image_url,
			"visual_type": parsed.get("visual_type") or "Diagram",
			"detected_labels": parsed.get("detected_labels") or [],
			"educational_summary": parsed.get("educational_summary") or raw[:500],
			"key_concepts": parsed.get("key_concepts") or [],
			"suggested_question_angles": parsed.get("suggested_question_angles") or [],
			"vision_provider": pname,
			"vision_model": model,
		}
	except Exception as exc:
		return {
			"image_url": image_url,
			"visual_type": "Diagram",
			"detected_labels": [],
			"educational_summary": context_hint or os.path.basename(image_url),
			"key_concepts": [],
			"vision_provider": pname,
			"error": str(exc),
		}


def generate_educational_illustration(
	prompt: str,
	preferred_provider: str | None = None,
) -> dict[str, Any] | None:
	"""Generate an educational diagram/illustration using a configured image-generation provider."""
	provider_info = resolve_capability_provider("image_generation", preferred_provider)
	if not provider_info:
		return None

	pname = provider_info["provider"]
	if pname == "OpenAI":
		api_key = get_openai_api_key()
		if not api_key:
			return None
		resp = requests.post(
			"https://api.openai.com/v1/images/generations",
			headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
			json={
				"model": "dall-e-3",
				"prompt": f"Clean educational textbook diagram with clear labels: {prompt}",
				"n": 1,
				"size": "1024x1024",
				"response_format": "b64_json",
			},
			timeout=60,
		)
		resp.raise_for_status()
		b64_img = resp.json()["data"][0]["b64_json"]
		raw_bytes = base64.b64decode(b64_img)
		digest = hashlib.sha256(raw_bytes).hexdigest()[:12]
		site_files = Path(frappe.get_site_path("public", "files"))
		site_files.mkdir(parents=True, exist_ok=True)
		fname = f"ai_gen_{digest}.png"
		(site_files / fname).write_bytes(raw_bytes)
		return {"image_url": f"/files/{fname}", "provider": "OpenAI", "prompt": prompt}

	return None
