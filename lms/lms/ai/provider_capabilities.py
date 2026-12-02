# Copyright (c) 2026, Izensphere and contributors
# For license information, please see license.txt

from __future__ import annotations

from typing import Any

from lms.lms.ai.ai_service import (
	get_ai_settings,
	get_claude_api_key,
	get_gemini_api_key,
	get_openai_api_key,
	normalize_provider,
)

VISION_MODEL_HINTS = {
	"Gemini": ("gemini-2.5", "gemini-2.0", "gemini-1.5", "gemini-3", "gemini-flash", "gemini-pro"),
	"OpenAI": ("gpt-4o", "gpt-4-turbo", "gpt-4.1", "o1", "o3", "o4"),
	"Claude": ("claude-sonnet-4", "claude-opus-4", "claude-haiku-4", "claude-3-5", "claude-3-7", "claude-3-opus"),
	"Ollama": ("llava", "qwen2.5vl", "qwen2-vl", "llama3.2-vision", "moondream", "minicpm-v", "gemma3"),
}

IMAGE_GEN_CAPABLE = {
	"OpenAI": True,   # DALL-E 3 / gpt-image-1
	"Gemini": True,   # Imagen / Gemini image generation when enabled
	"Claude": False,
	"Ollama": False,
}

EMBEDDING_CAPABLE = {
	"OpenAI": True,
	"Gemini": True,
	"Ollama": True,
	"Claude": False,
}


def model_supports_vision(provider: str, model: str | None = None) -> bool:
	p = normalize_provider(provider)
	m = (model or "").lower()
	if p == "Gemini":
		return True if not m else any(h in m for h in VISION_MODEL_HINTS["Gemini"])
	if p == "Claude":
		return any(h in m for h in VISION_MODEL_HINTS["Claude"]) if m else True
	if p == "OpenAI":
		return any(h in m for h in VISION_MODEL_HINTS["OpenAI"]) if m else True
	if p == "Ollama":
		return any(h in m for h in VISION_MODEL_HINTS["Ollama"])
	return False


def get_provider_capability_matrix() -> dict[str, Any]:
	settings = get_ai_settings()
	active_provider = normalize_provider(settings.get("ai_provider"))

	ollama_url = settings.get("ollama_url") or "http://localhost:11434"
	ollama_model = settings.get("ollama_model") or ""
	openai_model = settings.get("openai_model") or "gpt-4o-mini"
	claude_model = settings.get("claude_model") or "claude-sonnet-4-6"
	gemini_model = settings.get("gemini_model") or "gemini-2.5-flash"

	has_openai = bool(get_openai_api_key())
	has_claude = bool(get_claude_api_key())
	has_gemini = bool(get_gemini_api_key())

	providers = [
		{
			"provider": "Ollama",
			"configured": bool(ollama_url and ollama_model),
			"model": ollama_model or "(not set)",
			"text_generation": True,
			"vision_understanding": model_supports_vision("Ollama", ollama_model),
			"image_generation": False,
			"embedding_generation": True,
			"answer_verification": True,
		},
		{
			"provider": "Gemini",
			"configured": has_gemini,
			"model": gemini_model,
			"text_generation": has_gemini,
			"vision_understanding": has_gemini and model_supports_vision("Gemini", gemini_model),
			"image_generation": has_gemini,
			"embedding_generation": has_gemini,
			"answer_verification": has_gemini,
		},
		{
			"provider": "OpenAI",
			"configured": has_openai,
			"model": openai_model,
			"text_generation": has_openai,
			"vision_understanding": has_openai and model_supports_vision("OpenAI", openai_model),
			"image_generation": has_openai,
			"embedding_generation": has_openai,
			"answer_verification": has_openai,
		},
		{
			"provider": "Claude",
			"configured": has_claude,
			"model": claude_model,
			"text_generation": has_claude,
			"vision_understanding": has_claude and model_supports_vision("Claude", claude_model),
			"image_generation": False,
			"embedding_generation": False,
			"answer_verification": has_claude,
		},
	]

	return {
		"active_provider": active_provider,
		"providers": providers,
	}


def resolve_capability_provider(capability: str, preferred_provider: str | None = None) -> dict[str, Any] | None:
	"""Return the best configured provider dict for `capability`."""
	matrix = get_provider_capability_matrix()
	rows = matrix["providers"]
	if preferred_provider:
		pref = normalize_provider(preferred_provider)
		for r in rows:
			if r["provider"] == pref and r.get(capability):
				return r
	active = matrix["active_provider"]
	for r in rows:
		if r["provider"] == active and r.get(capability):
			return r
	for r in rows:
		if r.get("configured") and r.get(capability):
			return r
	return None
