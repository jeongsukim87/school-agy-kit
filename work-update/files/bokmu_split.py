#!/usr/bin/env python3
"""복무 신청 날짜를 «이어지는 근무일» 끼리 묶어 몇 건으로 나눌지 계산한다 (읽기 전용, 나이스 안 건드림).

나이스 «일반복» 은 시작~끝 날짜를 통째로 한 건으로 올린다. 그래서 중간에 시험일처럼 빠지는 날이 있으면
그 날을 기준으로 끊어 여러 건으로 올려야 한다. 토·일은 늘 뺀다.

  사용법:  python bokmu_split.py 2026-11-09 2026-11-12 --except "11/10"
  출력:    사람이 읽는 줄 + 마지막 줄 RESULT_JSON=[{"date": "2026-11-09", "end": "2026-11-09"}, ...]

빼는날은 «11/10» · «2026-11-10» · «10»(시작날짜와 같은 달) 을 쉼표·띄어쓰기로 여러 개 적을 수 있고,
«11/16~11/18» · «11/16~18» 처럼 «~» 로 기간도 적는다.
"""
import argparse
import json
import re
import sys
from datetime import date, timedelta

WD = "월화수목금토일"


def parse_day(text: str, base: date) -> date:
    t = text.strip().replace(".", "/").replace("-", "/").rstrip("/")
    parts = [p for p in t.split("/") if p]
    if len(parts) == 3:
        y, m, d = map(int, parts)
    elif len(parts) == 2:
        y, (m, d) = base.year, map(int, parts)
        # 12월에 시작해 1월까지 이어질 때 «1/1» 은 다음 해다. 몇 달 뒤까지만 그렇게 본다 (시작 며칠 전을 적은 것은 올해)
        if (m, d) < (base.month, base.day) and (date(y + 1, m, 1) - base).days <= 180:
            y += 1
    elif len(parts) == 1:
        y, m, d = base.year, base.month, int(parts[0])
    else:
        raise ValueError(f"날짜를 못 읽었습니다: {text!r}")
    return date(y, m, d)


def parse_skip(text: str, base: date) -> set[date]:
    """빼는날 글자 → 날짜 모음. 쉼표·띄어쓰기로 여러 개, «~» 로 기간 (예: 11/10, 11/16~11/18, 11/20~21)."""
    out = set()
    text = re.sub(r"\s*~\s*", "~", text)               # «11/16 ~ 11/18» 도 한 덩어리로
    for tok in re.split(r"[,\s]+", text):
        if not tok.strip():
            continue
        if "~" in tok:
            a, b = tok.split("~", 1)
            s = parse_day(a, base)
            e = parse_day(b, s)                         # «~21» 은 앞 날짜와 같은 달
            if e < s:
                raise ValueError(f"빼는날 기간이 거꾸로입니다: {tok!r}")
            out |= {s + timedelta(days=i) for i in range((e - s).days + 1)}
        else:
            out.add(parse_day(tok, base))
    return out


def split_runs(start: date, end: date, skip: set[date]) -> list[tuple[date, date]]:
    runs, cur = [], None
    d = start
    while d <= end:
        if d.weekday() >= 5 or d in skip:
            if cur:
                runs.append(cur)
                cur = None
        else:
            cur = (cur[0], d) if cur else (d, d)
        d += timedelta(days=1)
    if cur:
        runs.append(cur)
    return runs


def label(d: date) -> str:
    return f"{d.month}/{d.day}({WD[d.weekday()]})"


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="복무 날짜를 이어지는 근무일끼리 나눈다")
    ap.add_argument("start", help="시작날짜 YYYY-MM-DD")
    ap.add_argument("end", nargs="?", default=None, help="끝날짜 (하루면 생략)")
    ap.add_argument("--except", dest="skip", default="", help="빼는날, 쉼표로 (예: 11/10, 11/13)")
    a = ap.parse_args()

    start = date.fromisoformat(a.start)
    end = date.fromisoformat(a.end) if a.end else start
    if end < start:
        sys.exit(f"❌  끝날짜({end})가 시작날짜({start})보다 앞입니다.")
    try:
        skip = parse_skip(a.skip, start)
    except ValueError as e:
        sys.exit(f"❌  {e}")
    outside = sorted(d for d in skip if not start <= d <= end)
    if outside:
        print("⚠️  기간 밖이라 무시한 빼는날: " + ", ".join(label(d) for d in outside))

    runs = split_runs(start, end, skip)
    weekend = [start + timedelta(days=i) for i in range((end - start).days + 1)
               if (start + timedelta(days=i)).weekday() >= 5]
    if weekend:
        print("ℹ️  토·일은 뺐습니다: " + ", ".join(label(d) for d in weekend))
    if not runs:
        sys.exit("❌  올릴 근무일이 없습니다 (전부 주말이거나 빼는날).")
    print(f"📋  {len(runs)}건으로 올립니다")
    for i, (s, e) in enumerate(runs, 1):
        n = (e - s).days + 1
        print(f"   {i}. {label(s)}" + ("" if s == e else f" ~ {label(e)}") + f"  ({n}일{', 일반복' if n > 1 else ''})")
    print("RESULT_JSON=" + json.dumps([{"date": s.isoformat(), "end": e.isoformat()} for s, e in runs]))


if __name__ == "__main__":
    main()
