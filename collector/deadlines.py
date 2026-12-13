"""本文テキストから締切・期間を抽出する。"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))

# (正規表現, 種別) 上から順に判定
LABELS = [
    (re.compile(r"予約(締切|締め切り|〆切|〆)|締切|締め切り|〆切|受付終了|販売終了"), "締切"),
    (re.compile(r"予約(期間|受付)|受注期間|受付期間|申込期間|申し込み期間|応募期間|抽選受付|先行"), "受付"),
    (re.compile(r"入金期間|支払期限|支払い期限|発券期間"), "入金"),
    (re.compile(r"販売期間|発売期間"), "販売"),
    (re.compile(r"開催期間|実施期間|開催日程|会期|上映期間|公開期間|期間"), "開催"),
]

DATE_RE = re.compile(
    r"(?:(?P<y>20\d{2})\s*[年/.\-]\s*)?(?P<m>\d{1,2})\s*[月/]\s*(?P<d>\d{1,2})\s*日?"
    r"(?:\s*[（(][^）)]{1,6}[）)])?"
    r"(?:\s*(?P<H>\d{1,2})\s*[:時]\s*(?P<M>\d{2})?)?"
)
UNTIL = re.compile(r"まで|迄|締切|〆")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    return text.replace("〜", "~").replace("～", "~")


def _to_dt(m: re.Match, fallback_year: int | None) -> tuple[datetime | None, bool]:
    y = int(m.group("y")) if m.group("y") else fallback_year
    mo, d = int(m.group("m")), int(m.group("d"))
    if not (1 <= mo <= 12 and 1 <= d <= 31) or y is None:
        return None, False
    H = int(m.group("H")) if m.group("H") else 23
    M = int(m.group("M")) if m.group("M") else (59 if not m.group("H") else 0)
    if H == 24:
        H, M = 23, 59
    try:
        return datetime(y, mo, d, min(H, 23), M, tzinfo=JST), bool(m.group("y"))
    except ValueError:
        return None, False


def extract(text: str, posted: datetime) -> list[dict]:
    """本文から [{kind, end(ISO), line}] を返す。end は期間の終わり（締切）。"""
    text = normalize(text)
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    results: list[dict] = []
    seen: set[str] = set()

    pending_kind: str | None = None
    for i, line in enumerate(lines):
        if len(line) > 220:
            line = line[:220]
        kind = None
        for rx, k in LABELS:
            if rx.search(line):
                kind = k
                break
        dates = list(DATE_RE.finditer(line))
        if not dates:
            # 「【受付期間】」だけの行 → 次の行に日付がある
            pending_kind = kind if kind and len(line) < 30 else None
            continue
        if kind is None and pending_kind:
            kind = pending_kind
        pending_kind = None

        has_until = bool(UNTIL.search(line[dates[-1].end():dates[-1].end() + 8]))
        if kind is None and not has_until:
            continue
        if kind is None:
            kind = "期限"

        # 期間の終わりを決める
        if len(dates) >= 2:
            end_m = dates[-1]
        elif has_until or kind == "締切":
            end_m = dates[0]
        else:
            # 「～2026年1月1日」のように開始のみ（終了未定）は除外。終了日だけ書かれた行は採用
            before = line[:dates[0].start()]
            if re.search(r"[~〜～]\s*$", before):
                end_m = dates[0]
            else:
                continue

        # 年の補完：行内の先行日付の年 → 投稿年
        year_hint = None
        for dm in dates:
            if dm.group("y"):
                year_hint = int(dm.group("y"))
        end, explicit = _to_dt(end_m, year_hint or posted.year)
        if end is None:
            continue
        if not explicit:
            start = None
            if len(dates) >= 2:
                start, _ = _to_dt(dates[0], year_hint or posted.year)
            # 年をまたぐ範囲 or 投稿日より大きく過去 → 翌年
            if (start and end < start) or end < posted - timedelta(days=60):
                end = end.replace(year=end.year + 1)

        key = f"{kind}|{end.isoformat()}"
        if key in seen:
            continue
        seen.add(key)
        results.append({"kind": kind, "end": end.isoformat(), "line": line[:160]})
    return results
