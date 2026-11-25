"""Pastikan token Meta yang dipakai adalah TOKEN HALAMAN (Page token).

Kalau di GitHub Secrets yang tersimpan ternyata token AKUN (user/system user token), Facebook menolak
unggahan foto: "(#200) Unpublished posts must be posted to a page as the page itself".
Fungsi ini otomatis menukar token akun → token halaman lewat GET /{page_id}?fields=access_token.
"""
import os

import requests

GV = os.getenv("META_GRAPH_VERSION", "v23.0")
G = f"https://graph.facebook.com/{GV}"
_CACHE: dict = {}


def clean(tok: str | None) -> str:
    return (tok or "").strip().strip('"').strip("'").replace("\n", "").replace(" ", "")


def page_token(token: str | None, page_id: str | None) -> str:
    token, page_id = clean(token), clean(page_id)
    if not token or not page_id:
        return token
    if (token, page_id) in _CACHE:
        return _CACHE[(token, page_id)]
    result = token
    try:
        r = requests.get(f"{G}/{page_id}", params={"fields": "access_token", "access_token": token}, timeout=30).json()
        pt = r.get("access_token")
        if pt and pt != token:
            print("[meta] token akun terdeteksi → otomatis ditukar ke token halaman")
            result = pt
        elif not pt:
            # cara kedua: daftar halaman milik akun (me/accounts)
            acc = requests.get(f"{G}/me/accounts", params={"fields": "id,access_token", "limit": 100, "access_token": token},
                               timeout=30).json()
            hit = next((a for a in acc.get("data", []) if str(a.get("id")) == page_id and a.get("access_token")), None)
            if hit:
                print("[meta] token akun → token halaman (lewat me/accounts)")
                result = hit["access_token"]
            else:
                # kemungkinan besar sudah token halaman — pakai apa adanya
                msg = r.get("error", {}).get("message") or acc.get("error", {}).get("message") or "token halaman"
                print(f"[meta] token dipakai apa adanya ({str(msg)[:80]})")
    except Exception as e:
        print(f"[meta] cek token gagal: {e}")
    _CACHE[(token, page_id)] = result
    return result
