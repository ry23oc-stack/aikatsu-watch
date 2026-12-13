"""Issue フォームの本文（環境変数 ISSUE_BODY）から data/manual.json に1件追加する。"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from deadlines import JST, normalize  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "data"


def sections(body: str) -> dict[str, str]:
    out, key = {}, None
    for line in body.splitlines():
        m = re.match(r"^###\s+(.+)$", line)
        if m:
            key = m.group(1).strip()
            out[key] = ""
        elif key:
            out[key] += line + "\n"
    return {k: ("" if v.strip() == "_No response_" else v.strip()) for k, v in out.items()}


def parse_deadline(s: str, now: datetime) -> datetime | None:
    s = normalize(s).strip()
    if not s:
        return None
    m = re.search(r"(?:(20\d{2})[-/年.])?(\d{1,2})[-/月.](\d{1,2})日?(?:\D+(\d{1,2})[:時](\d{2})?)?", s)
    if not m:
        return None
    y = int(m.group(1)) if m.group(1) else now.year
    H = int(m.group(4)) if m.group(4) else 23
    M = int(m.group(5) or 0) if m.group(4) else 59
    dt = datetime(y, int(m.group(2)), int(m.group(3)), min(H, 23), M, tzinfo=JST)
    if not m.group(1) and dt < now:
        dt = dt.replace(year=y + 1)
    return dt


def main() -> None:
    body = os.environ.get("ISSUE_BODY", "")
    number = os.environ.get("ISSUE_NUMBER", "0")
    f = sections(body)
    now = datetime.now(JST)
    url = f.get("URL", "")
    if not re.match(r"^https?://", url):
        sys.exit("URLが正しくありません")
    item = {
        "id": f"manual-{number}",
        "url": url,
        "date": now.date().isoformat(),
        "category": f.get("種類") or "X",
        "title": f.get("タイトル") or url,
        "thumb": "",
        "source": "X（手動登録）" if "x.com" in url or "twitter.com" in url else "手動登録",
        "deadlines": [],
    }
    dl = parse_deadline(f.get("締切日時", ""), now)
    if f.get("締切日時") and dl is None:
        sys.exit(f"締切日時を読み取れませんでした: {f.get('締切日時')}")
    if dl:
        item["deadlines"].append({"kind": f.get("締切の種類") or "締切", "end": dl.isoformat(),
                                  "line": f"手動登録: {f.get('締切日時')}"})
    p = DATA / "manual.json"
    items = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    items = [i for i in items if i["id"] != item["id"]] + [item]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(items, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"登録しました: {item['title']} / 締切 {dl:%Y-%m-%d %H:%M}" if dl else f"登録しました: {item['title']}")


if __name__ == "__main__":
    main()
