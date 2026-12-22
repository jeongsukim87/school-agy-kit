# -*- coding: utf-8 -*-
"""위젯 ↔ 구글 시트 «나이스·에듀파인 업무 신청» — 위젯으로 올린 복무·출장·품의를 시트에 적고, 시트의 품의를 읽어 온다.
(2026-11-08 시트 제목 «나이스 복무 신청» → 지금 이름, 탭 «신청» → «복무» 로 바꿈)

설정(teacher_config.json)에 두 값이 있어야 한다. 없으면 아무 일도 안 하고 «시트 설정 없음» 을 돌려준다.
  sheet_id     시트 ID
  sheet_token  스프레드시트 편집 권한이 있는 구글 열쇠 파일 위치 (값은 읽기만 하고 화면·파일에 옮기지 않는다)

탭 모양은 우리학교_메모.md «복무 신청 시트» 그대로:
  복무  A번호(수식) B시작날짜 C끝날짜 D빼는날1 E시작시각 F끝시각 G종류 H반복 I요일 J자녀 K사유 L상태 M메모 N~Q빼는날2~5
  출장  A번호(수식) B시작날짜 C끝날짜 D시작시각 E끝시각 F출장지 G출장목적 H여비 I상태 J메모
  품의  A항목 B값 (2틀 3용도 4목적 5관련 6제목 7예산 8과제카드 9공개여부 10결재선 11배송비 12붙임 13합계 14범위 15개요 16마지막결과)
  품목  A번호 B물품 C규격 D개수 E단가 F금액(수식) G링크
  지난 품의  E예산(산출내역 글자)
  품의대장  A기록일 B제목 C예산 D합계 E범위 F품의번호 G결과 H결재선
"""
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import teacher_config  # noqa: E402

SCOPE = ["https://www.googleapis.com/auth/spreadsheets"]


def _sheet():
    c = teacher_config.load_config()
    sid, tok = c.get("sheet_id"), c.get("sheet_token")
    if not sid or not tok or not Path(tok).exists():
        return None, None
    try:
        import truststore
        truststore.inject_into_ssl()           # 학교망 HTTPS 검사 — 윈도우 인증서 저장소를 믿는다
    except ImportError:
        pass
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    cred = Credentials.from_authorized_user_file(tok, SCOPE)   # 새로 받은 열쇠는 메모리에만 — 파일에 다시 쓰지 않는다
    return build("sheets", "v4", credentials=cred, cache_discovery=False).spreadsheets(), sid


def _col(c, n):
    return chr(ord(c) + n)


def _first_empty(S, sid, tab, col):
    """번호 칸(A)은 수식이라 늘 차 있다 → 날짜 칸(col)이 빈 첫 줄."""
    v = S.values().get(spreadsheetId=sid, range="'%s'!%s2:%s500" % (tab, col, col)).execute().get("values", [])
    for i, r in enumerate(v):
        if not r or not str(r[0]).strip():
            return i + 2
    return len(v) + 2


def _put(tab, first_col, values, key_col=None):
    S, sid = _sheet()
    if not S:
        return "시트 설정 없음"
    row = _first_empty(S, sid, tab, key_col or first_col)
    rng = "'%s'!%s%d:%s%d" % (tab, first_col, row, _col(first_col, len(values) - 1), row)
    S.values().update(spreadsheetId=sid, range=rng, valueInputOption="USER_ENTERED", body={"values": [values]}).execute()
    return "%s 탭 %d줄" % (tab, row)


def stamp():
    return "올림 %s (위젯)" % datetime.now().strftime("%m/%d %H:%M")


def record_bokmu(kind, d, end_d, skip, start, end, child, reason, status):
    """복무 탭 한 줄. 빼는날은 쉼표로 나눠 빼는날1 · 빼는날2~5 에 하루(또는 ~기간)씩."""
    parts = [p.strip() for p in re.split(r"\s*,\s*", skip or "") if p.strip()]
    parts = parts[:4] + ([", ".join(parts[4:])] if len(parts) > 4 else [])
    parts += [""] * (5 - len(parts))
    multi = bool(end_d and end_d != d)
    row = [d, end_d if multi else "", parts[0], start, end, kind, "일반복" if multi else "", "", child, reason, status, "",
           parts[1], parts[2], parts[3], parts[4]]
    return _put("복무", "B", row)


def record_trip(d, end_d, start, end, place, purpose, no_pay, status):
    row = [d, end_d if end_d and end_d != d else "", start, end, place, purpose, "미지급" if no_pay else "지급", status, ""]
    return _put("출장", "B", row)


def record_punui(title, budget, total, scope, num, result, line):
    row = [datetime.now().strftime("%Y-%m-%d"), title, budget, str(total), scope, ("'" + num) if num else "", result, line]
    r = _put("품의대장", "A", row)
    S, sid = _sheet()
    if S:
        S.values().update(spreadsheetId=sid, range="'품의'!B16", valueInputOption="RAW",
                          body={"values": [["%s %s %s" % (datetime.now().strftime("%m/%d"), num or "", result)]]}).execute()
    return r


def sheet_url(tab="품의"):
    """시트를 그 탭으로 여는 주소. 탭 번호(gid)를 못 읽으면 시트 첫 화면 주소."""
    sid = teacher_config.load_config().get("sheet_id")
    if not sid:
        return None
    base = "https://docs.google.com/spreadsheets/d/%s/edit" % sid
    try:
        S, _ = _sheet()
        for s in S.get(spreadsheetId=sid, fields="sheets.properties(title,sheetId)").execute()["sheets"]:
            if s["properties"]["title"] == tab:
                return base + "#gid=%d" % s["properties"]["sheetId"]
    except Exception:
        pass
    return base


def load_punui():
    """품의 탭 값 · 품목 줄 · 지난 품의 예산 글자 목록. 시트가 없으면 None."""
    S, sid = _sheet()
    if not S:
        return None
    got = S.values().batchGet(spreadsheetId=sid, ranges=["'품의'!A2:B16", "'품목'!B2:E30", "'지난 품의'!E2:E300"]).execute()["valueRanges"]
    form = {r[0]: (r[1] if len(r) > 1 else "") for r in got[0].get("values", []) if r}
    items = []
    for r in got[1].get("values", []):
        r = r + [""] * (4 - len(r))
        if r[0].strip():
            items.append({"내용": r[0].strip(), "규격": r[1].strip(), "수량": r[2].replace(",", "").strip(),
                          "단가": r[3].replace(",", "").strip()})
    budgets = []
    for r in got[2].get("values", []):
        b = re.sub(r"\s*외 \d+줄$", "", (r[0] if r else "")).strip()
        if b and b not in budgets:
            budgets.append(b)
    return {"form": form, "items": items, "budgets": budgets}
