"""オールアイカツ！公式ポータルのトピックスを収集し、締切を抽出して通知する。

使い方:
  python collector/collect.py            # 収集 + 通知
  python collector/collect.py --dry-run  # 通知を送らずに表示だけ
環境変数:
  NTFY_TOPIC   通知先の ntfy トピック名（未設定なら通知しない）
  NTFY_SERVER  既定 https://ntfy.sh
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from deadlines import JST, extract  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DOCS = ROOT / "docs"
BASE = "https://www.aikatsu.net/portal/topics/"
UA = "aikatsu-watch/1.0 (personal deadline reminder)"

LIST_PAGES = 3            # 1ページ12件
REFRESH_DAYS = 45         # 投稿からこの日数以内の記事は定期的に再取得
REFRESH_INTERVAL_H = 12   # 再取得の間隔
KEEP_DAYS = 400           # これより古い記事は一覧から外す
# 締切リマインドの段階（残り時間）
STAGES = [("7日前", timedelta(days=7)), ("3日前", timedelta(days=3)),
          ("前日", timedelta(days=1)), ("3時間前", timedelta(hours=3))]
# 通知対象の締切種別（「開催」は終了日の告知なので既定では通知しない）
NOTIFY_KINDS = {"締切", "受付", "入金", "販売", "期限"}


def now() -> datetime:
    return datetime.now(JST)


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


def strip_tags(s: str) -> str:
    s = re.sub(r"<(script|style)[\s\S]*?</\1>", "", s, flags=re.I)
    s = re.sub(r"<br\s*/?>|</p>|</li>|</div>|</h\d>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    return re.sub(r"[ \t　]+", " ", s)


LIST_ITEM = re.compile(
    r'<a href="topics\.php\?id=(?P<id>\d+)[^"]*">.*?topics-list-day">\D*(?P<date>\d{4}/\d{2}/\d{2})'
    r'.*?topics-category[^>]*>(?P<cat>[^<]+)<.*?<img src="(?P<img>[^"]*)".*?topics-list-text">(?P<title>.*?)</div>',
    re.S,
)


def parse_list(page: str) -> list[dict]:
    out = []
    for m in LIST_ITEM.finditer(page):
        img = m.group("img")
        out.append({
            "id": f"portal-{m.group('id')}",
            "num": int(m.group("id")),
            "url": f"{BASE}topics.php?id={m.group('id')}",
            "date": m.group("date").replace("/", "-"),
            "category": m.group("cat").strip(),
            "title": html.unescape(re.sub(r"\s+", " ", strip_tags(m.group("title")))).strip(),
            "thumb": img if img.startswith("http") else "",
        })
    return out


def parse_detail(page: str) -> tuple[str, list[str]]:
    m = re.search(r"<main[\s\S]*?</main>", page)
    body = m.group(0) if m else page
    links = re.findall(r'href="(https?://[^"]+)"', body)
    text = strip_tags(body)
    # ナビ部分とフッター注意書きを落とす
    text = text.split("その他", 1)[-1] if "キャンペーン" in text[:300] else text
    text = text.split("注意：内容および画像の転載", 1)[0]
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and ln.strip() != "BACK"]
    links = [u for u in dict.fromkeys(links) if "aikatsu.net/portal" not in u]
    return "\n".join(lines), links[:5]


def load(name: str, default):
    p = DATA / name
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return default


def save(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def notify(title: str, message: str, url: str, tags: list[str], priority: int, dry: bool) -> None:
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    print(f"[通知] {title} / {message.splitlines()[0] if message else ''}")
    if dry or not topic:
        return
    server = os.environ.get("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
    payload = {"topic": topic, "title": title, "message": message, "tags": tags,
               "priority": priority, "click": url}
    req = urllib.request.Request(server, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": UA})
    try:
        urllib.request.urlopen(req, timeout=20).read()
    except Exception as e:  # 通知失敗で収集を止めない
        print(f"  通知失敗: {e}", file=sys.stderr)


def fmt_remaining(delta: timedelta) -> str:
    h = int(delta.total_seconds() // 3600)
    return f"あと{h // 24}日{h % 24}時間" if h >= 24 else f"あと{h}時間"


def main() -> None:
    dry = "--dry-run" in sys.argv
    t = now()
    items: dict[str, dict] = {it["id"]: it for it in load("items.json", [])}
    state = load("state.json", {"notified": [], "initialized": False})
    notified = set(state.get("notified", []))
    first_run = not state.get("initialized")

    # 1) 一覧を取得
    found: list[dict] = []
    for p in range(LIST_PAGES):
        url = BASE + (f"?offset={p * 12}" if p else "")
        try:
            found += parse_list(fetch(url))
        except Exception as e:
            print(f"一覧取得失敗 {url}: {e}", file=sys.stderr)
        time.sleep(1)
    if not found and not items:
        sys.exit("一覧が取得できませんでした（サイト構造が変わった可能性）")

    new_ids = []
    for f in found:
        old = items.get(f["id"])
        if old is None:
            new_ids.append(f["id"])
            items[f["id"]] = {**f, "source": "公式サイト", "deadlines": [], "fetched": None}
        else:
            old.update({k: f[k] for k in ("title", "category", "date", "thumb")})

    # 2) 詳細を取得（新着 + 最近の記事を定期的に再取得）
    for it in items.values():
        if it.get("source") != "公式サイト":
            continue
        posted = datetime.fromisoformat(it["date"]).replace(tzinfo=JST)
        last = datetime.fromisoformat(it["fetched"]) if it.get("fetched") else None
        stale = last is None or (t - posted < timedelta(days=REFRESH_DAYS)
                                 and t - last > timedelta(hours=REFRESH_INTERVAL_H))
        if not stale:
            continue
        try:
            text, links = parse_detail(fetch(it["url"]))
        except Exception as e:
            print(f"詳細取得失敗 {it['url']}: {e}", file=sys.stderr)
            continue
        it["summary"] = text[:400]
        it["links"] = links
        it["deadlines"] = extract(text, posted)
        it["fetched"] = t.isoformat()
        time.sleep(1)

    # 3) 手動登録（X の投稿など）を合流
    for m in load("manual.json", []):
        m.setdefault("source", "手動登録")
        m.setdefault("category", "X")
        items[m["id"]] = m
        if f"new|{m['id']}" not in notified:
            new_ids.append(m["id"])

    # 古い記事を落とす
    cutoff = (t - timedelta(days=KEEP_DAYS)).date().isoformat()
    items = {k: v for k, v in items.items() if v.get("date", "9999") >= cutoff}

    # 4) 通知
    if first_run:
        print("初回実行: 既存記事は通知せず既読扱いにします")
    for iid in new_ids:
        it = items.get(iid)
        if not it or f"new|{iid}" in notified:
            continue
        notified.add(f"new|{iid}")
        if first_run:
            continue
        dl = [d for d in it.get("deadlines", []) if d["kind"] in NOTIFY_KINDS
              and datetime.fromisoformat(d["end"]) > t]
        msg = it["title"]
        if dl:
            d0 = min(dl, key=lambda d: d["end"])
            msg += f"\n{d0['kind']}: {datetime.fromisoformat(d0['end']):%m/%d %H:%M}"
        notify(f"【新着・{it.get('category', '')}】アイカツ！", msg, it["url"], ["sparkles"], 3, dry)

    for it in items.values():
        for d in it.get("deadlines", []):
            if d["kind"] not in NOTIFY_KINDS:
                continue
            end = datetime.fromisoformat(d["end"])
            remain = end - t
            if remain <= timedelta(0):
                continue
            due = [(name, td) for name, td in STAGES if remain <= td]
            if not due:
                continue
            keys = [f"dl|{it['id']}|{d['end']}|{name}" for name, _ in due]
            if all(k in notified for k in keys):
                continue
            notified.update(keys)  # 一番近い段階だけ送り、それより前の段階も送信済みにする
            name = due[-1][0]
            urgent = remain <= timedelta(days=1)
            notify(f"⏰ {d['kind']}{name}（{fmt_remaining(remain)}）",
                   f"{it['title']}\n{end:%m/%d}({'月火水木金土日'[end.weekday()]}) {end:%H:%M} まで\n{d['line']}",
                   it["url"], ["alarm_clock"], 5 if urgent else 4, dry)

    # 5) 保存
    out = sorted(items.values(), key=lambda x: (x.get("date", ""), x.get("num", 0)), reverse=True)
    save(DATA / "items.json", out)
    # 期限切れから60日以上経った通知キーは捨てる
    keep_after = (t - timedelta(days=60)).isoformat()
    pruned = [k for k in notified if not k.startswith("dl|") or k.split("|")[2] > keep_after]
    if not dry:
        save(DATA / "state.json", {"notified": sorted(pruned), "initialized": True,
                                   "updated": t.isoformat()})
    payload = {"updated": t.isoformat(), "items": out}
    save(DOCS / "items.json", payload)
    # index.html をダブルクリックで開いた場合（file://）でも読めるように JS 版も出力
    (DOCS / "items.js").write_text(
        "window.ITEMS_DATA = " + json.dumps(payload, ensure_ascii=False) + ";\n", encoding="utf-8")
    print(f"完了: {len(out)}件（新着 {len(new_ids)}件）")


if __name__ == "__main__":
    main()
