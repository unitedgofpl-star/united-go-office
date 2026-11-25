"""Otak bersama para agen: LLM gratis dengan cadangan berlapis.

Urutan: Gemini (beberapa model, dengan coba-ulang) -> Groq -> template offline.
Jadi kantor tetap jalan walau server sibuk, kuota habis, atau API key belum diisi.
"""
import json
import os
import re
import time

import requests

# beberapa model = beberapa kuota gratis terpisah; kalau satu habis (429) langsung pindah ke berikutnya
GEMINI_MODELS = [m for m in [os.getenv("GEMINI_MODEL"), "gemini-flash-latest", "gemini-flash-lite-latest",
                             "gemini-2.5-flash", "gemini-2.5-flash-lite"] if m]
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
RETRY_CODES = {429, 500, 502, 503, 504}  # server sibuk / limit sementara
LAST = "cadangan"  # AI terakhir yang dipakai (ditampilkan di Markas)


def _gemini(prompt: str, system: str, json_mode: bool) -> str | None:
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return None
    cfg = {"temperature": 0.9, "maxOutputTokens": 2048}
    if json_mode:
        cfg["responseMimeType"] = "application/json"
    body = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": cfg,
    }
    for model in GEMINI_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for attempt in range(3):
            try:
                r = requests.post(url, headers={"x-goog-api-key": key.strip()}, json=body, timeout=55)
                if r.status_code == 429:
                    print(f"[llm] {model} kuota habis (429) → pindah model")
                    break
                if r.status_code in RETRY_CODES:
                    wait = 5 * (attempt + 1)
                    print(f"[llm] {model} sibuk ({r.status_code}), coba lagi {wait} detik...")
                    time.sleep(wait)
                    continue
                if not r.ok:
                    print(f"[llm] {model} error {r.status_code}: {r.text[:200]}")
                    break  # error permanen → coba model berikutnya
                parts = r.json()["candidates"][0]["content"]["parts"]
                text = "".join(p.get("text", "") for p in parts).strip()
                if text:
                    global LAST
                    LAST = model
                    print(f"[llm] OK via {model}")
                    return text
                break
            except Exception as e:
                print(f"[llm] {model} gagal: {e}")
                if "timed out" in str(e).lower():
                    break  # server lambat → langsung coba model berikutnya, jangan buang waktu 3x
                time.sleep(3)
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
        global LAST
        LAST = "groq"
        print("[llm] OK via Groq")
        return r.json()["choices"][0]["message"]["content"].strip()
    except Exception as e:
        print(f"[llm] Groq gagal: {e}")
        return None


def ask(prompt: str, system: str = "", fallback: str = "", json_mode: bool = False) -> str:
    """Tanya LLM; kalau semua gagal kembalikan `fallback`."""
    global LAST
    LAST = "cadangan"
    out = _gemini(prompt, system, json_mode) or _groq(prompt, system)
    if not out:
        print("[llm] Semua AI gagal → pakai teks cadangan")
    return out or fallback


def ask_json(prompt: str, system: str = "", fallback: dict | None = None) -> dict:
    raw = ask(prompt + "\n\nBalas HANYA dengan JSON valid, tanpa penjelasan.", system, "", json_mode=True)
    if raw:
        m = re.search(r"\{.*\}", raw, re.S)  # ambil blok JSON walau ada teks lain
        try:
            return json.loads(m.group(0) if m else raw)
        except json.JSONDecodeError:
            print("[llm] JSON tidak valid → pakai teks cadangan")
    return fallback or {}


def vision_check(image_bytes: bytes, mime: str, question: str) -> bool | None:
    """Tanya Gemini apakah foto cocok (ya/tidak). None = tidak bisa dicek (AI tidak tersedia)."""
    key = os.getenv("GEMINI_API_KEY")
    if not key or len(image_bytes) > 6_000_000:
        return None
    import base64
    body = {"contents": [{"parts": [
        {"inline_data": {"mime_type": mime, "data": base64.b64encode(image_bytes).decode()}},
        {"text": question + "\nJawab hanya satu kata: YA atau TIDAK."}]}],
        "generationConfig": {"temperature": 0, "maxOutputTokens": 5}}
    for model in ("gemini-flash-lite-latest", "gemini-flash-latest"):
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              headers={"x-goog-api-key": key.strip()}, json=body, timeout=40)
            if not r.ok:
                continue
            parts = r.json()["candidates"][0]["content"]["parts"]
            ans = "".join(p.get("text", "") for p in parts).strip().upper()
            if ans.startswith("YA") or ans.startswith("YES"):
                return True
            if ans.startswith("TIDAK") or ans.startswith("NO"):
                return False
        except Exception as e:
            print(f"[llm] cek foto gagal ({model}): {e}")
    return None
