"""Mesin video Reza berbasis REMOTION (folder reels-remotion/).

Python menyiapkan semua bahan (suara narator, waktu tiap kata, foto/klip bebas lisensi + titik wajah),
lalu Remotion (React + Chrome headless) merender video 1080x1920 30 fps dengan animasi motion-graphics.
"""
import io
import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RDIR = ROOT / "reels-remotion"
FPS = 30


def _ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg") or "ffmpeg"


def _focal(img) -> tuple[float, float]:
    """Titik wajah (persen) agar zoom & potongan 9:16 tidak memotong wajah."""
    try:
        from office.photos import cover_quality
        b = io.BytesIO()
        img.convert("RGB").save(b, "JPEG", quality=85)
        q = cover_quality(b.getvalue(), "image/jpeg")
        if q:
            return q["x"], q["y"]
    except Exception as e:
        print(f"[reza] titik wajah gagal: {e}")
    return 50.0, 30.0


def _cutout(img, dest: Path) -> dict:
    img = img.convert("RGBA")
    img.save(dest.with_suffix(".png"), "PNG")
    return {"type": "cutout", "src": f"job/{dest.with_suffix('.png').name}", "w": img.width, "h": img.height}


def _photo(img, dest: Path, focal=None) -> dict:
    img = img.convert("RGB")
    if img.height > 2400:
        img = img.resize((int(img.width * 2400 / img.height), 2400))
    img.save(dest, "JPEG", quality=92)
    x, y = focal if focal else _focal(img)
    return {"type": "photo", "src": f"job/{dest.name}", "x": round(x, 1), "y": round(y, 1), "w": img.width, "h": img.height}


def _clip(src: Path, dest: Path, seconds: float) -> dict:
    """Potong & kompres klip stok: panjang secukupnya, tinggi maks 1920, H.264 (mudah dibaca Chrome)."""
    vf = "scale='if(gt(a,9/16),-2,1080)':'if(gt(a,9/16),1920,-2)',fps=30,format=yuv420p"
    subprocess.run([_ffmpeg(), "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", str(src), "-t", f"{seconds + 1.5:.2f}",
                    "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-movflags", "+faststart", str(dest)],
                   check=True, timeout=300)
    return {"type": "clip", "src": f"job/{dest.name}"}


def _crest(url: str | None, job: Path, cache: dict) -> str | None:
    if not url:
        return None
    if url in cache:
        return cache[url]
    try:
        import requests
        r = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        name = f"crest_{len(cache)}.png"
        (job / name).write_bytes(r.content)
        cache[url] = f"job/{name}"
    except Exception as e:
        print(f"[reza] logo klub gagal: {e}")
        cache[url] = None
    return cache[url]


def _team(t: dict, job: Path, cache: dict) -> dict:
    return {"short": t.get("short", ""), "name": t.get("name", ""), "score": t.get("score"), "crest": _crest(t.get("crest"), job, cache)}


def _card(spec, match: dict | None, job: Path, cache: dict, cfg: dict | None = None) -> dict | None:
    """spec: dict adegan dari naskah (punya "kartu") atau string jenis kartu."""
    if not spec:
        return None
    a = spec if isinstance(spec, dict) else {"kartu": spec}
    kind = a.get("kartu")
    if kind == "skor" and match and match.get("last"):
        L = match["last"]
        return {"type": "skor", "label": "FULL-TIME", "info": f"PREMIER LEAGUE · GW{L.get('gw') or ''}".strip(" ·"),
                "home": _team(L["home"], job, cache), "away": _team(L["away"], job, cache)}
    if kind == "form" and match and match.get("form"):
        return {"type": "form", "title": f"{len(match['form'])} LAGA TERAKHIR",
                "rows": [{"home": _team(r["home"], job, cache), "away": _team(r["away"], job, cache), "res": r["res"]}
                         for r in match["form"]]}
    if kind == "pemain" and cfg:
        from office.agents.match_data import player_card
        try:
            pc = player_card(cfg, a.get("foto") or "")
        except Exception as e:
            print(f"[reza] data pemain gagal: {e}")
            pc = None
        if pc:
            photo = None
            if pc.get("photo_code"):
                try:
                    import base64
                    from office.cover_ai import player_photo
                    uri = player_photo(pc["photo_code"])
                    if uri:
                        name = f"pemain_{pc['photo_code']}.png"
                        (job / name).write_bytes(base64.b64decode(uri.split(",", 1)[1]))
                        photo = f"job/{name}"
                except Exception as e:
                    print(f"[reza] foto pemain kartu gagal: {e}")
            return {"type": "pemain", "name": pc["name"], "pos": pc["pos"], "stats": pc["stats"], "photo": photo,
                    "team": {**pc["team"], "crest": _crest(pc["team"]["crest"], job, cache)}}
        return None
    if kind == "kutipan" and a.get("kutipan"):
        return {"type": "kutipan", "text": str(a["kutipan"]).strip().strip('"“”')[:220], "who": str(a.get("kutipan_oleh") or "")[:40]}
    if kind == "transfer":
        try:
            stv = max(0, min(3, int(a.get("status_transfer", 0))))
        except Exception:
            stv = 0
        return {"type": "transfer", "name": (a.get("foto") or a.get("teks") or "")[:30], "status": stv,
                "from": str(a.get("dari") or "")[:24], "to": str(a.get("ke") or "")[:24]}
    if kind == "angka" and a.get("angka"):
        return {"type": "angka", "value": str(a["angka"]).upper()[:14], "label": str(a.get("angka_label") or "")[:28]}
    return None


def render_remotion(plan: list, segs: list, audio: Path | None, music: Path | None, rc: dict, cfg: dict, out_dir: Path,
                    cards: list | None = None, match: dict | None = None, headline: str | None = None,
                    gaya: str | None = None, poll: dict | None = None) -> dict | None:
    if not (RDIR / "package.json").exists():
        print("[reza] folder reels-remotion/ tidak ada → mesin cadangan")
        return None
    if not (RDIR / "node_modules").exists():
        subprocess.run(["npm", "ci", "--no-audit", "--no-fund"], cwd=RDIR, check=True, timeout=900)

    job = RDIR / "public" / "job"
    shutil.rmtree(job, ignore_errors=True)
    job.mkdir(parents=True)

    scenes, faces, crests = [], {}, {}
    for i, (kind, m, title, seg, _seed) in enumerate(plan):
        media = {"type": "design"}
        if m and m.get("type") in ("photo", "cutout") and m.get("img") is not None:
            key = id(m.get("img"))
            if key not in faces:
                faces[key] = _cutout(m["img"], job / f"m{i}") if m["type"] == "cutout" else \
                    _photo(m["img"], job / f"m{i}.jpg", m.get("focal"))
            media = dict(faces[key])
            alt = m.get("alt")
            if alt and alt.get("type") == "clip" and alt.get("path"):  # klip video stok bergantian dengan foto
                try:
                    media["alt"] = _clip(Path(alt["path"]), job / f"c{i}b.mp4", seg["dur"])
                except Exception as e:
                    print(f"[reza] klip pendamping {i} gagal: {e}")
            elif alt and alt.get("img") is not None:  # foto kedua untuk adegan yang sama
                ak = id(alt["img"])
                if ak not in faces:
                    faces[ak] = _photo(alt["img"], job / f"m{i}b.jpg", alt.get("focal"))
                media["alt"] = faces[ak]
        elif m and m.get("type") == "clip" and m.get("path"):
            try:
                media = _clip(Path(m["path"]), job / f"c{i}.mp4", seg["dur"])
            except Exception as e:
                print(f"[reza] klip {i} gagal diproses: {e}")
        scenes.append({"kind": kind, "title": title or "", "startMs": round(seg["start"] * 1000), "durMs": round(seg["dur"] * 1000),
                       "media": media, "credit": (m or {}).get("credit", "") if media["type"] != "design" else "",
                       "n": i if kind == "body" else None,
                       "card": _card(cards[i] if cards and i < len(cards) else None, match, job, crests, cfg)})

    captions = []
    for seg in segs:
        ws = seg["words"]
        for k, (a, b, w) in enumerate(ws):
            captions.append({"text": (" " if captions else "") + str(w), "startMs": round(a * 1000), "endMs": round(b * 1000),
                             "timestampMs": round((a + b) * 500), "confidence": 1,
                             **({"pageBreakAfter": True} if k == len(ws) - 1 else {})})

    if audio:
        shutil.copy(audio, job / "narasi.m4a")
    if music:
        shutil.copy(music, job / f"musik{Path(music).suffix}")
    total_ms = round(sum(s["dur"] for s in segs) * 1000)
    # pengaman: video minimal sepanjang narasi asli + 0,6 dtk (adegan terakhir diperpanjang)
    if audio:
        try:
            from office.agents.reels import _duration
            real = round(_duration(Path(audio)) * 1000) + 600
            if real > total_ms and scenes:
                scenes[-1]["durMs"] += real - total_ms
                print(f"[reza] video diperpanjang {real - total_ms} ms agar narasi tidak terpotong")
                total_ms = real
        except Exception as e:
            print(f"[reza] cek durasi narasi gagal: {e}")
    # chip kosong = label pembuka mengikuti gaya video
    props = {"handle": cfg["brand"]["handle"], "chip": "", "scenes": scenes,
             "headline": (headline or "").strip()[:40], "gaya": gaya or "berita", "poll": poll,
             "captions": captions, "audio": "job/narasi.m4a" if audio else None,
             "music": f"job/musik{Path(music).suffix}" if music else None,
             "musicVolume": float(rc.get("musik_volume", 0.12)), "totalMs": total_ms}
    for sc in scenes:  # ringkasan adegan di log (untuk pengecekan)
        md = sc["media"]
        print(f"[reza] props {sc['kind']:4} {sc['startMs']:>6}+{sc['durMs']:<5} media={md.get('type')}:{md.get('src')} "
              f"alt={(md.get('alt') or {}).get('src')} kartu={(sc.get('card') or {}).get('type')} file_ada="
              f"{(RDIR / 'public' / md['src']).exists() if md.get('src') else '-'}")
    # pengaman: tanpa daftar adegan Remotion akan memakai adegan contoh → hentikan, jangan kirim video yang salah
    if not props.get("scenes") or not props.get("captions"):
        raise RuntimeError("props video tidak lengkap (adegan/teks kosong)")
    pfile = job / "props.json"
    pfile.write_text(json.dumps(props, ensure_ascii=False))

    out_dir.mkdir(parents=True, exist_ok=True)
    video, thumb = out_dir / "reels.mp4", out_dir / "sampul.jpg"
    extra = []
    if os.getenv("REMOTION_BROWSER"):
        extra = [f"--browser-executable={os.environ['REMOTION_BROWSER']}"]
    base = ["npx", "remotion"]
    common = ["src/index.ts", "UnitedGoReel"]
    r = subprocess.run(base + ["render"] + common + [str(video), f"--props={pfile}", "--codec=h264", "--crf=18",
                                                      "--audio-codec=aac", "--audio-bitrate=192k", "--log=error"] + extra,
                       cwd=RDIR, capture_output=True, text=True, timeout=1800)
    if r.returncode != 0 or not video.exists():
        raise RuntimeError((r.stderr or r.stdout)[-500:])
    thumb_frame = min(int(total_ms / 1000 * FPS) - 1, 20)
    subprocess.run(base + ["still"] + common + [str(thumb), f"--props={pfile}", f"--frame={thumb_frame}",
                                                "--image-format=jpeg", "--log=error"] + extra,
                   cwd=RDIR, capture_output=True, text=True, timeout=300)
    if not thumb.exists():  # cadangan: ambil frame dari video
        subprocess.run([_ffmpeg(), "-y", "-loglevel", "error", "-ss", "0.7", "-i", str(video), "-frames:v", "1", str(thumb)])
    try:
        (ROOT / "output" / "covers").mkdir(parents=True, exist_ok=True)
        shutil.copy(pfile, ROOT / "output" / "covers" / "reels_props.json")
    except Exception:
        pass
    # lembar pratinjau 8 bingkai (untuk Markas & pengecekan) → output/covers/reels_preview.jpg
    try:
        prev = ROOT / "output" / "covers" / "reels_preview.jpg"
        prev.parent.mkdir(parents=True, exist_ok=True)
        print(f"[reza] pratinjau dari {video} ({video.stat().st_size // 1024} KB)")
        fps_s = max(0.2, 8 / max(1.0, total_ms / 1000))
        subprocess.run([_ffmpeg(), "-y", "-loglevel", "error", "-i", str(video), "-vf",
                        f"fps={fps_s:.3f},scale=270:480,tile=8x1", "-frames:v", "1", str(prev)], timeout=120)
    except Exception as e:
        print(f"[reza] pratinjau gagal: {e}")
    shutil.rmtree(job, ignore_errors=True)
    secs = total_ms / 1000
    print(f"[reza] Remotion selesai: {secs:.1f} dtk → {video}")
    return {"video": video, "thumb": thumb, "seconds": secs, "thumb_ms": int(min(700, secs * 1000 / 2))}
