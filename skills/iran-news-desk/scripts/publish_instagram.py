#!/usr/bin/env python3
"""Publish an APPROVED post through the Instagram Graph API. Dry run by default.

    python3 publish_instagram.py <id>             # dry run: checks approval, prints the plan
    python3 publish_instagram.py <id> --publish   # actually posts

Needs (see README «انتشار»):
  IG_USER_ID        Instagram professional account id
  IG_ACCESS_TOKEN   long-lived token with instagram_business_content_publish (or instagram_content_publish)
  IMAGE_BASE_URL    public HTTPS folder where posts/<id>/out/*.png (and reel.mp4) are reachable, e.g.
                    https://media.example.org/desk  ->  <base>/<id>/slide-01.png
                    Instagram fetches images by URL; it does not accept uploads.
  GRAPH_HOST        graph.instagram.com (Instagram Login, default) or graph.facebook.com (Facebook Login)
  GRAPH_VERSION     default v23.0

Run each --publish once. If it fails midway or times out, do NOT run it again blindly:
check the account first, because a second run can post twice."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import content_hash, env, reel_file, load_post, log_event, now_iso, post_dir, save_json, save_post, slide_files  # noqa: E402


def api(method: str, path: str, **params):
    host = os.environ.get("GRAPH_HOST", "graph.instagram.com")
    ver = os.environ.get("GRAPH_VERSION", "v23.0")
    params["access_token"] = env("IG_ACCESS_TOKEN")
    data = urllib.parse.urlencode(params).encode()
    url = f"https://{host}/{ver}/{path}"
    if method == "GET":
        req = urllib.request.Request(url + "?" + data.decode())
    else:
        req = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        raise SystemExit(f"Graph API {e.code} on {path}: {body[:800]}")


def wait_ready(container_id: str, tries: int = 30):  # videos need more: pass tries=120
    for _ in range(tries):
        st = api("GET", container_id, fields="status_code").get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise SystemExit(f"container {container_id} status {st}")
        time.sleep(4)
    raise SystemExit(f"container {container_id} not ready in time")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("id")
    ap.add_argument("--publish", action="store_true")
    a = ap.parse_args()

    post = load_post(a.id)
    record = post_dir(a.id) / "published.json"
    if record.exists() or post.get("status") == "published":
        raise SystemExit(f"already published, see {record}")
    if post.get("status") != "approved" or not post.get("approval"):
        raise SystemExit("not approved. A human must approve it (desk.py approve, or the Telegram bot).")
    h = content_hash(a.id)
    if h != post["approval"]["hash"]:
        raise SystemExit("content changed after approval (caption, slides or images). Approval is void; review again.")

    files = slide_files(a.id)
    base = env("IMAGE_BASE_URL").rstrip("/")
    urls = [f"{base}/{a.id}/{f.name}" for f in files]
    caption = post["caption"]
    fmt = post.get("format", "carousel")
    if fmt == "carousel" and len(urls) == 1:
        fmt = "single"
    if fmt == "reel":
        if not reel_file(a.id).exists():
            raise SystemExit("reel.mp4 missing: run make_reel.py")
        urls = [f"{base}/{a.id}/reel.mp4", urls[0]]  # video, then cover image
    if fmt == "carousel" and len(urls) > 20:
        raise SystemExit("Instagram carousels take at most 20 items")

    print(f"post {a.id} · {fmt} · {len(urls)} image(s) · approved by {post['approval']['by']} at {post['approval']['at']}")
    for u in urls:
        print("  ", u)
    print("caption:", caption[:125].replace("\n", " "), "...")
    if not a.publish:
        print("\nDRY RUN. Check that every URL above opens in a browser, then rerun with --publish.")
        return 0

    for u in urls:  # Instagram will fail late and vaguely if an image is not public; fail early instead
        try:
            urllib.request.urlopen(urllib.request.Request(u, method="HEAD"), timeout=20)
        except Exception as e:
            raise SystemExit(f"image not reachable: {u} ({e})")

    ig = env("IG_USER_ID")
    if fmt == "reel":
        cid = api("POST", f"{ig}/media", media_type="REELS", video_url=urls[0], cover_url=urls[1],
                  caption=caption, share_to_feed="true")["id"]
        wait_ready(cid, tries=150)
    elif fmt == "story":
        if len(urls) != 1:
            raise SystemExit("one image per story post; split it into several posts")
        cid = api("POST", f"{ig}/media", image_url=urls[0], media_type="STORIES")["id"]
    elif fmt == "single":
        cid = api("POST", f"{ig}/media", image_url=urls[0], caption=caption)["id"]
    else:
        children = []
        for u in urls:
            c = api("POST", f"{ig}/media", image_url=u, is_carousel_item="true")["id"]
            wait_ready(c)
            children.append(c)
        cid = api("POST", f"{ig}/media", media_type="CAROUSEL", children=",".join(children), caption=caption)["id"]
    if fmt != "reel":
        wait_ready(cid)
    # From here on, a failure may still mean it was posted. Record before publishing.
    save_json(record, {"container": cid, "started": now_iso(), "state": "publishing"})
    media = api("POST", f"{ig}/media_publish", creation_id=cid)["id"]
    link = api("GET", media, fields="permalink").get("permalink")
    save_json(record, {"container": cid, "media_id": media, "permalink": link, "at": now_iso(), "state": "published"})
    post["status"] = "published"
    log_event(post, "published", media_id=media, permalink=link)
    save_post(post)
    print(f"published: {link}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
