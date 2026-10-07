"""Otak bersama para agen: LLM gratis dengan cadangan berlapis.

Urutan: Google Gemini (free tier) -> Groq (free tier) -> template offline.
Jadi kantor tetap jalan walau kuota habis atau API key belum diisi.
"""
import json
import os

import requests

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")


def _gemini(prompt: str, system: str) -> str | None:
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return None
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={key}"
    body = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.9, "maxOutputTokens": 900},
    }
    try:
        r = requests.post(url, json=body, timeout=60)
        r.raise_for_status()
        return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception as e:  # kuota habis, jaringan, dsb.
        print(f"[llm] Gemini gagal: {e}")
        return None


def _groq(prompt: str, system: str) -> str | None:
    key = os.getenv("GROQ_API_KEY")
    if not key:
        return None
    try:
        r = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": GROQ_MODEL,
                "temperature": 0.9,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            },
            timeout=60,
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"].strip()
    except Exception as e:
        print(f"[llm] Groq gagal: {e}")
        return None


def ask(prompt: str, system: str = "", fallback: str = "") -> str:
    """Tanya LLM; kalau semua gagal kembalikan `fallback`."""
    return _gemini(prompt, system) or _groq(prompt, system) or fallback


def ask_json(prompt: str, system: str = "", fallback: dict | None = None) -> dict:
    raw = ask(prompt + "\n\nBalas HANYA dengan JSON valid, tanpa penjelasan.", system, "")
    if raw:
        raw = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            print("[llm] JSON tidak valid, pakai fallback")
    return fallback or {}
