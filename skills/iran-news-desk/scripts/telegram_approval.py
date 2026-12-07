#!/usr/bin/env python3
"""Approve posts from your phone. Sends each ready post to a private Telegram chat
with ✅ / ❌ buttons. Only the user ids you list can approve.

    python3 telegram_approval.py send <id>       # send one post for review
    python3 telegram_approval.py send --all      # every post with status «ready»
    python3 telegram_approval.py poll            # listen for button taps (keep running)
    python3 telegram_approval.py poll --publish-on-approve

Env:
  TELEGRAM_BOT_TOKEN         from @BotFather
  TELEGRAM_CHAT_ID           your private chat (or private group) with the bot
  TELEGRAM_ALLOWED_USER_IDS  comma separated numeric user ids allowed to approve

The button carries the first 16 hex chars of the content hash. If the post is
edited or re-rendered after it was sent, the old button no longer approves it."""
from __future__ import annotations

import argparse
import json
import mimetypes
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_DIR, POSTS_DIR, content_hash, env, reel_file, load_json, load_post, log_event, save_json, save_post, slide_files  # noqa: E402
from desk import approve, lint  # noqa: E402

OFFSET = DATA_DIR / "telegram_offset.json"


def tg(method: str, fields: dict | None = None, files: dict | None = None):
    url = f"https://api.telegram.org/bot{env('TELEGRAM_BOT_TOKEN')}/{method}"
    if files:
        boundary = uuid.uuid4().hex
        body = bytearray()
        for k, v in (fields or {}).items():
            body += f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for k, path in files.items():
            ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
            body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{Path(path).name}"\r\n'
                     f"Content-Type: {ctype}\r\n\r\n").encode() + Path(path).read_bytes() + b"\r\n"
        body += f"--{boundary}--\r\n".encode()
        req = urllib.request.Request(url, data=bytes(body), headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    else:
        req = urllib.request.Request(url, data=json.dumps(fields or {}).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        res = json.loads(r.read())
    if not res.get("ok"):
        raise RuntimeError(res)
    return res["result"]


def send(post_id: str) -> None:
    post = load_post(post_id)
    err, warn = lint(post)
    files = slide_files(post_id)
    if err or not files:
        print(f"skip {post_id}: " + ("; ".join(err) if err else "not rendered"))
        return
    if post["caption"] != load_post(post_id).get("caption"):
        save_post(post)  # lint rebuilt the caption; store it so the hash below matches what is posted
    chat = env("TELEGRAM_CHAT_ID")
    if post.get("format") == "reel":
        rf = reel_file(post_id)
        if not rf.exists():
            print(f"skip {post_id}: reel.mp4 not built")
            return
        if rf.stat().st_size > 49 * 1024 * 1024:
            print(f"skip {post_id}: video over Telegram's 50 MB bot limit, review it on the computer")
            return
        tg("sendVideo", {"chat_id": chat, "supports_streaming": "true"}, {"video": rf})
    for start in range(0, len(files), 10):  # Telegram albums hold 10
        batch = files[start:start + 10]
        media = [{"type": "photo", "media": f"attach://f{i}"} for i in range(len(batch))]
        tg("sendMediaGroup", {"chat_id": chat, "media": json.dumps(media)}, {f"f{i}": f for i, f in enumerate(batch)})
    h = content_hash(post_id)[:16]
    srcs = "\n".join(f"[{s.get('tier')}] {s.get('name')}: {s.get('url')}" for s in post.get("sources", []))
    text = (f"🗞 {post_id} · {post.get('category')} · {post.get('verification', {}).get('status')}\n\n"
            f"{post.get('caption', '')[:3000]}\n\n— منابع —\n{srcs}"
            + ("\n\n⚠️ " + "\n⚠️ ".join(warn) if warn else ""))
    kb = {"inline_keyboard": [[{"text": "✅ تأیید", "callback_data": f"ok|{post_id}|{h}"},
                               {"text": "❌ رد", "callback_data": f"no|{post_id}|{h}"}]]}
    tg("sendMessage", {"chat_id": chat, "text": text[:4096], "reply_markup": kb, "disable_web_page_preview": True})
    post.setdefault("telegram", {})["sent_hash"] = h
    log_event(post, "sent_for_review", channel="telegram", hash=h)
    save_post(post)
    print(f"sent {post_id}")


def poll(publish: bool) -> None:
    allowed = {int(x) for x in env("TELEGRAM_ALLOWED_USER_IDS").split(",") if x.strip()}
    chat = env("TELEGRAM_CHAT_ID")
    offset = load_json(OFFSET, 0) or 0
    print("listening for approvals... Ctrl+C to stop")
    while True:
        try:
            updates = tg("getUpdates", {"offset": offset, "timeout": 50, "allowed_updates": ["callback_query"]})
        except Exception as e:
            print("telegram error:", e, file=sys.stderr)
            time.sleep(10)
            continue
        for u in updates:
            offset = u["update_id"] + 1
            save_json(OFFSET, offset)
            cq = u.get("callback_query")
            if not cq:
                continue
            uid = cq["from"]["id"]
            if uid not in allowed:
                tg("answerCallbackQuery", {"callback_query_id": cq["id"], "text": "not allowed"})
                continue
            action, pid, h = (cq.get("data") or "||").split("|", 2)
            who = f"telegram:{cq['from'].get('username') or uid}"
            try:
                if action == "ok":
                    approve(pid, by=who, expected_hash=h)
                    msg = f"✅ {pid} تأیید شد"
                    if publish:
                        r = subprocess.run([sys.executable, str(Path(__file__).with_name("publish_instagram.py")), pid, "--publish"],
                                           capture_output=True, text=True)
                        msg += "\n" + (r.stdout.strip().splitlines() or [""])[-1] if r.returncode == 0 else f"\n⚠️ انتشار ناموفق:\n{r.stderr[-800:]}"
                else:
                    post = load_post(pid)
                    post["status"] = "rejected"
                    post.pop("approval", None)
                    log_event(post, "rejected", by=who)
                    save_post(post)
                    msg = f"❌ {pid} رد شد"
            except SystemExit as e:
                msg = f"⚠️ {pid}: {e}"
            tg("answerCallbackQuery", {"callback_query_id": cq["id"]})
            tg("sendMessage", {"chat_id": chat, "text": msg})


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("send"); s.add_argument("id", nargs="?"); s.add_argument("--all", action="store_true")
    p = sub.add_parser("poll"); p.add_argument("--publish-on-approve", action="store_true")
    a = ap.parse_args()
    if a.cmd == "send":
        if a.all:  # every ready post whose current version has not been sent yet
            ids = []
            for d in sorted(POSTS_DIR.iterdir()):
                post = load_json(d / "post.json", {}) or {}
                if post.get("status") == "ready" and post.get("telegram", {}).get("sent_hash") != content_hash(d.name)[:16]:
                    ids.append(d.name)
        else:
            ids = [a.id]
        for i in ids:
            if i:
                send(i)
    else:
        poll(a.publish_on_approve)
    return 0


if __name__ == "__main__":
    sys.exit(main())
