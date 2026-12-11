#!/usr/bin/env python3
"""Turn a rendered reel post (1080x1920 slides) into a vertical MP4 for Instagram Reels.

    python3 render.py <id>                       # format must be "reel"
    python3 make_reel.py <id>                    # -> posts/<id>/out/reel.mp4
    python3 make_reel.py <id> --music track.mp3  # music you hold the rights to

Each slide stays on screen long enough to read both languages (from its word count),
with a slow push-in and a short cross-fade. Needs ffmpeg.

Post fields used (optional):  "reel": {"music": "path.mp3", "music_volume": 0.6,
                                        "seconds": [4, 6, ...], "silent_ok": true,
                                        "cover_in_video": false}  # cover = thumbnail only"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_DIR, compose_caption, load_post, needs_ribbon, log_event, post_dir, reel_file, save_post, slide_files  # noqa: E402

FPS = 30
FADE = 0.6


def clip_seconds(path: Path, slide: dict) -> float:
    """Length of a video slide: its trim window, or the whole clip."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    full = float(r.stdout.strip() or 0)
    start = float(slide.get("start", 0))
    end = float(slide.get("end", full))
    return max(1.0, min(end, full) - start)


def read_seconds(slide: dict) -> float:
    """Time for a viewer to read the whole slide in one language, never cut short.

    A viewer reads either the Persian or the English, so the longer of the two counts:
    about 2.3 words/s plus 2.5 s to settle, at least 4.5 s, at most 30 s."""
    fa = en = 0
    for k, v in slide.items():
        if k in ("type", "photo", "source_url", "video", "status", "stamp", "photo_position", "background") \
                or not isinstance(v, (str, list)):
            continue
        n = len(re.findall(r"\S+", " ".join(map(str, v)) if isinstance(v, list) else v))
        if k.endswith("_en"):
            en += n
        else:
            fa += n
    for p in slide.get("people") or []:
        fa += len(str(p.get("name", "")).split()); en += len(str(p.get("name_en", "")).split())
    return max(4.5, min(30.0, 2.5 + max(fa, en) / 2.3))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("id")
    ap.add_argument("--music", help="audio file; overrides post.reel.music")
    a = ap.parse_args()

    ff = shutil.which("ffmpeg")
    if not ff:
        raise SystemExit("ffmpeg not found (macOS: brew install ffmpeg, Ubuntu: apt install ffmpeg)")
    post = load_post(a.id)
    if post.get("format") != "reel":
        raise SystemExit('post format is not "reel" (use: desk.py clone <id> --format reel)')
    if post.get("status") == "published":
        raise SystemExit("already published")
    files = slide_files(a.id)
    slides = post.get("slides") or []
    if not files or len(files) != len(slides):
        raise SystemExit("render the slides first: python3 render.py " + a.id)

    cfg = post.get("reel") or {}
    if cfg.get("cover_in_video") is False and slides[0].get("type") == "cover":
        # the cover is only the reel's thumbnail on Instagram (publish_instagram uses slide-01);
        # the video itself opens straight on the next slide, e.g. footage first
        files, slides = files[1:], slides[1:]
    clips = {}
    for i, s in enumerate(slides):
        if s.get("type") == "video":
            vp = (post_dir(a.id) / s["video"]).resolve()
            if not vp.exists():
                raise SystemExit(f"video not found: {vp}")
            clips[i] = vp
    secs = cfg.get("seconds") or [clip_seconds(clips[i], s) if i in clips else read_seconds(s)
                                  for i, s in enumerate(slides)]
    secs = [float(x) for x in secs][: len(files)]
    music = a.music or cfg.get("music")
    if not music and cfg.get("music") is not False:
        # the page's own track (music/reel.*) under the text cards of every reel; Javidnam reels
        # fall back to music/javidnam.* if no reel track is installed
        mdir = DATA_DIR / "music"
        found = sorted(mdir.glob("reel.*")) if mdir.is_dir() else []
        if not found and needs_ribbon(post) and mdir.is_dir():
            found = sorted(mdir.glob("javidnam.*"))
        music = str(found[0]) if found else None
    if music:
        music = str((post_dir(a.id) / music).resolve()) if not Path(music).is_absolute() else music
        if not Path(music).exists():
            raise SystemExit(f"music file not found: {music}")

    cmd = [ff, "-v", "error", "-y"]
    for f, d in zip(files, secs):
        cmd += ["-loop", "1", "-t", f"{d + FADE:.2f}", "-i", str(f)]
    n = len(files)
    clip_in = {}  # slide index -> ffmpeg input index of its clip
    for i, vp in clips.items():
        s = slides[i]
        clip_in[i] = n + len(clip_in)
        cmd += ["-ss", str(float(s.get("start", 0))), "-t", f"{secs[i] + FADE:.2f}", "-i", str(vp)]
    music_in = n + len(clip_in)
    if music:
        cmd += ["-stream_loop", "-1", "-i", music]  # loops if the track is shorter than the reel

    parts = []
    for i, d in enumerate(secs):
        frames = int((d + FADE) * FPS)
        if i in clip_in:
            # the news clip fills the frame (a blurred copy behind it), the rendered overlay goes on top
            c = clip_in[i]
            # "background": "dark" puts the clip on the page's dark colour instead of a blurred copy
            # (for subtitled 16:9 masters, whose own background is already dark)
            bgf = (f"[c{i}a]drawbox=c=0x080a10:t=fill,scale=1080:1920,setsar=1[bg{i}];" if s.get("background") == "dark" else
                   f"[c{i}a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=30:2,eq=brightness=-0.15[bg{i}];")
            parts.append(f"[{c}:v]fps={FPS},split[c{i}a][c{i}b];" + bgf +
                         f"[c{i}b]scale=1080:1920:force_original_aspect_ratio=decrease[fg{i}];"
                         f"[bg{i}][fg{i}]overlay=(W-w)/2:(H-h)/2[cv{i}];"
                         f"[{i}:v]format=rgba[ov{i}];[cv{i}][ov{i}]overlay=0:0,trim=duration={d + FADE:.2f},"
                         f"setsar=1,format=yuv420p[v{i}]")
            continue
        # upscale first so the slow push-in is smooth, then back to 1080x1920
        parts.append(f"[{i}:v]scale=2160:3840,zoompan=z='min(zoom+0.00035,1.04)':x='iw/2-(iw/zoom/2)':"
                     f"y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps={FPS},setsar=1,format=yuv420p[v{i}]")
    last, offset = "v0", 0.0
    for i in range(1, len(secs)):
        offset += secs[i - 1]
        # hard cut to and from footage, so no slide text ever blends over the clip
        dur = 1 / FPS if (i in clip_in or i - 1 in clip_in) else FADE
        parts.append(f"[{last}][v{i}]xfade=transition=fade:duration={dur:.3f}:offset={offset:.2f}[x{i}]")
        last = f"x{i}"
    total = sum(secs) + FADE
    parts.append(f"[{last}]fade=t=in:st=0:d=0.4,fade=t=out:st={total - 0.6:.2f}:d=0.6[vout]")
    maps = ["-map", "[vout]"]
    # audio: each clip's own sound at its place in the reel (unless "mute": true), plus optional music
    alabels, clip_audio = [], []
    for i, c in clip_in.items():
        if slides[i].get("mute"):
            continue
        has_audio = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                                    "-of", "csv=p=0", str(clips[i])], capture_output=True, text=True).stdout.strip()
        if not has_audio:
            continue
        clip_audio.append(i)
        at = sum(secs[:i])
        vol = float(slides[i].get("volume", 1.0))
        parts.append(f"[{c}:a]aresample=48000,volume={vol},afade=t=in:d=0.3,afade=t=out:st={max(secs[i] - 0.3, 0):.2f}:d=0.6,"
                     f"atrim=0:{secs[i] + FADE:.2f},adelay={int(at * 1000)}|{int(at * 1000)}[ca{i}]")
        alabels.append(f"[ca{i}]")
    if music:
        # the music plays only under the page's own text cards: during footage it fades out
        # completely (music_duck 0) and the clip's own sound, if any, carries that part
        vol = float(cfg.get("music_volume", 0.6))
        duck = float(cfg.get("music_duck", 0.0))
        ramp = 0.5
        windows = [(sum(secs[:i]), sum(secs[:i]) + secs[i]) for i in sorted(clip_in)]
        gain = "*".join(f"(1-{1 - duck:.3f}*clip((t-{a0 - ramp:.2f})/{ramp},0,1)*clip(({a1 + ramp:.2f}-t)/{ramp},0,1))"
                        for a0, a1 in windows) or "1"
        parts.append(f"[{music_in}:a]aresample=48000,atrim=0:{total:.2f},volume={vol},volume='{gain}':eval=frame,"
                     f"afade=t=in:d=1,afade=t=out:st={total - 2:.2f}:d=2[mus]")
        alabels.append("[mus]")
    if alabels:
        if len(alabels) == 1:
            parts.append(f"{alabels[0]}apad,atrim=0:{total:.2f}[aout]")
        else:
            parts.append(f"{''.join(alabels)}amix=inputs={len(alabels)}:normalize=0,apad,atrim=0:{total:.2f}[aout]")
        maps += ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    out = reel_file(a.id)
    tmp = out.with_name("reel.tmp.mp4")  # partial files must never look like a finished reel
    cmd += ["-filter_complex", ";".join(parts), *maps, "-c:v", "libx264", "-profile:v", "high",
            "-preset", "medium", "-crf", "19", "-r", str(FPS), "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", "-t", f"{total:.2f}", str(tmp)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not tmp.exists():
        raise SystemExit("ffmpeg failed:\n" + r.stderr[-2000:])
    tmp.replace(out)

    post["caption"] = compose_caption(post)
    post["status"] = "ready"
    post.pop("approval", None)  # a new video voids any earlier approval
    log_event(post, "reel_built", seconds=round(total, 1), music=bool(music))
    save_post(post)
    print(f"{out}  ({total:.1f}s{', music: ' + Path(music).name if music else ''}{', clip sound' if clip_audio else ''})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
