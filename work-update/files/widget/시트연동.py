# -*- coding: utf-8 -*-
"""위젯 ↔ 구글 시트 «나이스·에듀파인 업무 신청» — 위젯으로 올린 복무·출장·품의를 시트에 적고, 시트의 품의를 읽어 온다.
(2026-11-08 시트 제목 «나이스 복무 신청» → 지금 이름, 탭 «신청» → «복무» 로 바꿈)

명령으로도 부른다 (업무 폴더에서 .venv 파이썬으로):
  시트연동.py 만들기 [--연습]            새 시트를 만들고 설정에 연결 (이미 연결돼 있으면 새로 안 만든다. --연습 은 설정을 안 바꾼다)
  시트연동.py 읽기 출장 2 4              그 번호 줄만 (번호를 빼면 상태가 빈 줄 전부). 탭은 복무 · 출장
  시트연동.py 상태 출장 2 2027-01-04 "올림 01/04"   시작날짜가 그대로일 때만 상태 칸에 적는다
  시트연동.py 열기 [탭]                  브라우저로 연다      (읽기·상태·열기 뒤에 --시트 <ID> 를 붙이면 그 시트로)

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
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import teacher_config  # noqa: E402

SCOPE = ["https://www.googleapis.com/auth/spreadsheets"]


OTHER_SHEET = None        # --시트 로 준 연습용 시트


def _find_token():
    """시트 편집 권한이 있는 구글 열쇠 파일 — 설정에 적힌 것, 없으면 연수에서 만든 구글 도구 폴더의 것."""
    tok = teacher_config.load_config().get("sheet_token")
    for f in ([Path(tok)] if tok else []) + [Path.home() / d / "google-mcp" / "token.json" for d in ("agy-mcp", "claude-mcp")]:
        try:
            if SCOPE[0] in (json.loads(f.read_text(encoding="utf-8")).get("scopes") or []):
                return str(f)
        except (OSError, ValueError):
            pass
    return None


def _sheet():
    c = teacher_config.load_config()
    sid, tok = OTHER_SHEET or c.get("sheet_id"), c.get("sheet_token") or _find_token()
    if not sid or not tok or not Path(tok).exists():
        return None, None
    return _open(tok), sid


def _open(tok):
    try:
        import truststore
        truststore.inject_into_ssl()           # 학교망 HTTPS 검사 — 윈도우 인증서 저장소를 믿는다
    except ImportError:
        pass
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    cred = Credentials.from_authorized_user_file(tok, SCOPE)   # 새로 받은 열쇠는 메모리에만 — 파일에 다시 쓰지 않는다
    return build("sheets", "v4", credentials=cred, cache_discovery=False).spreadsheets()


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
    sid = OTHER_SHEET or teacher_config.load_config().get("sheet_id")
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


# ── 새 시트 만들기 ──
TITLE = "나이스·에듀파인 업무 신청"
TABS = {
    "복무": ["번호", "시작날짜", "끝날짜", "빼는날1", "시작시각", "끝시각", "종류", "반복", "요일", "자녀", "사유", "상태", "메모",
             "빼는날2", "빼는날3", "빼는날4", "빼는날5"],
    "출장": ["번호", "시작날짜", "끝날짜", "시작시각", "끝시각", "출장지", "출장목적", "여비", "상태", "메모"],
    "품의": ["항목", "값", "설명"],
    "품목": ["번호", "물품", "규격", "개수", "단가", "금액", "링크", "읽은 가격", "메모"],
    "지난 품의": ["품의번호", "제목", "틀", "세부사업", "예산(산출내역 글자)", "과제카드", "결재선", "품목 요약", "금액", "개요 첫 줄"],
    "품의대장": ["기록일", "제목", "예산", "합계", "범위", "품의번호", "결과", "결재선"],
    "쓰는법": ["칸", "쓰는 법"],
}
TEXT_COLS = {"복무": "BCDEFNOPQ", "출장": "BCDE", "품의대장": "F", "지난 품의": "A"}      # 날짜·시각이 숫자로 바뀌지 않게
NUM_COLS = {"품목": "EFH", "지난 품의": "I", "품의대장": "D"}
LISTS = {("복무", "G"): ["육아시간", "조퇴", "외출", "지각", "병조퇴", "병외출", "병지각"], ("복무", "H"): ["일반복", "요일반복"],
         ("출장", "H"): ["미지급", "지급"]}
PUNUI = [("틀", "목록에서 고릅니다"), ("용도", "무엇에 쓰는지"), ("목적", "왜 필요한지"), ("관련", "관련 계획이나 공문"), ("제목", "품의 제목"),
         ("예산", "예산 산출내역에 있는 글자"), ("과제카드", "과제카드 이름"), ("공개여부", "공개 또는 비공개"), ("결재선", "나의결재선 이름"),
         ("배송비", "무료 · 포함 · 따로"), ("붙임", "붙임 파일 이름"), ("합계", "품목 탭 금액의 합 (자동)"), ("올리기 범위", "저장까지 또는 결재요청까지"),
         ("개요 미리보기", "비워 두면 위젯이 만들어 줍니다"), ("마지막 결과", "위젯이 적는 칸입니다")]
PUNUI_LISTS = {2: ["AI교실 소모품", "물품·교구·재료 구입", "협의회비·학생 식비", "구독료·라이선스", "급식 식재료"], 9: ["공개", "비공개"], 11: ["무료", "포함", "따로"]}
HELP = [("날짜", "2027-01-04 처럼 적습니다. 하루짜리면 끝날짜는 비웁니다"), ("시각", "14:00 처럼 적습니다"),
        ("번호", "저절로 매겨집니다. «출장 시트 2번 올려 줘»의 번호입니다"), ("상태", "비워 두세요. 올리고 나면 «올림 01/04»가 적힙니다"),
        ("빼는날", "기간 가운데 신청하지 않을 날을 한 칸에 하루씩 적습니다"), ("요일", "요일반복일 때만 «월,수»처럼 적습니다"),
        ("여비", "목록에서 지급 · 미지급을 고릅니다"), ("올리기", "안티에게 «복무 시트 1번 올려 줘», «출장 시트 2번 올려 줘»라고 말합니다"),
        ("자동 기록", "위젯으로 복무 · 출장 · 품의를 올리면 이 시트에 한 줄씩 적힙니다")]


def make_sheet(title=TITLE):
    """탭·제목 줄·고르는 목록·번호 수식까지 갖춘 새 시트. (시트 ID, 열쇠 위치) 를 돌려준다."""
    tok = _find_token()
    if not tok:
        raise RuntimeError("구글 시트를 쓸 수 있는 로그인이 없어요 — 연수자료 2-3(구글 연결)을 먼저 해 주세요")
    S = _open(tok)
    names = list(TABS)
    made = S.create(body={"properties": {"title": title, "locale": "ko_KR", "timeZone": "Asia/Seoul"}, "sheets": [
        {"properties": {"sheetId": i + 1, "title": t, "gridProperties": {
            "rowCount": 500, "columnCount": len(TABS[t]), "frozenRowCount": 1}}} for i, t in enumerate(names)]}, fields="spreadsheetId").execute()
    sid = made["spreadsheetId"]

    def area(tab, col, r0=1, r1=500):
        n = ord(col) - 65
        return {"sheetId": names.index(tab) + 1, "startRowIndex": r0, "endRowIndex": r1, "startColumnIndex": n, "endColumnIndex": n + 1}

    def pick(where, values):
        return {"setDataValidation": {"range": where, "rule": {"strict": True, "showCustomUi": True, "condition": {
            "type": "ONE_OF_LIST", "values": [{"userEnteredValue": x} for x in values]}}}}

    def fmt(where, kind, pattern=None):
        nf = {"type": kind, "pattern": pattern} if pattern else {"type": kind}
        return {"repeatCell": {"range": where, "cell": {"userEnteredFormat": {"numberFormat": nf}}, "fields": "userEnteredFormat.numberFormat"}}

    req = []
    for i, t in enumerate(names):
        req.append({"repeatCell": {"range": {"sheetId": i + 1, "startRowIndex": 0, "endRowIndex": 1}, "cell": {"userEnteredFormat": {
            "backgroundColor": {"red": .89, "green": .93, "blue": .98}, "textFormat": {"bold": True}, "horizontalAlignment": "CENTER"}},
            "fields": "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment)"}})
    req += [fmt(area(t, c), "TEXT") for t, cols in TEXT_COLS.items() for c in cols]
    req += [fmt(area(t, c), "NUMBER", "#,##0") for t, cols in NUM_COLS.items() for c in cols]
    req += [fmt(area("품의대장", "A"), "DATE", "yyyy-mm-dd")]
    req += [pick(area(t, c), v) for (t, c), v in LISTS.items()]
    req += [pick(area("품의", "B", r - 1, r), v) for r, v in PUNUI_LISTS.items()]
    for tab, col, px in (("출장", "F", 170), ("출장", "G", 240), ("복무", "K", 170), ("복무", "L", 150), ("출장", "I", 150), ("품의", "B", 380), ("품의", "C", 240),
                         ("품목", "B", 220), ("품목", "G", 220), ("지난 품의", "E", 260), ("품의대장", "B", 260), ("쓰는법", "B", 520)):
        n = ord(col) - 65
        req.append({"updateDimensionProperties": {"range": {"sheetId": names.index(tab) + 1, "dimension": "COLUMNS", "startIndex": n, "endIndex": n + 1},
                                                  "properties": {"pixelSize": px}, "fields": "pixelSize"}})
    S.batchUpdate(spreadsheetId=sid, body={"requests": req}).execute()
    data = [{"range": "'%s'!A1" % t, "values": [h]} for t, h in TABS.items()]
    data += [{"range": "'%s'!A2" % t, "values": [['=IF(B%d="","",ROW()-1)' % r] for r in range(2, 301)]} for t in ("복무", "출장", "품목")]
    data += [{"range": "'품목'!F2", "values": [['=IF(D%d="","",D%d*E%d)' % (r, r, r)] for r in range(2, 301)]},
             {"range": "'품의'!A2", "values": [[k, "=SUM('품목'!F2:F300)" if k == "합계" else "", why] for k, why in PUNUI]},
             {"range": "'쓰는법'!A2", "values": [list(x) for x in HELP]}]
    S.values().batchUpdate(spreadsheetId=sid, body={"valueInputOption": "USER_ENTERED", "data": data}).execute()
    return sid, tok


# ── 시트의 줄로 신청하기 (안티·클로드가 부른다) ──
def read_rows(tab, numbers=()):
    """번호를 댄 줄, 안 댔으면 상태가 빈 줄. [{"번호":2, "시작날짜":…, …}]"""
    if tab not in ("복무", "출장"):
        raise RuntimeError("탭은 복무 · 출장 가운데 하나예요")
    S, sid = _sheet()
    if not S:
        raise RuntimeError("연결된 시트가 없어요 — «시트연동.py 만들기» 를 먼저 해 주세요")
    head = TABS[tab]
    got = S.values().get(spreadsheetId=sid, range="'%s'!A1:%s500" % (tab, _col("A", len(head) - 1))).execute().get("values", [[]])
    if got[0][:len(head)] != head:
        raise RuntimeError("%s 탭의 제목 줄이 달라요 — 칸을 옮기거나 이름을 바꾸지 않았는지 봐 주세요" % tab)
    out = []
    for i, r in enumerate(got[1:], 1):
        d = dict(zip(head, [str(x).strip() for x in r] + [""] * (len(head) - len(r))))
        d["번호"] = i
        if d["시작날짜"] and (i in numbers if numbers else not d["상태"]):
            out.append(d)
    lost = sorted(set(numbers) - {d["번호"] for d in out})
    if lost:
        raise RuntimeError("%s 탭에 %s번 줄이 없어요" % (tab, ", ".join(map(str, lost))))
    return out


def set_status(tab, number, date, text):
    """그 사이 줄이 밀리지 않았는지 시작날짜로 확인하고 상태 칸만 적는다. «올림» 이 이미 있으면 건드리지 않는다."""
    d = read_rows(tab, [number])[0]
    if d["시작날짜"] != date:
        raise RuntimeError("%d번 줄의 시작날짜가 %s 가 아니에요 — 줄이 바뀌었을 수 있어 적지 않았어요" % (number, date))
    if d["상태"].startswith("올림"):
        raise RuntimeError("%d번 줄은 이미 «%s» 이에요" % (number, d["상태"]))
    S, sid = _sheet()
    cell = "'%s'!%s%d" % (tab, _col("A", TABS[tab].index("상태")), number + 1)
    S.values().update(spreadsheetId=sid, range=cell, valueInputOption="RAW", body={"values": [[text]]}).execute()
    return "%s %d번 상태 → %s" % (tab, number, text)


def main(a):
    global OTHER_SHEET
    if "--시트" in a:
        i = a.index("--시트")
        OTHER_SHEET = a[i + 1]
        a = a[:i] + a[i + 2:]
    cmd = a[0] if a else ""
    if cmd == "만들기":
        trial = "--연습" in a
        if not trial and teacher_config.load_config().get("sheet_id"):
            print("이미 연결된 시트가 있어서 새로 만들지 않았어요: " + sheet_url("복무"))
            return
        sid, tok = make_sheet("[연습] " + TITLE if trial else TITLE)
        if not trial:
            teacher_config.update_config({"sheet_id": sid, "sheet_token": tok})
        print("시트를 만들었어요%s: https://docs.google.com/spreadsheets/d/%s/edit" % (" (연습용 — 위젯에는 연결 안 함)" if trial else " · 위젯에 연결했어요", sid))
    elif cmd == "읽기" and len(a) > 1:
        print("RESULT_JSON=" + json.dumps(read_rows(a[1], [int(x) for x in a[2:]]), ensure_ascii=False))
    elif cmd == "상태" and len(a) == 5:
        print(set_status(a[1], int(a[2]), a[3], a[4]))
    elif cmd == "열기":
        import webbrowser
        url = sheet_url(a[1] if len(a) > 1 else "복무")
        if not url:
            raise RuntimeError("연결된 시트가 없어요 — «시트연동.py 만들기» 를 먼저 해 주세요")
        webbrowser.open(url)
        print("시트를 열었어요")
    else:
        print(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Exception as e:
        if isinstance(e, RuntimeError):
            msg = str(e)
        elif isinstance(e, teacher_config.ConfigMissingError):
            msg = "아직 기본 설정이 없어요 — 연수자료 2-5(업무포털 자동 접속)를 먼저 해 주세요"
        elif type(e).__name__ == "RefreshError":
            msg = "구글 로그인이 풀렸어요 — 연수자료 2-3(구글 연결)에서 다시 로그인해 주세요"
        else:
            msg = "시트 작업을 못 했어요 (%s) — 인터넷 연결과 구글 로그인을 확인해 주세요" % type(e).__name__
        print("앗, " + msg)
        sys.exit(1)
