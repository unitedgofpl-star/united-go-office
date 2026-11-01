"""PUBLISHER — Agen Posting.
Memposting carousel ke Facebook Page + Instagram lewat Meta Graph API resmi (gratis).

Trik tanpa hosting: foto diunggah dulu ke FB Page sebagai foto *unpublished*,
lalu URL CDN Facebook-nya dipakai Instagram. Jadi tidak perlu server/hosting gambar.

Env yang dibutuhkan:
  META_PAGE_TOKEN   — Page Access Token jangka panjang
  META_PAGE_ID      — ID Facebook Page United Go
  META_IG_USER_ID   — ID akun Instagram Business/Creator yang terhubung ke Page
"""
import os
import time
from pathlib import Path

import requests

GV = os.getenv("META_GRAPH_VERSION", "v23.0")
G = f"https://graph.facebook.com/{GV}"


class Publisher:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.token = os.getenv("META_PAGE_TOKEN")
        self.page = os.getenv("META_PAGE_ID")
        self.ig = os.getenv("META_IG_USER_ID")
        self.dry = not (self.token and self.page)
        if self.dry:
            print("[publisher] Token Meta belum ada → MODE DRAFT (tidak memposting)")

    def _post(self, path, **kw):
        kw.setdefault("data", {})["access_token"] = self.token
        r = requests.post(f"{G}/{path}", timeout=120, **kw)
        if not r.ok:
            raise RuntimeError(f"Graph API {path}: {r.status_code} {r.text[:300]}")
        return r.json()

    def _get(self, path, **params):
        params["access_token"] = self.token
        r = requests.get(f"{G}/{path}", params=params, timeout=60)
        r.raise_for_status()
        return r.json()

    # ---------- Facebook ----------
    def _upload_unpublished(self, files: list[Path]) -> list[str]:
        ids = []
        for f in files:
            with open(f, "rb") as fh:
                res = self._post(f"{self.page}/photos", data={"published": "false"}, files={"source": fh})
            ids.append(res["id"])
        return ids

    def _fb_post(self, photo_ids: list[str], caption: str) -> str:
        data = {"message": caption}
        for i, pid in enumerate(photo_ids):
            data[f"attached_media[{i}]"] = f'{{"media_fbid":"{pid}"}}'
        return self._post(f"{self.page}/feed", data=data)["id"]

    # ---------- Instagram ----------
    def _ig_carousel(self, urls: list[str], caption: str) -> str:
        children = [self._post(f"{self.ig}/media", data={"image_url": u, "is_carousel_item": "true"})["id"]
                    for u in urls[:10]]  # batas IG: 10 slide
        parent = self._post(f"{self.ig}/media", data={
            "media_type": "CAROUSEL", "children": ",".join(children), "caption": caption})["id"]
        for _ in range(30):  # tunggu IG selesai memproses
            st = self._get(parent, fields="status_code").get("status_code")
            if st == "FINISHED":
                break
            if st == "ERROR":
                raise RuntimeError("IG gagal memproses carousel")
            time.sleep(5)
        return self._post(f"{self.ig}/media_publish", data={"creation_id": parent})["id"]

    def links(self, result: dict) -> dict:
        """Link publik postingan (untuk dibagikan ke grup)."""
        out = {}
        try:
            if result.get("instagram"):
                out["instagram"] = self._get(result["instagram"], fields="permalink").get("permalink")
        except Exception as e:
            print(f"[publisher] link IG gagal: {e}")
        try:
            if result.get("facebook"):
                out["facebook"] = self._get(result["facebook"], fields="permalink_url").get("permalink_url")
        except Exception as e:
            print(f"[publisher] link FB gagal: {e}")
        return out

    # ---------- utama ----------
    def publish(self, files: list[Path], caption: str) -> dict:
        result = {"facebook": None, "instagram": None, "dry_run": self.dry}
        if self.dry:
            return result
        pub = self.cfg["publishing"]
        photo_ids = self._upload_unpublished(files)
        if pub.get("facebook"):
            result["facebook"] = self._fb_post(photo_ids, caption)
            print(f"[publisher] FB terposting: {result['facebook']}")
        if pub.get("instagram") and self.ig:
            urls = [self._get(pid, fields="images")["images"][0]["source"] for pid in photo_ids]
            result["instagram"] = self._ig_carousel(urls, caption)
            print(f"[publisher] IG terposting: {result['instagram']}")
        return result
