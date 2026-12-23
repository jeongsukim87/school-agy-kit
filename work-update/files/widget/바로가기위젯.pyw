# -*- coding: utf-8 -*-
"""나이스·에듀파인 바로가기 위젯 — 바탕화면에 떠 있는 작은 단추 막대 (두 줄, 상태 글자는 그 밑 셋째 줄).

  .\\.venv\\Scripts\\pythonw.exe widget\\바로가기위젯.pyw      (설정하면 바탕화면 바로가기가 생긴다)

  [나이스] [에듀파인] [문서등록대장] [공람] [검수] [복무] [출장]  — 앞의 넷은 누르면 인증서 자동 로그인까지 해서 그 화면을 맨 앞에 띄운다.
  [검수]: 밀린 검사검수 건을 조회해 목록을 보여 주고, [등록하기]를 눌러야 등록한다 (edufine_inspect.py --go).
  [복무]: 작은 창에서 종류(조퇴·외출·지각·병조퇴·병외출·병지각·육아시간)·날짜·시각·사유를 고르고 [상신]을 누르면 나이스에 승인요청까지 올린다
          (main_bokmu.py). 종료 시각 기본값은 설정의 «퇴근 시각»(학교마다 다르다 — 처음 설정에서 묻는다).
          육아시간은 끝날짜·빼는날·자녀를 더 받는다 → bokmu_split.py 로 주말·빼는날을 빼고 나눠, 건수를 보여 주고 확인받은 뒤 한 건씩 올린다.
          [채우기만] 은 --dry-run (승인요청을 누르지 않는다).
  [출장]: 국내출장(관내) — 날짜·시각·출장지·출장목적·여비 지급/미지급 → main_chuljang.py. 결재선 기본값은 설정의 trip_approval_line.
  [품의]: 시트 «품의»·«품목» 탭과 같은 칸 (틀·용도·목적·예산·과제카드·공개·결재선·배송비·붙임·품목·개요) → 품의.json → edufine_punui.py.
          범위: 화면 채우기만 / 저장까지 / 결재올림 전까지 — [결재올림]은 누르지 않는다 (설정 punui_stop_before_submit).
  [캘린더]: 기본 브라우저로 구글 캘린더를 연다 (설정 calendar_url 이 있으면 그 주소). 일정 넣기는 클로드에게 말로 — google MCP 의 add_event.
  [드라이브↻]: 구글 드라이브를 껐다 켠다 — 학교망에서 실시간 알림이 막혀 다른 컴퓨터의 변경이 늦게 올 때, 누르면 바로 받아 온다.
  상신·저장이 되면 시트연동.py 가 구글 시트(복무·출장·품의대장 탭)에 한 줄 적는다 (설정 sheet_id · sheet_token).
  위젯이 뜰 때 두 크롬을 «최소화된 채로» 미리 로그인해 두고 5분마다 세션을 살려 두므로, 클릭은 보통 1~2초.
  오른쪽 클릭: 인증서 설정 · 미리 열어두기 켜고 끄기 · 크롬 창 닫기 · 위젯 끄기.  끌어서 옮길 수 있다.
  위젯이 안 보이면 바탕화면 바로가기를 한 번 더 누른다 — 떠 있던 위젯이 앞으로 나온다 (멈춰 있었으면 새로 뜬다).
  2초마다 «숨었나·화면 밖인가·맨 위가 풀렸나»를 보고 되돌린다 (모니터·프로젝터를 빼거나 해상도가 바뀐 경우).
  키워드 알림: [문서등록대장] 옆 «AI 2 · 연수 1» — 위젯 크롬이 에듀파인에 로그인돼 있는 동안 5분마다 최근 7일 문서등록대장
  제목을 찾아 새로 들어온 건수를 보여 준다(엔진 `edufine kw`). 누르면 목록 창. 키워드는 오른쪽 클릭 «알림 키워드 바꾸기…»
  (teacher_config.json 의 alert_keywords, 기본 AI·연수). 본 것은 widget_state.json 의 kw_seen.

안 될 때: %LOCALAPPDATA%\\neis-automation\\widget.log 에 무슨 명령이 얼마 걸려 어떻게 끝났는지 한 줄씩 남는다.
"""
import ctypes
import ctypes.wintypes as wt
import json
import os
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import teacher_config  # noqa: E402  설정 폴더를 클로드 앱·시작프로그램이 같은 곳으로 보게 (teacher_config._find_config_dir)
ENGINE = HERE / "바로가기_엔진.py"
SETUP = HERE / "바로가기_설정.py"
PY = Path(sys.executable).with_name("python.exe")
BASE = teacher_config.CONFIG_DIR
STATE = BASE / "widget_state.json"
LOG = BASE / "widget.log"
CONFIG = teacher_config.CONFIG_FILE
NO_WINDOW = 0x08000000
ENV = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
WARM_EVERY = 5 * 60 * 1000
RELAUNCH_EVERY = 60 * 1000      # 크롬을 닫았으면 1분 안에 다시 최소화로 띄워 데운다 (안 데우려면 메뉴 «미리 열어두기» 끄기)
PORTS = {"neis": 9322, "edufine": 9324}

BG, INK, LINE = "#fffaf2", "#3b2f25", "#d9ccb8"   # 작은 창(복무·출장·품의 등) — 밝은 바탕 그대로
# 단추 막대는 클로드 사용량 위젯(usage-widget.ps1)처럼 검은 바탕 (2026-11-12 선생님 요청)
BAR_BG, BAR_HOVER, BAR_GRIP, BAR_ALPHA = "#18181b", "#3f3f46", "#71717a", 0.92
BAR_FG = {   # 밝은 바탕용 글자색 → 검은 바탕에서 읽히는 밝은 색 (단추 + 상태 글자)
    "#1b6fb5": "#60a5fa", "#2f7d4f": "#4ade80", "#8a5a2b": "#fdba74", "#6b4fb5": "#a78bfa",
    "#d63a30": "#f87171", "#c2417a": "#f472b6", "#0f7c8c": "#22d3ee", "#8a6d00": "#facc15",
    "#1a73e8": "#7dd3fc", "#5f6b7a": "#a1a1aa", "#0e7490": "#2dd4bf", "#c0392b": "#f87171", "#d97706": "#fbbf24",
    INK: "#e4e4e7", "#8a7a68": "#a1a1aa",
}


def bar_color(c):
    return BAR_FG.get(c, c)
BTNS = [("업무포털", "edufine", "portal", "#0e7490"),       # 에듀파인과 같은 크롬·같은 로그인, 탭만 따로
        ("나이스", "neis", "open", "#1b6fb5"), ("에듀파인", "edufine", "main", "#2f7d4f"),
        ("문서등록대장", "edufine", "open", "#8a5a2b"), ("공람", "edufine", "cnrs", "#6b4fb5"),
        ("검수", "inspect", "check", "#d63a30"), ("복무", "bokmu", "form", "#c2417a"),
        ("출장", "trip", "form", "#0f7c8c"), ("품의", "punui", "form", "#8a6d00"),
        ("포스터", "poster", "form", "#d97706"),
        ("캘린더", "gcal", "open", "#1a73e8"), ("드라이브↻", "gdrive", "restart", "#5f6b7a")]
# 캘린더 — 기본 브라우저로 구글 캘린더를 연다 (로그인은 그 브라우저에 되어 있는 구글 계정).
# 계정이 여럿이면 설정에 calendar_url 을 넣는다 (예: https://calendar.google.com/calendar/u/1/r)
GCAL_URL = "https://calendar.google.com/calendar/r"
# 구글 드라이브 다시 켜기 — 학교망에서 «다른 컴퓨터에서 바뀌었어요» 실시간 알림이 인증서 오류로 막혀 (2026-11-11 기록 확인)
# 낮에 바뀐 건 다음 날 아침 드라이브가 새로 켜질 때야 들어온다. 껐다 켜면 그 자리에서 밀린 변경을 한꺼번에 받아 온다.
GDRIVE_DIR = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Google" / "Drive File Stream"
PUNUI = HERE.parent / "edufine_punui.py"          # 에듀파인 지출품의 (채우기 / --저장 / --결재요청)
PUNUI_KINDS = ["AI교실 소모품", "물품·교구·재료 구입", "협의회비·학생 식비", "구독료·라이선스", "급식 식재료"]
PUNUI_SCOPES = ["화면 채우기만", "저장까지", "결재올림 전까지"]
POSTER_UP = HERE.parent / "drive_upload.py"       # 포스터를 층(1~4층) 구글 드라이브 폴더에 올린다
POSTER_CFG = BASE / "poster_drive.json"           # 상위 폴더 ID · 토큰 위치 · 포스터 저장 폴더 (선생님 PC 에만 있다)
INSPECT = HERE.parent / "edufine_inspect.py"      # 키트의 물품 검사검수 (조회만 / --go 등록)
BOKMU = HERE.parent / "main_bokmu.py"             # 키트의 복무(근무상황) 상신
TRIP = HERE.parent / "main_chuljang.py"           # 국내출장(관내) 출장신청
SPLIT = HERE.parent / "bokmu_split.py"            # 여러 날 → 주말·빼는날 빼고 이어지는 근무일끼리 나누기
BOKMU_TYPES = ["조퇴", "외출", "지각", "병조퇴", "병외출", "병지각", "육아시간"]
MUTEX = "neis-edufine-widget"
SHOW_EVENT, ACK_EVENT = "neis-edufine-widget-show", "neis-edufine-widget-shown"   # 바로가기를 또 누르면 «앞으로 나와» / «나왔어»
GUARD_EVERY = 5                 # tick(0.4초) 다섯 번마다 = 2초마다 «보이나·화면 안인가·맨 위인가» 확인
DEFAULT_KEYWORDS = ["AI", "연수"]
KW_NEW, KW_NONE = "#ff8a4c", "#a1a1aa"     # 새 공문 있음(주황) / 없음(회색)


def load_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_state(**kw):
    st = load_state()
    st.update(kw)
    BASE.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")


def log(what, lines, t0):
    try:
        steps = " / ".join(ln[5:].split("  (")[0] for ln in lines if ln.startswith("STEP "))[:300]
        last = next((ln for ln in reversed(lines) if ln.startswith(("READY", "FAIL", "CLOSED"))), "(없음)")
        row = "%s  %s  %.1fs  %s  [%s]" % (datetime.now().strftime("%m-%d %H:%M:%S"), what, time.time() - t0, last[:100], steps)
        # 지역마다 다른 인증서 창 — [진단] 줄(입력칸 이름표만, 값 없음)은 통째로 남겨 선생님이 복사해 보낼 수 있게
        row += "".join("\n    " + ln.strip()[:600] for ln in lines if "[진단]" in ln)
        old = LOG.read_text(encoding="utf-8").splitlines()[-300:] if LOG.exists() else []
        BASE.mkdir(parents=True, exist_ok=True)
        LOG.write_text("\n".join(old + [row]) + "\n", encoding="utf-8")
    except Exception:
        pass


def log_line(text):
    row = "%s  %s" % (datetime.now().strftime("%m-%d %H:%M:%S"), text[:300])
    try:
        old = LOG.read_text(encoding="utf-8").splitlines()[-300:] if LOG.exists() else []
        BASE.mkdir(parents=True, exist_ok=True)
        LOG.write_text("\n".join(old + [row]) + "\n", encoding="utf-8")
    except Exception as e:
        # 11/10: 껐다 켠 직후 설정도 못 읽고 widget.log 에도 아무것도 안 남았다 — 그 폴더 자체가 막혔을 때를 위해 위젯 폴더에 남긴다
        try:
            with open(HERE / "widget_boot.log", "a", encoding="utf-8") as f:
                f.write("%s  (widget.log 못 씀: %s)\n" % (row, type(e).__name__))
        except Exception:
            pass


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


def fit_on_screen(x, y, w, h):
    """위젯 네 귀퉁이가 모두 어떤 모니터 위에 있으면 그대로, 하나라도 밖이면 가장 가까운 모니터의 작업 영역 안으로.
    모니터를 빼거나(TV·프로젝터) 해상도가 바뀌면 저장해 둔 자리가 화면 밖이 된다 — 그러면 위젯은 떠 있는데 안 보인다 (10/23 재현)."""
    u = ctypes.windll.user32
    u.MonitorFromPoint.restype = wt.HMONITOR
    u.MonitorFromRect.restype = wt.HMONITOR
    corners = [(x, y), (x + w - 1, y), (x, y + h - 1), (x + w - 1, y + h - 1)]
    if all(u.MonitorFromPoint(wt.POINT(cx, cy), 0) for cx, cy in corners):     # 0 = MONITOR_DEFAULTTONULL
        return x, y
    hm = u.MonitorFromRect(ctypes.byref(wt.RECT(x, y, x + w, y + h)), 2)       # 2 = MONITOR_DEFAULTTONEAREST
    mi = _MONITORINFO(cbSize=ctypes.sizeof(_MONITORINFO))
    if not hm or not u.GetMonitorInfoW(hm, ctypes.byref(mi)):
        return x, y
    a = mi.rcWork
    return max(a.left, min(x, a.right - w)), max(a.top, min(y, a.bottom - h))


def work_area(x, y, w, h):
    """그 자리에서 가장 가까운 모니터의 작업 영역 (왼쪽, 위, 오른쪽, 아래). 확장 화면은 왼쪽이 음수일 수 있다. 모르면 None."""
    u = ctypes.windll.user32
    u.MonitorFromRect.restype = wt.HMONITOR
    hm = u.MonitorFromRect(ctypes.byref(wt.RECT(x, y, x + w, y + h)), 2)
    mi = _MONITORINFO(cbSize=ctypes.sizeof(_MONITORINFO))
    if not hm or not u.GetMonitorInfoW(wt.HMONITOR(hm), ctypes.byref(mi)):
        return None
    a = mi.rcWork
    return a.left, a.top, a.right, a.bottom


def _kernel32():
    k = ctypes.windll.kernel32
    k.CreateMutexW.restype = k.CreateEventW.restype = k.OpenEventW.restype = wt.HANDLE
    k.CreateEventW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR]
    k.OpenEventW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
    k.SetEvent.argtypes = k.ResetEvent.argtypes = k.CloseHandle.argtypes = [wt.HANDLE]
    k.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
    return k


def kill_other_widgets():
    """대답 없는(멈춘) 위젯을 끈다 — 나와 내 부모(venv 의 pythonw 런처)는 빼고."""
    try:
        import psutil
        me = psutil.Process()
        mine = {me.pid} | {p.pid for p in me.parents()}
        for p in psutil.process_iter(["pid", "name", "cmdline"]):
            args = p.info.get("cmdline") or []
            if p.info["pid"] not in mine and (p.info.get("name") or "").lower().startswith("python") \
                    and any(a.endswith(("바로가기위젯.pyw", "바로가기위젯_상벌점.pyw", "바로가기위젯_출결.pyw")) for a in args[1:3]):
                p.kill()
    except Exception:
        pass


def single_instance():
    """위젯은 하나만. 이미 떠 있으면 그 위젯을 «앞으로 나오게» 하고 True(나는 끝낸다)를 돌려준다.
    예전엔 그냥 꺼졌다 — 작업표시줄 아이콘이 없는 창이라, 숨은 위젯은 설치 파일을 다시 돌려야만 되찾을 수 있었다 (10/23 제보).
    떠 있는 위젯이 5초 안에 대답이 없으면(멈춤) 끄고 내가 대신 뜬다."""
    k = _kernel32()
    globals()["_mutex"] = k.CreateMutexW(None, False, MUTEX)
    if k.GetLastError() != 183:                     # 183 = ERROR_ALREADY_EXISTS
        return False
    show = k.OpenEventW(0x00100002, False, SHOW_EVENT)     # SYNCHRONIZE | EVENT_MODIFY_STATE
    ack = k.OpenEventW(0x00100002, False, ACK_EVENT)
    if show and ack:
        k.ResetEvent(ack)
        k.SetEvent(show)
        if k.WaitForSingleObject(ack, 5000) == 0:
            return True
    log_line("widget  떠 있는 위젯이 대답이 없어 끄고 새로 띄움")
    kill_other_widgets()
    for _ in range(50):                             # 죽은 프로세스의 뮤텍스가 풀릴 때까지
        time.sleep(0.1)
        k.CloseHandle(globals()["_mutex"])
        globals()["_mutex"] = k.CreateMutexW(None, False, MUTEX)
        if k.GetLastError() != 183:
            break
    return False


def port_alive(port):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/json/version" % port, timeout=1.5) as r:
            return bool(json.load(r).get("Browser"))
    except Exception:
        return False


_CONFIG_OK = False


def configured(tries=5):
    """설정 파일에 인증서 이름이 있나. 11/09·11/10 아침: 설정은 그대로인데 껐다 켠 직후 «인증서 설정» 안내가 떴다 —
    한 번 못 읽은 것만으로 «설정 없음»이 되지 않게, 몇 번 다시 읽고(BOM 도 견딘다) 못 읽은 까닭은 로그에 남긴다.
    한 번이라도 제대로 읽었으면 그 뒤로는 잠깐 못 읽어도 «설정 있음»으로 본다 (설정을 지우는 일은 위젯 밖에서 거의 없다)."""
    global _CONFIG_OK
    err = ""
    for i in range(tries):
        try:
            ok = bool(teacher_config.read_raw(tries=1).get("cert_name"))
            if ok:
                _CONFIG_OK = True
                return True
            err = "cert_name 비어 있음"
            break
        except Exception as e:          # FileNotFoundError 도 다시 본다 — 켠 직후엔 있는 파일도 잠깐 안 보인 적이 있다
            err = "%s: %s" % (type(e).__name__, e)
            time.sleep(0.3)
    if _CONFIG_OK:
        log_line("widget  설정 파일을 잠깐 못 읽음 — 전에 읽었으니 그대로 감 (%s)" % err)
        return True
    log_line("widget  설정 파일을 못 읽음 (%s) %s" % (CONFIG, err))
    return False


def cfg():
    """화면에 기본값을 채우는 «읽기» 용. 못 읽으면 {} — 이걸 그대로 저장하면 안 된다 (저장은 save_cfg)."""
    try:
        return teacher_config.read_raw()
    except Exception:
        return {}


def save_cfg(new):
    """다음부터 쓸 기본값만 바꾼다 — 기존 설정에 합쳐 원자적으로 저장, 빈 값은 기존 값을 안 지운다.
    11/11: 예전엔 cfg() 가 못 읽어 {} 를 준 채로 통째로 써서, 인증서 이름까지 지워질 수 있었다."""
    try:
        teacher_config.update_config(new)
    except Exception as e:
        log_line("widget  기본값 저장 안 함 — 설정 파일을 못 읽음 (%s)" % type(e).__name__)


def round5(hm):
    h, m = map(int, hm.split(":"))
    m = round(m / 5) * 5
    if m == 60:
        h, m = (h + 1) % 24, 0
    return "%02d:%02d" % (h, m)


WEEK = "월화수목금토일"


def korean_money(n):
    """434500 → «금사십삼만사천오백원» (키트의 edufine_punui_link.korean_money — 손으로 쓰면 오타가 났다)"""
    sys.path.insert(0, str(HERE.parent))
    from edufine_punui_link import korean_money as k
    return k(int(n))


def josa(word, a, b):
    """받침이 있으면 a(을), 없으면 b(를)"""
    ch = (word or " ").rstrip()[-1:]
    return a if ch and "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 else b


def school_year():
    t = datetime.now()
    return t.year if t.month >= 3 else t.year - 1


def punui_title(kind, use):
    verb = "지출" if kind in ("협의회비·학생 식비", "구독료·라이선스") else "구입" if kind == "급식 식재료" else "구매"
    return "%d학년도 %s %s" % (school_year(), use, verb)


def punui_overview(kind, use, purpose, items, attach):
    """우리학교_품의규칙.md 의 틀대로 개요 첫 안 — [개요 만들기]. 선생님이 고쳐 쓴다."""
    goods = [x for x in items if x["내용"] != "배송비"]
    total = sum(x["수량"] * x["단가"] for x in items)
    k = korean_money(total) if total else "금○○원"
    first = goods[0]["내용"] if goods else "○○"
    y = school_year()
    if kind == "AI교실 소모품":                       # 00882 모양 — (금…원), 붙임 없음
        body = ["%d학년도 %s%s 다음과 같이 구매하고자 합니다." % (y, use, josa(use, "을", "를")),
                "1. 품명: %s%s" % (first, " 외" if len(goods) > 1 else ""),
                "2. 목적: %s" % (purpose or "○○")]
        if len(goods) == 1:
            body.append("3. 단가/개수: {:,}원/{}개".format(goods[0]["단가"], goods[0]["수량"]))
        body.append("%d. 총액: 금{:,}원({})".format(total, k) % (len(body)))
        text = "\n".join(body) + ".  끝."
        return text
    money = "금{:,}원({}정)".format(total, k)
    if kind == "물품·교구·재료 구입":                 # 00861·00838 모양
        body = ["%s%s 다음과 같이 구매하고자 합니다." % (use, josa(use, "을", "를")),
                "1. 목적: %s" % (purpose or "○○"),
                "2. 구입내역: %s%s" % (first, " 외 %d건" % (len(goods) - 1) if len(goods) > 1 else ""),
                "3. 구입가격: %s" % money]
    elif kind == "급식 식재료":
        body = ["%d학년도 %s%s 다음과 같이 구입하여 사용하고자 합니다." % (y, use, josa(use, "을", "를")),
                "1. 구입내역: %s%s" % (first, " 외 %d종" % (len(goods) - 1) if len(goods) > 1 else ""),
                "2. 구입금액: %s" % money, "3. 구입업체: ○○"]
    else:                                             # 협의회비·식비·구독료 — 일시·대상·산출내역은 선생님이 더 적는다
        body = ["%d학년도 %s%s 다음과 같이 지출하고자 합니다." % (y, use, josa(use, "을", "를")),
                "1. 목적: %s" % (purpose or "○○"),
                "2. 산출 내역: " + " / ".join("{} {}×{:,}원".format(x["내용"], x["수량"], x["단가"]) for x in items),
                "3. 소요 예산: %s" % money]
    if attach:
        return "\n".join(body) + "\n\n붙임 %s 1부.  끝." % attach
    return "\n".join(body) + ".  끝."


def date_label(iso):
    """2026-10-16 → «2026-10-16 (금) 📅» (단추 글자)"""
    from datetime import date
    try:
        return "%s (%s)  📅" % (iso, WEEK[date.fromisoformat(iso).weekday()])
    except ValueError:
        return iso + "  📅"


def date_picker(parent, var, bg, on_pick=None):
    """작은 달력 — 날짜를 누르면 var 에 YYYY-MM-DD 가 들어간다 (10/16 사용자: 날짜는 치지 말고 달력에서 클릭)"""
    import calendar
    from datetime import date
    f, fb = ("Malgun Gothic", 8), ("Malgun Gothic", 9, "bold")
    try:
        d0 = date.fromisoformat(var.get())
    except ValueError:
        d0 = date.today()
    shown = [d0.year, d0.month]
    box = tk.Frame(parent, bg=bg)
    head = tk.Frame(box, bg=bg)
    head.pack(fill="x")
    title = tk.Label(head, bg=bg, font=fb)
    days = tk.Frame(box, bg=bg)
    days.pack()

    def move(step):
        y, m = shown[0], shown[1] + step
        if m < 1:
            y, m = y - 1, 12
        elif m > 12:
            y, m = y + 1, 1
        shown[:] = [y, m]
        draw()

    def pick(iso):
        var.set(iso)
        draw()
        if on_pick:
            on_pick(iso)

    def draw():
        for w in days.winfo_children():
            w.destroy()
        y, m = shown
        title.config(text="%d년 %d월" % (y, m))
        for i, d in enumerate("일월화수목금토"):           # 일요일부터 — 우리 달력 모양
            tk.Label(days, text=d, bg=bg, font=f, width=3,
                     fg="#c0392b" if i == 0 else "#1b6fb5" if i == 6 else "#8a7a68").grid(row=0, column=i)
        sel, today = var.get(), date.today().isoformat()
        for r, week in enumerate(calendar.Calendar(firstweekday=6).monthdayscalendar(y, m), start=1):
            for c, d in enumerate(week):
                if not d:
                    continue
                iso = "%04d-%02d-%02d" % (y, m, d)
                on = iso == sel
                tk.Button(days, text=str(d), width=3, relief="flat", bd=0, font=f, cursor="hand2",
                          bg="#c2417a" if on else "#fde7f0" if iso == today else "white",
                          fg="white" if on else "#c0392b" if c == 0 else "#1b6fb5" if c == 6 else "#3b2f25",
                          activebackground="#f4c2d7",
                          command=lambda iso=iso: pick(iso)).grid(row=r, column=c, padx=1, pady=1)
    tk.Button(head, text="◀", relief="flat", bd=0, bg=bg, font=f, cursor="hand2", command=lambda: move(-1)).pack(side="left", padx=4)
    tk.Button(head, text="▶", relief="flat", bd=0, bg=bg, font=f, cursor="hand2", command=lambda: move(1)).pack(side="right", padx=4)
    title.pack(side="left", expand=True)
    draw()
    return box


class Widget:
    def __init__(self):
        # Tk가 96 DPI로 그린 글자를 Windows가 다시 늘리지 않게 한다.
        # 프로그램 전체에 건다 — 스레드에만 걸면 배율이 다른 확장 화면에서 오른쪽 클릭 메뉴의 보이는 줄과 눌리는 줄이 어긋난다 (12/22 실측)
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        try:
            ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-2))
        except AttributeError:
            pass
        self.root = tk.Tk()
        self.unit = round(self.root.winfo_fpixels("1i")) / 96
        st = self.position_state()
        self.bar_bg, self.hover_bg = "#202024", "#17171C"
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        sw = self.root.winfo_screenwidth()
        self.root.geometry("+%d+%d" % (st.get("x", sw - 470), st.get("y", 12)))
        self.prewarm = st.get("prewarm", False)   # 기본 끔 — 누르기 전에 창이 뜨면 «안 누른 문서등록대장이 켜진다»로 보인다 (2026-10-23)
        self.locks = {"neis": threading.Lock(), "edufine": threading.Lock(), "inspect": threading.Lock(),
                      "poster": threading.Lock(),
                      "vpn": threading.Lock(),     # «vpn» 잠금 = 두 작업이 동시에 EVPN 을 붙이려 하지 않게
                      "kw": threading.Lock()}     # 키워드 알림은 에듀파인 잠금을 안 잡는다 — 단추를 막지 않게
        self.busy = None
        self.note = ("", INK)
        self.dragging = False
        self.ticks = 0
        self.root.report_callback_exception = lambda *a: log_line("ERROR  " + " ".join(str(x) for x in a[:2]))
        k = _kernel32()
        self.ev_show = k.CreateEventW(None, False, False, SHOW_EVENT)   # 자동 리셋
        self.ev_ack = k.CreateEventW(None, False, False, ACK_EVENT)

        self.root.configure(bg=self.bar_bg)
        try:
            self.root.attributes("-alpha", BAR_ALPHA)      # 사용량 위젯처럼 살짝 비친다
        except Exception:
            pass
        fr = tk.Frame(self.root, bg=self.bar_bg, padx=2, pady=3)
        fr.pack()
        grip = tk.Label(fr, text="⋮", bg=self.bar_bg, fg=BAR_GRIP, font=("Malgun Gothic", 12), cursor="fleur", padx=4)
        grip.pack(side="left", fill="y")
        self.buttons = {}
        # 단추는 두 줄 (2026-11-12 선생님 요청 — 한 줄은 너무 길다). 앞 절반이 윗줄. 상벌점판처럼 단추가 늘어도 반씩 나뉜다
        body = tk.Frame(fr, bg=self.bar_bg)
        body.pack(side="left")
        rows = [tk.Frame(body, bg=self.bar_bg) for _ in range(2)]
        for r in rows:
            r.pack(anchor="w")
        half = len(BTNS) // 2      # 윗줄 6개 · 아랫줄 6개 — [복무]는 아랫줄 맨 앞 (12/22 선생님 요청)
        for i, (text, site, cmd, color) in enumerate(BTNS):
            b = tk.Label(rows[0 if i < half else 1], text=text, bg=self.bar_bg, fg=bar_color(color), font=("Malgun Gothic", 9, "bold"),
                         padx=8, pady=4, cursor="hand2")
            b.pack(side="left")
            self.bind_move(b, lambda e, s=site, c=cmd, t=text: self.request_click(s, c, t))
            b.bind("<Enter>", lambda e, w=b: w.configure(bg=self.hover_bg))
            b.bind("<Leave>", lambda e, w=b: w.configure(bg=self.bar_bg))
            self.buttons[text] = b
        self.status = tk.Label(body, text="", bg=self.bar_bg, fg=bar_color("#8a7a68"), font=("Malgun Gothic", 9), padx=8, anchor="w")   # 두 줄 밑에 셋째 줄로
        # 키워드 알림 «AI 2 · 연수 1» — [문서등록대장] 바로 옆 (단추가 두 줄이라 그 단추가 있는 줄 안에 넣는다)
        self.kw_rows, self.kw_labels, self.kw_ok, self.kw_counted = [], {}, False, set()
        self.kw_seen = set(st.get("kw_seen", []))
        self.kw_based = set(st.get("kw_based", []))
        self.kwbox = tk.Frame(self.buttons["문서등록대장"].master, bg=self.bar_bg)
        self.kwbox.pack(side="left", fill="y", after=self.buttons["문서등록대장"])
        self.kwbox.bind("<Button-3>", self.menu)
        self.kw_build()
        self.folded = False
        self.grip, self.body = grip, body
        self.arrow = tk.Label(fr, text="▶", bg=self.bar_bg, fg="#a1a1aa", font=("Malgun Gothic", 10),
                              padx=1, pady=4, cursor="hand2")
        self.arrow.pack(side="right", fill="y")
        self.arrow.bind("<Enter>", lambda e: self.arrow.configure(bg=self.hover_bg))
        self.arrow.bind("<Leave>", lambda e: self.arrow.configure(bg=self.bar_bg, fg=self.arrow_fg))
        self.bind_move(self.arrow, self.toggle_fold)
        self.arrow.bind("<Button-3>", self.menu)
        self.restore_pending = st.get("shortcut_folded", False)
        if self.restore_pending:
            self.root.after(100, lambda: self.set_folded(True) if self.restore_pending else None)
        self._rgn_size = None
        self.root.bind("<Configure>", lambda e: self.round_corners() if e.widget is self.root else None)   # 상태 줄이 붙고 빠질 때마다
        self.root.after(50, self.round_corners)
        for w in (fr, grip, body, *rows, self.status, self.kwbox):
            self.bind_move(w)
        # 접속 방식은 «자동» 이라 막대에는 안 보인다. 고정은 오른쪽 클릭 → 접속 방식 (12/22)
        self.net_choice = tk.StringVar(value="")
        self.net_show(st.get("connection_mode"))
        for w in (fr, grip, body, *rows, self.status, *self.buttons.values()):
            w.bind("<Button-3>", self.menu)

        self.m = tk.Menu(self.root, tearoff=0, font=("Malgun Gothic", 9))
        self.m.add_command(label="인증서 설정 (처음 한 번)", command=self.open_setup)
        self.prewarm_var = tk.BooleanVar(value=self.prewarm)
        self.m.add_checkbutton(label="미리 열어두기 (빠른 클릭)", variable=self.prewarm_var, command=self.toggle_prewarm)
        self.m.add_command(label="지금 미리 열어두기", command=lambda: self.warm_all(True))
        self.m.add_separator()
        self.m.add_command(label="알림 키워드 바꾸기…", command=self.kw_edit)
        self.m.add_separator()
        self.m.add_command(label="위젯용 크롬 창 닫기", command=self.close_chrome)
        net = tk.Menu(self.m, tearoff=0, font=("Malgun Gothic", 9))
        self.net_items(net)
        self.m.add_cascade(label="접속 방식", menu=net)
        self.m.add_command(label="EVPN 끊기", command=self.vpn_down)
        self.m.add_command(label="위젯 끄기", command=self.quit)
        self.build_chip(fr, st)

    def toggle_fold(self, event):
        if not (0 <= event.x < self.arrow.winfo_width() and 0 <= event.y < self.arrow.winfo_height()):
            return
        self.restore_pending = False
        self.set_folded(not self.folded)
        save_state(shortcut_folded=self.folded)

    def resize_part(self, part):
        from tkinter import font
        if part.winfo_class() not in ("Frame", "Label", "Menubutton"):
            return
        if not hasattr(part, "_base_padding"):
            part._base_padding = {k: part.winfo_pixels(part.cget(k)) for k in ("padx", "pady")}
            if part.winfo_class() != "Frame":
                face = font.Font(root=self.root, font=part.cget("font")).actual()
                pt = face["size"]
                pixels = pt * self.unit * 96 / 72 if pt > 0 else -pt
                if part is self.arrow:
                    pixels = 11 * self.unit
                part._base_font = (face["family"], pixels, face["weight"])
        ratio = self.bar_percent / 100
        part.configure(**{k: round(v * ratio * self.unit) for k, v in part._base_padding.items()})
        if hasattr(part, "_base_font"):
            family, pixels, weight = part._base_font
            part.configure(font=(family, -max(1, round(pixels * ratio)), weight))
        for child in part.winfo_children():
            self.resize_part(child)

    def set_bar_percent(self, percent):
        self.bar_percent = percent if type(percent) is int and 70 <= percent <= 200 else 100
        self.resize_part(self.bar)
        self.m.entryconfigure(0, label=f"위젯 크기  {self.bar_percent}%…")
        if not self.folded and self.root.winfo_ismapped():
            self.keep_visible()

    def size_dialog(self):
        from tkinter import ttk
        original = self.bar_percent
        dialog = tk.Toplevel(self.root)
        dialog.title("바로가기 · 위젯 크기")
        dialog.attributes("-topmost", True)
        dialog.resizable(False, False)
        panel = ttk.Frame(dialog, padding=18)
        panel.pack()
        ttk.Label(panel, text="펼친 위젯 크기", font=("Malgun Gothic", 11, "bold")).pack(anchor="w")
        row = ttk.Frame(panel)
        row.pack(fill="x", pady=10)
        text = tk.StringVar(dialog, str(original))
        slider = ttk.Scale(row, from_=70, to=200, length=round(220*self.unit), value=original)
        slider.pack(side="left")
        entry = ttk.Entry(row, width=5, justify="center", textvariable=text)
        entry.pack(side="left", padx=6)
        ttk.Label(row, text="%").pack(side="left")
        hint = ttk.Label(panel, text="70~200% · 1% 단위")
        hint.pack(anchor="w")
        buttons = ttk.Frame(panel)
        buttons.pack(fill="x", pady=(14, 0))

        def close(commit=False):
            if commit:
                if save.instate(["disabled"]):
                    return
                save_state(shortcut_percent=self.bar_percent)
            else:
                self.set_bar_percent(original)
            dialog.destroy()

        def preview(*args):
            raw = text.get()
            valid = len(raw) in (2, 3) and raw.isascii() and raw.isdigit() and not raw.startswith("0") and 70 <= int(raw) <= 200
            save.configure(state="normal" if valid else "disabled")
            hint.configure(foreground="#505866" if valid else "#B91C1C")
            if valid:
                value = int(raw)
                if round(slider.get()) != value:
                    slider.set(value)
                self.set_bar_percent(value)

        ttk.Button(buttons, text="원래 크기", command=lambda: text.set("100")).pack(side="left")
        save = ttk.Button(buttons, text="저장", command=lambda: close(True))
        save.pack(side="right")
        ttk.Button(buttons, text="취소", command=close).pack(side="right", padx=6)
        slider.configure(command=lambda value: text.set(str(round(float(value)))) if text.get() != str(round(float(value))) else None)
        text.trace_add("write", preview)
        dialog.protocol("WM_DELETE_WINDOW", close)
        dialog.bind("<Escape>", lambda e: close())
        dialog.bind("<Return>", lambda e: close(True))
        dialog.update_idletasks()
        dialog.geometry("+%d+%d" % ((dialog.winfo_screenwidth()-dialog.winfo_width())//2,
                                     (dialog.winfo_screenheight()-dialog.winfo_height())//2))
        dialog.grab_set()
        entry.focus_force()
        entry.selection_range(0, "end")

    def build_chip(self, bar, st):
        self.bar = bar
        self.palette = {
            "검정": "#202024", "남색": "#182D49", "청록": "#103C3A",
            "자두색": "#412540", "갈색": "#402C24", "로즈": "#762D50",
            "하늘": "#D3E9FF", "민트": "#C5F2E3", "라벤더": "#E5DAFF",
            "크림": "#FFF1C6", "살구": "#FFDCC6", "핑크": "#FFD3E5",
        }
        name = st.get("shortcut_background", "검정")
        self.theme = tk.StringVar(value=name if name in self.palette else "검정")
        colors = tk.Menu(self.m, tearoff=0)
        self.swatches = []
        u = self.root.winfo_fpixels("1i") / 96
        w, h = round(82*u), round(17*u)
        for label, color in self.palette.items():
            swatch = tk.PhotoImage(master=self.root, width=w, height=h)
            swatch.put(color, to=(0, 0, w, h))
            self.swatches.append(swatch)
            colors.add_radiobutton(image=swatch, variable=self.theme, value=label, command=self.change_background)
        self.m.insert_cascade(0, label="배경색", menu=colors)
        self.m.insert_command(0, label="위젯 크기", command=self.size_dialog)
        self.set_bar_percent(st.get("shortcut_percent", 100))
        self.chip_layer = False
        self.chip_drag = None
        self.chip_saved = st.get("shortcut_chip")
        u = self.unit
        c = self.chip = tk.Canvas(self.root, width=round(96*u), height=round(28*u),
                                  borderwidth=0, highlightthickness=0, cursor="hand2")
        self.chip_dot = c.create_oval(10*u, 10.5*u, 17*u, 17.5*u, fill="#74B9FF", outline="")
        self.chip_title = c.create_text(48*u, 14*u, text="바로가기", fill="#F4F4F5", font=("Malgun Gothic", -round(12*u), "bold"))
        self.chip_arrow = c.create_line(86*u, 10*u, 82*u, 14*u, 86*u, 18*u, fill="#BDC3CE",
                      width=round(1.5*u), joinstyle="round", capstyle="round")
        c.bind("<ButtonPress-1>", self.chip_press)
        c.bind("<B1-Motion>", self.chip_move)
        c.bind("<ButtonRelease-1>", self.chip_release)
        c.bind("<Button-3>", self.menu)
        c.bind("<Enter>", lambda e: self.paint_chip(True))
        c.bind("<Leave>", lambda e: self.paint_chip(False))
        self.change_background(False)
        self.root.attributes("-alpha", 1.0)

    def readable(self, color):
        # 원래 색상에서 검정 또는 흰색 쪽으로 옮겨 배경과의 명암비를 확보한다.
        def luminance(rgb):
            values = [n / 255 for n in rgb]
            linear = [v/12.92 if v <= 0.04045 else ((v+0.055)/1.055)**2.4 for v in values]
            return sum(v*k for v, k in zip(linear, (0.2126, 0.7152, 0.0722)))
        rgb = [n//257 for n in self.root.winfo_rgb(color)]
        bg = luminance([n//257 for n in self.root.winfo_rgb(self.bar_bg)])
        target = 0 if bg > 0.18 else 255
        for step in range(21):
            sample = [round(v + (target-v)*step/20) for v in rgb]
            fg = luminance(sample)
            if (max(bg,fg)+0.05)/(min(bg,fg)+0.05) >= 4.5:
                break
        return "#%02x%02x%02x" % tuple(sample)

    def change_background(self, persist=True):
        self.bar_bg = self.palette[self.theme.get()]
        light = int(self.bar_bg[1:3], 16) > 160
        self.hover_bg = "#FFFFFF" if light else "#17171C"
        self.arrow_fg = "#444356" if light else "#C9CAD4"
        self.chip.itemconfigure(self.chip_dot, fill="#185599" if light else "#74B9FF")
        self.chip.itemconfigure(self.chip_title, fill="#212333" if light else "#F4F4F5")
        self.chip.itemconfigure(self.chip_arrow, fill=self.arrow_fg)
        def paint(w):
            if w.winfo_class() not in ("Frame", "Label"):
                return
            w.configure(bg=self.bar_bg)
            if w.winfo_class() == "Label":
                if w is self.arrow:
                    w.configure(fg=self.arrow_fg)
                else:
                    if not hasattr(w, "_original_color"):
                        w._original_color = w.cget("fg")
                    w.configure(fg=self.readable(w._original_color))
            for child in w.winfo_children():
                paint(child)
        paint(self.bar)
        self.bar.configure(highlightbackground=self.bar_bg)
        self.root.configure(bg=self.bar_bg)
        self.chip.configure(bg=self.bar_bg)
        self.paint_chip()
        if persist:
            save_state(shortcut_background=self.theme.get())

    def paint_chip(self, hover=False):
        if not self.folded:
            return
        bg = self.hover_bg if hover else self.bar_bg
        self.chip.configure(bg=bg)
        try:
            from PIL import Image, ImageDraw, ImageFont
            import os
            width, height = self.chip.winfo_width(), self.chip.winfo_height()
            if width < 20:
                return
            # 4배 해상도에서 그린 뒤 가장자리의 부분 투명도를 유지한다.
            image = Image.new("RGBA", (384, 112))
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle((0, 0, 383, 111), radius=32, fill=bg)
            draw.ellipse((40, 42, 67, 69), fill=self.chip.itemcget(self.chip_dot, "fill"))
            font = ImageFont.truetype(os.path.join(os.environ["WINDIR"], "Fonts", "malgunbd.ttf"), 48)
            text = "바로가기"
            x0, y0, x1, y1 = draw.textbbox((0, 0), text, font=font)
            draw.text((192-(x1+x0)//2, 56-(y1+y0)//2), text, font=font,
                      fill=self.chip.itemcget(self.chip_title, "fill"))
            draw.line([(344, 40), (328, 56), (344, 72)], fill=self.arrow_fg, width=6, joint="curve")
            pixels = image.resize((width, height), Image.Resampling.LANCZOS).convert("RGBa")
            self.present_chip(width, height, pixels.tobytes("raw", "BGRa"))
        except Exception:
            # Pillow나 합성이 지원되지 않으면 기존 Tk 버튼으로 계속 사용할 수 있다.
            self.clear_chip_layer()
            self._rgn_size = None
            self.round_corners()

    def clear_chip_layer(self):
        if not getattr(self, "chip_layer", False):
            return
        u = ctypes.windll.user32
        hwnd = wt.HWND(self.hwnd())
        u.SetWindowLongW(hwnd, -20, u.GetWindowLongW(hwnd, -20) & ~0x80000)
        self.chip_layer = False
        self._rgn_size = None
        u.RedrawWindow(hwnd, None, None, 0x485)

    def present_chip(self, width, height, pixels):
        u, g = ctypes.windll.user32, ctypes.windll.gdi32
        hwnd = wt.HWND(self.hwnd())
        if not hwnd:
            return
        g.CreateCompatibleDC.restype = wt.HDC
        g.CreateDIBSection.restype = wt.HBITMAP
        g.SelectObject.restype = wt.HANDLE
        dc = wt.HDC(g.CreateCompatibleDC(None))
        if not dc:
            raise ctypes.WinError()
        bitmap = old = None
        try:
            header = (wt.DWORD * 10)(40, width, -height, 1 | (32 << 16))
            bits = ctypes.c_void_p()
            bitmap = wt.HBITMAP(g.CreateDIBSection(dc, header, 0, ctypes.byref(bits), None, 0))
            if not bitmap or not bits.value:
                raise ctypes.WinError()
            ctypes.memmove(bits, pixels, len(pixels))
            old = wt.HANDLE(g.SelectObject(dc, bitmap))
            # A binary window region clips partially transparent corner pixels.
            u.SetWindowRgn(hwnd, None, False)
            if not self.chip_layer:
                style = u.GetWindowLongW(hwnd, -20)
                u.SetWindowLongW(hwnd, -20, style & ~0x80000)
                u.SetWindowLongW(hwnd, -20, style | 0x80000)
                self.chip_layer = True
            blend = (ctypes.c_ubyte * 4)(0, 0, 255, 1)
            size, origin = wt.SIZE(width, height), wt.POINT(0, 0)
            if not u.UpdateLayeredWindow(hwnd, None, None, ctypes.byref(size), dc,
                                         ctypes.byref(origin), 0, blend, 2):
                raise ctypes.WinError()
        finally:
            if old:
                g.SelectObject(dc, old)
            if bitmap:
                g.DeleteObject(bitmap)
            g.DeleteDC(dc)

    def chip_press(self, e):
        self.chip_drag = (e.x_root, e.y_root, self.root.winfo_x(), self.root.winfo_y())
        self.dragging = True
        self.chip_moved = False

    def chip_move(self, e):
        if not self.chip_drag:
            return
        sx, sy, x, y = self.chip_drag
        dx, dy = e.x_root - sx, e.y_root - sy
        if not self.chip_moved and max(abs(dx), abs(dy)) < 5*self.unit:
            return
        self.chip_moved = True
        self.root.geometry("+%d+%d" % (x + dx, y + dy))

    def chip_release(self, e):
        if not self.chip_drag:
            return
        self.chip_move(e)
        self.chip_drag = None
        self.dragging = False
        if self.chip_moved:
            self.keep_visible()
            self.root.update_idletasks()
            self.chip_saved = [self.root.winfo_x(), self.root.winfo_y()]
            save_state(chip_scale=self.unit, shortcut_chip=self.chip_saved)
        else:
            self.set_folded(False)
            save_state(shortcut_folded=False)

    def set_folded(self, folded):
        if self.folded == folded:
            return
        self.root.update_idletasks()
        right = self.root.winfo_x() + self.root.winfo_width()
        center = self.root.winfo_y() + self.root.winfo_height() // 2
        self.folded = folded
        if folded:
            self.bar.pack_forget()
            self.chip.pack()
        else:
            self.clear_chip_layer()
            self.chip.pack_forget()
            self.bar.pack()
        self.root.update_idletasks()
        x = right - self.root.winfo_width()
        y = center - self.root.winfo_height() // 2
        if folded and isinstance(self.chip_saved, list) and len(self.chip_saved) == 2 and all(isinstance(n, int) for n in self.chip_saved):
            x, y = self.chip_saved
        self.root.geometry("+%d+%d" % (x, y))
        self.root.update_idletasks()
        self.dragging = True
        try:
            self.keep_visible()
            self.root.update_idletasks()
        finally:
            self.dragging = False
        if folded:
            self.paint_chip()
        else:
            self.chip_saved = None
            save_state(bar_scale=self.unit, x=self.root.winfo_x(), y=self.root.winfo_y(), shortcut_chip=None)

    # ── 끌기 ──
    def position_state(self):
        st = load_state().copy()
        # 기존 좌표는 96 DPI 기준이다. 접힌 위치와 펼친 위치는 별개로 보정한다.
        for key in ("x", "y"):
            if key in st:
                st[key] = round(st[key] * self.unit / (st.get("bar_scale") or 1))
        chip = st.get("shortcut_chip")
        if isinstance(chip, list) and len(chip) == 2 and all(isinstance(n, int) for n in chip):
            st["shortcut_chip"] = [round(n * self.unit / (st.get("chip_scale") or 1)) for n in chip]
        return st

    def bind_move(self, widget, action=None):
        # 일반 버튼은 놓을 때만 실행한다. Tk의 기본 Menubutton 동작도 누르는 동안 보류한다.
        widget.bind("<ButtonPress-1>", lambda e: self.press(e, action))
        widget.bind("<B1-Motion>", self.drag)
        widget.bind("<ButtonRelease-1>", self.release)

    def press(self, e, action=None):
        self.dragging = True
        self.moved = False
        self.pending_click = action
        self.sx, self.sy = e.x_root, e.y_root
        self.wx, self.wy = self.root.winfo_x(), self.root.winfo_y()
        return "break"

    def drag(self, e):
        if not self.dragging:
            return "break"
        dx, dy = e.x_root - self.sx, e.y_root - self.sy
        if not self.moved and max(abs(dx), abs(dy)) < 4*self.unit:
            return "break"
        self.moved = True
        self.pending_click = None
        self.root.geometry("+%d+%d" % (self.wx + dx, self.wy + dy))
        return "break"

    def release(self, e):
        if not self.dragging:
            return "break"
        self.drag(e)
        action = self.pending_click
        self.pending_click = None
        self.dragging = False
        if self.moved:
            self.root.update_idletasks()
            save_state(bar_scale=self.unit, x=self.root.winfo_x(), y=self.root.winfo_y())
            self.keep_visible()
            self.root.update_idletasks()
            save_state(bar_scale=self.unit, x=self.root.winfo_x(), y=self.root.winfo_y())
        elif action and 0 <= e.x < e.widget.winfo_width() and 0 <= e.y < e.widget.winfo_height():
            action(e)
        return "break"

    # ── 안 보이게 되지 않게 ──
    def hwnd(self):
        try:
            return int(self.root.wm_frame(), 16)
        except Exception:
            return 0

    def keep_visible(self, raise_=False):
        """최소화·숨김이면 다시 보이게, 화면 밖이면 안으로, 맨 위(topmost)가 풀렸으면 다시. raise_=True 면 맨 앞으로 꺼낸다.
        저장해 둔 자리는 바꾸지 않는다 — 프로젝터를 잠깐 뺀 것 때문에 선생님이 정한 자리를 잃지 않게 (끌어서 놓을 때만 저장)."""
        try:
            u = ctypes.windll.user32
            h = self.hwnd()
            if self.root.state() != "normal" or (h and (not u.IsWindowVisible(h) or u.IsIconic(h))):
                self.root.deiconify()
                log_line("widget  숨어 있던 위젯을 다시 보이게 함 (state=%s)" % self.root.state())
            self.root.update_idletasks()
            x, y = self.root.winfo_x(), self.root.winfo_y()
            w, hh = self.root.winfo_width(), self.root.winfo_height()
            # 11/10: 켤 때 왼쪽 모니터가 늦게 잡혀 위젯이 큰 화면으로 밀려난 채 남았다 — 저장한 자리가 다시 화면 안이 되면 돌아간다
            st = self.position_state()
            if not self.folded and not getattr(self, "dragging", False) and "x" in st and "y" in st and (x, y) != (st["x"], st["y"]) \
                    and fit_on_screen(st["x"], st["y"], w, hh) == (st["x"], st["y"]):
                self.root.geometry("+%d+%d" % (st["x"], st["y"]))
                log_line("widget  저장한 자리(%d,%d)가 다시 화면 안 → 돌아감" % (st["x"], st["y"]))
                x, y = st["x"], st["y"]
            nx, ny = fit_on_screen(x, y, w, hh)
            if (nx, ny) != (x, y):
                self.root.geometry("+%d+%d" % (nx, ny))
                log_line("widget  화면 밖(%d,%d) → 안(%d,%d)으로 옮김" % (x, y, nx, ny))
            if h and (raise_ or not (u.GetWindowLongW(h, -20) & 0x8)):    # -20 = GWL_EXSTYLE, 8 = WS_EX_TOPMOST
                self.root.attributes("-topmost", True)
                u.SetWindowPos(wt.HWND(h), wt.HWND(-1), 0, 0, 0, 0, 0x0013)   # HWND_TOPMOST · NOSIZE|NOMOVE|NOACTIVATE
        except Exception as e:
            log_line("widget  keep_visible 오류 %r" % e)

    def round_corners(self):
        """사용량 위젯(usage-widget.ps1 의 Region, 지름 14)처럼 모서리를 둥글게 자른다. 크기가 바뀔 때만 다시 자른다."""
        try:
            self.root.update_idletasks()
            w, h = self.root.winfo_width(), self.root.winfo_height()
            hw = self.hwnd()
            if self.folded and getattr(self, "chip_layer", False):
                self._rgn_size = None
                return
            if not hw or w < 20 or (w, h) == self._rgn_size:
                return
            g = ctypes.windll.gdi32
            g.CreateRoundRectRgn.restype = wt.HRGN
            diameter = round((16 if self.folded else 14)*self.unit)
            rgn = g.CreateRoundRectRgn(0, 0, w + 1, h + 1, diameter, diameter)
            ctypes.windll.user32.SetWindowRgn(wt.HWND(hw), wt.HRGN(rgn), True)   # 영역은 창이 가져간다 — 지우지 않는다
            self._rgn_size = (w, h)
        except Exception as e:
            log_line("widget  둥근 모서리 오류 %r" % e)

    def come_back(self):
        """바로가기를 또 눌렀다 — 숨었든 화면 밖이든 앞으로 꺼내고 «여기 있어요» 라고 알린다."""
        if self.folded or self.restore_pending:
            self.restore_pending = False
            self.set_folded(False)
            save_state(shortcut_folded=False)
        self.keep_visible(raise_=True)
        self.say("여기 있어요!", "#2f7d4f", 3000)
        log_line("widget  바로가기를 다시 눌러 앞으로 꺼냄")

    def menu(self, e):
        self.m.tk_popup(e.x_root, e.y_root)

    # ── 말풍선 ──
    def show_status(self, text, color):
        """상태 글자는 있을 때만 막대에 붙인다 (없을 땐 빼서 단추만 남게)."""
        if text:
            self.status._original_color = bar_color(color)
            self.status.configure(text=text, fg=self.readable(self.status._original_color))
            if not self.status.winfo_ismapped():
                self.status.pack(anchor="w", fill="x", pady=(0, 4))
        else:
            self.status.configure(text="")
            self.status.pack_forget()

    def say(self, text, color=INK, ms=4000):
        self.show_status(text, color)
        self.root.after(ms, lambda: self.show_status("", color) if self.status.cget("text") == text else None)

    def tick(self):
        if self.busy:
            dots = "." * (int(time.time() * 2) % 3 + 1)
            self.show_status(self.busy + dots, "#8a7a68")
        k = ctypes.windll.kernel32
        if self.ev_show and k.WaitForSingleObject(wt.HANDLE(self.ev_show), 0) == 0:
            self.come_back()
            k.SetEvent(wt.HANDLE(self.ev_ack))
        self.ticks += 1
        if self.ticks % GUARD_EVERY == 0 and not self.dragging:
            self.keep_visible()
        self.root.after(400, self.tick)

    # ── 엔진 부르기 ──
    def run(self, site, cmd, extra=(), what=None, on_step=None, out=None):
        t0 = time.time()
        seen, last = [], ""
        with self.locks["kw" if cmd == "kw" else site]:
            p = subprocess.Popen([str(PY), "-X", "utf8", str(ENGINE), site, cmd, *extra], stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                 env=ENV, cwd=str(HERE), creationflags=NO_WINDOW)
            try:
                ctypes.windll.user32.AllowSetForegroundWindow(p.pid)   # 클릭을 받은 건 위젯 — 창 꺼낼 권한을 넘긴다
            except Exception:
                pass
            for line in p.stdout:
                line = line.strip()
                seen.append(line)
                if line.startswith("STEP ") and on_step:
                    on_step(line[5:].split("  (")[0])
                elif line.startswith(("READY", "FAIL", "CLOSED")):
                    last = line
            p.wait()
        if out is not None:
            out.extend(seen)
        log(what or "%s %s" % (site, cmd), seen, t0)
        return last

    # ── 구글 드라이브 다시 켜기 ──
    def gdrive_restart(self):
        self.busy = "드라이브 다시 켜는 중"

        def running():
            out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq GoogleDriveFS.exe", "/NH"], capture_output=True,
                                 text=True, encoding="mbcs", errors="replace", creationflags=NO_WINDOW).stdout
            return "GoogleDriveFS.exe" in out

        def exe():
            # 버전 폴더(예: 133.0.2.0) 중 가장 높은 것 — 드라이브가 스스로 업데이트하면 폴더 이름이 바뀐다
            vers = [d for d in GDRIVE_DIR.glob("*") if (d / "GoogleDriveFS.exe").exists()]
            key = lambda d: [int(x) if x.isdigit() else 0 for x in d.name.split(".")]
            return (max(vers, key=key) / "GoogleDriveFS.exe") if vers else None

        def fn():
            t0 = time.time()
            msg, color = "", "#c0392b"
            try:
                path = exe()
                if not path:
                    msg = "앗, 구글 드라이브 프로그램을 못 찾았어요"
                    return
                if running():
                    subprocess.run(["taskkill", "/IM", "GoogleDriveFS.exe", "/T"], capture_output=True, creationflags=NO_WINDOW)
                    for _ in range(16):              # 스스로 닫히기를 8초까지 기다린다
                        time.sleep(0.5)
                        if not running():
                            break
                    else:                            # 트레이 앱이라 안 닫히면 강제로 (켜질 때 하던 일을 이어서 한다)
                        subprocess.run(["taskkill", "/IM", "GoogleDriveFS.exe", "/T", "/F"], capture_output=True, creationflags=NO_WINDOW)
                        time.sleep(2)
                subprocess.Popen([str(path)], cwd=str(path.parent), creationflags=0x00000008)   # DETACHED_PROCESS — 위젯을 꺼도 드라이브는 산다
                for _ in range(20):
                    time.sleep(0.5)
                    if running():
                        msg, color = "드라이브 다시 켰어요 — 1~2분 뒤 바뀐 내용이 들어와요", "#2f7d4f"
                        break
                else:
                    msg = "앗, 드라이브가 다시 안 켜졌어요 — 시작 메뉴에서 Google Drive 를 눌러 주세요"
            except Exception as e:
                msg = "앗, 드라이브 다시 켜기 실패: %s" % type(e).__name__
            finally:
                self.busy = None
                log_line("gdrive  restart  %.1fs  %s" % (time.time() - t0, msg))
                self.root.after(0, self.say, msg, color, 8000)
        threading.Thread(target=fn, daemon=True).start()

    # ── EVPN ── (EVPN 으로 들어가는 PC 만. 랜선 업무망·EVPN 없는 PC 에서는 엔진이 바로 «됨»)
    def net_items(self, menu):
        for label, value in (("자동  ·  랜선은 바로, 와이파이는 EVPN", "auto"), ("업무망  ·  바로 접속", "direct"),
                             ("업무망 밖  ·  EVPN 자동 접속", "evpn")):
            menu.add_radiobutton(label=label, variable=self.net_choice, value=value, command=self.net_select)

    def net_show(self, mode):
        """고른 접속 방식을 엔진에 넘긴다. 고른 적이 없으면 «자동» (랜선 = 바로, 와이파이 = EVPN)."""
        self.net_mode = mode if mode in ("direct", "evpn") else "auto"
        ENV["NEIS_WIDGET_CONNECTION"] = self.net_mode
        self.net_choice.set(self.net_mode)

    @staticmethod
    def net_has_evpn():
        try:
            import evpn
            return bool(evpn._cfg().get("widget_evpn") is not False and evpn.helper_installed())
        except Exception:
            return False

    def net_select(self):
        new = self.net_choice.get()
        old = self.net_mode
        if self.busy or any(self.locks[k].locked() for k in self.locks if k != "kw"):
            self.net_choice.set(old)
            self.say("진행 중인 작업이 끝난 뒤 바꿔 주세요", "#c0392b", 6000)
            return
        if new == "evpn" and not self.net_has_evpn():
            self.net_choice.set(old)
            self.say("EVPN 준비가 아직이에요 — AI에게 «EVPN 준비해 줘» 라고 해 주세요", "#c0392b", 9000)
            return
        try:
            save_state(connection_mode=new)
        except OSError:
            self.net_choice.set(old)
            self.say("접속 방식을 저장하지 못했어요", "#c0392b", 6000)
            return
        self.net_show(new)
        self.say({"auto": "랜선이면 바로, 와이파이면 EVPN으로 접속해요", "evpn": "단추를 누르면 필요할 때 EVPN에 연결해요",
                  "direct": "EVPN 없이 업무망으로 바로 접속해요"}[new])

    def vpn_up(self):
        """나이스·에듀파인 작업 전에 부른다. (True, "") 이면 가도 됨, (False, 이유) 면 멈춘다."""
        last = self.run("vpn", "up", what="vpn up", on_step=lambda s: setattr(self, "busy", s))
        return last.startswith("READY"), last[5:] or "EVPN 연결 실패"

    def vpn_down(self):
        def fn():
            last = self.run("vpn", "down", what="vpn down")
            if last.startswith("READY"):
                self.root.after(0, self.say, "EVPN 끊었어요")
            else:
                self.root.after(0, self.say, "앗, " + (last[5:] or "EVPN 이 안 끊겼어요"), "#c0392b", 10000)
        threading.Thread(target=fn, daemon=True).start()

    def quit(self):
        """위젯 끄기 — 위젯이 붙인 EVPN 이면 끊고 끈다 (선생님이 직접 붙인 건 그대로 둔다)."""
        self.say("끄는 중…", INK, 60000)

        def fn():
            try:
                self.run("vpn", "down", ["--only-ours"], what="vpn down (위젯 끄기)")
            finally:
                self.root.after(0, self.root.destroy)
        threading.Thread(target=fn, daemon=True).start()

    def request_click(self, site, cmd, text):
        """입력창은 바로 열고, 즉시 실행할 작업은 먼저 확인한다."""
        if self.busy:
            return
        previous = getattr(self, "_pending_action", None)
        if previous is not None and previous.winfo_exists():
            previous.destroy()
        if cmd == "form":
            self.open_form(site, lambda: self.click(site, cmd, text))
            return
        self.hide_forms()

        tip, frame = self.popup(f"‘{text}’ 작업을 실행할까요?")
        self._pending_action = tip

        def finish(run=False):
            if self._pending_action is not tip or not tip.winfo_exists():
                return
            self._pending_action = None
            tip.destroy()
            if run and not self.busy:
                self.click(site, cmd, text)

        row = tk.Frame(frame, bg=BG)
        row.pack(pady=(0, 10))
        cancel = tk.Button(row, text="취소", command=finish, padx=12)
        cancel.pack(side="left", padx=5)
        tk.Button(row, text="실행", command=lambda: finish(True), padx=12,
                  bg="#1769aa", fg="white").pack(side="left", padx=5)
        tip.bind("<Escape>", lambda event: finish())
        tip.protocol("WM_DELETE_WINDOW", finish)
        self.place_tip(tip)
        cancel.focus_set()

    def hide_forms(self, keep=None):
        """열려 있는 입력창을 숨긴다 (적던 내용은 남는다)."""
        forms = self.__dict__.setdefault("_forms", {})
        for name, (tip, _) in list(forms.items()):
            if not tip.winfo_exists():
                del forms[name]
            elif name != keep and tip.state() != "withdrawn":
                tip.withdraw()
                forms[name] = (tip, time.time())

    def open_form(self, name, build):
        """입력창(복무·출장·품의…)은 한 번에 하나만 보인다. 다른 단추를 누르면 앞 창은 숨고, 그 단추를 다시 누르면 적던 그대로 나온다.
        숨긴 지 10분이 넘었으면 새로 연다 — 날짜·시각이 옛것인 채 올라가지 않게."""
        self.hide_forms(keep=name)
        tip, hidden = self._forms.get(name, (None, 0))
        if tip is not None:
            if tip.state() != "withdrawn" or time.time() - hidden < 600:
                tip.deiconify()
                self.place_tip(tip)
                tip.lift()
                return
            tip.destroy()
            del self._forms[name]
        self._last_popup = None
        build()
        if self._last_popup is not None:
            self._forms[name] = (self._last_popup, 0)

    def click(self, site, cmd, text):
        if self.busy:
            return
        if site == "gdrive":                     # 인증서 설정과 상관없다
            self.gdrive_restart()
            return
        if site == "gcal":                       # 인증서 설정과 상관없다
            url = cfg().get("calendar_url") or GCAL_URL
            try:
                os.startfile(url)                # 기본 브라우저 — 위젯용 크롬(나이스·에듀파인)이 아니라 평소 쓰는 창
                self.say("캘린더를 열었어요", "#1a73e8", 3000)
            except Exception as e:
                self.say("앗, 캘린더를 못 열었어요: %s" % type(e).__name__, "#c0392b", 8000)
            log_line("gcal  open  %s" % url)
            return
        if site == "poster":                     # 구글 드라이브만 쓴다 — 나이스 인증서 설정과 상관없다
            self.poster_form()
            return
        if not configured():
            self.say("먼저 오른쪽 클릭 → 인증서 설정", "#c0392b", 6000)
            return
        if site == "inspect":
            self.inspect_check()
            return
        if site == "bokmu":
            self.bokmu_form()
            return
        if site == "trip":
            self.trip_form()
            return
        if site == "punui":
            self.punui_form()
            return
        self.busy = text + " 여는 중"

        def fn():
            try:
                last = self.run(site, cmd, what="click " + text, on_step=lambda s: setattr(self, "busy", s))
            finally:
                self.busy = None
            if last.startswith("READY"):
                self.root.after(0, self.say, "짠! 열렸어요", "#2f7d4f")
                if site == "edufine" and time.time() - getattr(self, "kw_at", 0) > 120:
                    threading.Thread(target=self.kw_check, daemon=True).start()   # 방금 로그인했으면 바로 숫자를 채운다
            else:
                self.root.after(0, self.say, "앗, 실패: " + (last[5:] or "알 수 없는 오류"), "#c0392b", 10000)
        threading.Thread(target=fn, daemon=True).start()

    # ── 검수 (물품 검사검수) ──
    def run_inspect(self, go):
        """edufine_inspect.py 를 돌려 RESULT_JSON 을 돌려준다. 자기 크롬(chrome_profile_edufine)을 띄우므로 창이 보인다."""
        ok, why = self.vpn_up()
        if not ok:
            log_line("inspect 멈춤: " + why)
            return None
        t0 = time.time()
        args = [str(PY), "-X", "utf8", str(INSPECT)] + (["--go"] if go else [])
        with self.locks["inspect"]:
            p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               env=ENV, cwd=str(INSPECT.parent), creationflags=NO_WINDOW, timeout=900)
        lines = (p.stdout or "").splitlines() + (p.stderr or "").splitlines()
        res = next((ln[12:] for ln in reversed(lines) if ln.startswith("RESULT_JSON=")), "")
        log("inspect" + (" --go" if go else ""), ["READY " + res[:80] if res else "FAIL " + " ".join(lines[-3:])[:120]], t0)
        try:
            return json.loads(res)
        except Exception:
            return None

    def inspect_check(self):
        self.busy = "검수 대기 조회 중"

        def fn():
            try:
                r = self.run_inspect(False)
            finally:
                self.busy = None
            if r is None:
                self.root.after(0, self.say, "앗, 검수 목록을 못 읽었어요 (widget.log 참고)", "#c0392b", 10000)
                return
            pend = r.get("대기", [])
            if not pend:
                self.root.after(0, self.say, "검수 대기 0건 — 할 게 없어요", "#2f7d4f", 6000)
                return
            text = "검수 대기 %d건\n\n" % len(pend) + "\n".join(
                "• %s  %s  (요청 %s · 완료요구 %s)" % (x.get("계약번호", ""), x.get("계약명", ""), x.get("요청일자", ""), x.get("완료요구일", ""))
                for x in pend) + "\n\n[등록하기]를 누르면 위 건을 모두 검사검수 등록합니다. 되돌리기 어렵습니다."
            self.root.after(0, self.confirm, text, "등록하기", self.inspect_go)
        threading.Thread(target=fn, daemon=True).start()

    def inspect_go(self):
        self.busy = "검수 등록 중"

        def fn():
            try:
                r = self.run_inspect(True)
            finally:
                self.busy = None
            if r is None:
                self.root.after(0, self.say, "앗, 검수 등록 결과를 못 받았어요 (widget.log 참고)", "#c0392b", 10000)
                return
            done = r.get("처리", [])
            ok = sum(1 for x in done if x.get("성공"))
            bad = [x for x in done if not x.get("성공")]
            msg = "검수 등록 끝 — 성공 %d건" % ok + ("\n실패 %d건:\n" % len(bad) + "\n".join("• %s %s" % (x.get("계약번호", ""), x.get("오류", "")[:80]) for x in bad) if bad else "")
            self.root.after(0, self.info, msg)
        threading.Thread(target=fn, daemon=True).start()

    # ── 포스터 (층 게시판 구글 드라이브 업로드) ──
    def poster_form(self):
        """저장해 둔 포스터를 골라 1~4층 폴더에 올린다. 포스터를 만드는 건 클로드 몫 — 여기는 올리기만 한다."""
        from tkinter import ttk, filedialog
        if str(HERE.parent) not in sys.path:
            sys.path.insert(0, str(HERE.parent))
        import drive_upload
        try:
            pc = json.loads(POSTER_CFG.read_text(encoding="utf-8-sig"))
        except Exception:
            pc = {}
        if not pc.get("drive_parent_id") or not pc.get("token_path"):
            self.poster_link_form(pc)            # 처음 한 번 — 선생님이 폴더 링크를 직접 붙여 넣는다
            return
        exts = (".png", ".pdf", ".jpg", ".jpeg")
        out_dir = Path(pc.get("output_dir") or "")
        files = []
        if out_dir.is_dir():
            files = sorted((p for p in out_dir.iterdir() if p.suffix.lower() in exts), key=lambda p: p.stat().st_mtime, reverse=True)
        tip, fr = self.popup("포스터 올리기 — 저장해 둔 포스터를 골라 층 폴더에 올립니다. [미리보기]는 올리지 않고 이름과 층만 확인합니다")
        g = tk.Frame(fr, bg=BG)
        g.pack(padx=12, pady=(0, 6), anchor="w")
        f = ("Malgun Gothic", 9)
        paths = {p.name: p for p in files}
        v_file = tk.StringVar(value=files[0].name if files else "")
        v_title, v_end, v_name = tk.StringVar(value=""), tk.StringVar(value=""), tk.StringVar(value="")
        floors = pc.get("floors") or ["1층", "2층", "3층", "4층"]
        v_fl = {fl: tk.BooleanVar(value=False) for fl in floors}

        def guess_title():
            s = Path(v_file.get()).stem
            for junk in ("_포스터_초안", "_초안", "_포스터", "포스터"):
                s = s.replace(junk, "")
            return s.strip("_ ")

        def refresh(*_):
            p, t = paths.get(v_file.get()), v_title.get().strip()
            if not p or not t:
                v_name.set("올라갈 이름: (포스터와 제목을 정하면 보여요)")
                return
            try:
                d = datetime.strptime(v_end.get(), "%Y-%m-%d").date() if v_end.get() else None
                v_name.set("올라갈 이름: " + drive_upload.make_name(t, p.suffix.lower(), datetime.now().date(), d))
            except Exception:
                v_name.set("")

        def label(r, text):
            tk.Label(g, text=text, bg=BG, fg=INK, font=f).grid(row=r, column=0, sticky="nw", pady=2)
        label(0, "포스터")
        ff = tk.Frame(g, bg=BG); ff.grid(row=0, column=1, sticky="w", padx=(8, 0), pady=2)
        cb = ttk.Combobox(ff, textvariable=v_file, values=list(paths), state="readonly", width=38, font=f)
        cb.pack(side="left")

        def browse():
            p = filedialog.askopenfilename(parent=tip, initialdir=str(out_dir) if out_dir.is_dir() else None,
                                           filetypes=[("포스터", "*.png *.pdf *.jpg *.jpeg")])
            if p:
                paths[Path(p).name] = Path(p)
                cb["values"] = list(paths)
                v_file.set(Path(p).name)
                v_title.set(guess_title())
        tk.Button(ff, text="찾아보기", font=f, relief="groove", command=browse).pack(side="left", padx=(6, 0))
        cb.bind("<<ComboboxSelected>>", lambda e: v_title.set(guess_title()))
        label(1, "제목")
        e_title = tk.Entry(g, textvariable=v_title, font=f, width=36)
        e_title.grid(row=1, column=1, sticky="w", padx=(8, 0), pady=2)
        label(2, "공문 마감일")
        df = tk.Frame(g, bg=BG); df.grid(row=2, column=1, sticky="w", padx=(8, 0), pady=2)
        self.date_button(tip, df, v_end, empty_text="없으면 그대로 (만든 날 + 1개월)")
        label(3, "올릴 층")
        pf = tk.Frame(g, bg=BG); pf.grid(row=3, column=1, sticky="w", padx=(8, 0))
        for fl in floors:
            tk.Checkbutton(pf, text=fl, variable=v_fl[fl], bg=BG, font=f, activebackground=BG).pack(side="left")
        tk.Label(g, textvariable=v_name, bg=BG, fg="#8a7a68", font=("Malgun Gothic", 8), justify="left",
                 wraplength=420).grid(row=4, column=0, columnspan=2, sticky="w", pady=(4, 0))
        v_title.set(guess_title())
        for v in (v_file, v_title, v_end):
            v.trace_add("write", refresh)
        refresh()
        e_title.focus_set()
        btns = tk.Frame(fr, bg=BG)
        btns.pack(pady=(0, 10))

        def go(upload):
            self.poster_run(tip, paths.get(v_file.get()), v_title.get().strip(), v_end.get().strip(),
                            [fl for fl in floors if v_fl[fl].get()], upload)
        tk.Button(btns, text="미리보기", font=f, relief="groove", padx=10, command=lambda: go(False)).pack(side="left", padx=4)
        tk.Button(btns, text="올리기", font=("Malgun Gothic", 9, "bold"), bg="#d97706", fg="white", relief="flat", padx=12,
                  command=lambda: go(True)).pack(side="left", padx=4)
        tk.Button(btns, text="폴더 열기", font=f, relief="flat", padx=8,
                  command=lambda: out_dir.is_dir() and os.startfile(str(out_dir))).pack(side="left", padx=4)
        tk.Button(btns, text="드라이브 연결 바꾸기", font=f, relief="flat", padx=8,
                  command=lambda: (tip.destroy(), self.poster_link_form(pc))).pack(side="left", padx=4)
        tk.Button(btns, text="닫기", font=f, relief="flat", padx=10, command=tip.destroy).pack(side="left", padx=4)

    def poster_link_form(self, pc):
        """층 폴더 링크 연결. 링크를 아는 사람은 누구나 고칠 수 있으므로 글자를 가리고, 기록·명령줄에 남기지 않는다."""
        from tkinter import filedialog
        again = bool(pc.get("drive_parent_id"))
        tip, fr = self.popup("포스터 폴더 %s — 1층·2층… 폴더가 들어 있는 구글 드라이브 폴더의 링크를 붙여 넣으세요. "
                             "링크는 이 컴퓨터에만 저장되고 화면에는 가려집니다. AI 대화창에는 붙여 넣지 마세요."
                             % ("연결 바꾸기" if again else "연결 (처음 한 번)"))
        f = ("Malgun Gothic", 9)
        g = tk.Frame(fr, bg=BG)
        g.pack(padx=12, pady=(0, 6), anchor="w")
        v_link = tk.StringVar(value="")
        v_out = tk.StringVar(value=pc.get("output_dir") or os.path.join(os.path.expanduser("~"), "Documents", "포스터"))
        v_msg = tk.StringVar(value="")
        tk.Label(g, text="폴더 링크", bg=BG, fg=INK, font=f).grid(row=0, column=0, sticky="w", pady=3)
        e_link = tk.Entry(g, textvariable=v_link, show="•", font=f, width=36)
        e_link.grid(row=0, column=1, sticky="w", padx=(8, 0), pady=3)

        def paste():
            try:
                v_link.set(self.root.clipboard_get().strip())
            except tk.TclError:
                v_msg.set("복사해 둔 링크가 없어요. 드라이브에서 링크를 먼저 복사해 주세요.")
        tk.Button(g, text="붙여넣기", font=f, relief="groove", command=paste).grid(row=0, column=2, padx=(6, 0))
        tk.Label(g, text="포스터 저장 폴더", bg=BG, fg=INK, font=f).grid(row=1, column=0, sticky="w", pady=3)
        tk.Entry(g, textvariable=v_out, font=f, width=36, state="readonly").grid(row=1, column=1, sticky="w", padx=(8, 0), pady=3)

        def pick():
            d = filedialog.askdirectory(parent=tip, title="완성된 포스터를 저장할 폴더")
            if d:
                v_out.set(d)
        tk.Button(g, text="찾아보기", font=f, relief="groove", command=pick).grid(row=1, column=2, padx=(6, 0))
        tk.Label(g, textvariable=v_msg, bg=BG, fg="#c0392b", font=f, justify="left", wraplength=420).grid(
            row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))
        btns = tk.Frame(fr, bg=BG)
        btns.pack(pady=(0, 10))

        def done(res):
            if not tip.winfo_exists():
                return
            ok_btn.config(state="normal")
            if res.get("connected"):
                v_link.set("")
                tip.destroy()
                self.info("연결됐어요 ✔\n\n찾은 폴더: %s\n이제 [포스터]를 누르면 바로 올릴 수 있어요." % ", ".join(res.get("floors", [])))
            else:
                v_msg.set(res.get("error") or "연결하지 못했어요. 잠시 뒤 다시 해 주세요.")

        def go(_e=None):
            if str(ok_btn["state"]) == "disabled":
                return
            if not v_link.get().strip():
                v_msg.set("폴더 링크를 붙여 넣어 주세요.")
                return
            ok_btn.config(state="disabled")
            v_msg.set("폴더를 확인하는 중이에요…")
            data = json.dumps({"link": v_link.get(), "output_dir": v_out.get()}).encode("utf-8")

            def fn():
                t0 = time.time()
                try:
                    p = subprocess.run([str(PY), "-X", "utf8", str(POSTER_UP), "--연결"], input=data, capture_output=True,
                                       env=ENV, cwd=str(POSTER_UP.parent), creationflags=NO_WINDOW, timeout=90)
                    out = p.stdout.decode("utf-8", "replace").splitlines()
                    res = next((json.loads(ln[12:]) for ln in reversed(out) if ln.startswith("RESULT_JSON ")), {})
                except Exception:
                    res = {}
                log("poster link", ["READY 연결됨" if res.get("connected") else "FAIL 연결 안 됨"], t0)
                self.root.after(0, done, res)
            threading.Thread(target=fn, daemon=True).start()
        ok_btn = tk.Button(btns, text="확인하고 연결", font=("Malgun Gothic", 9, "bold"), bg="#d97706", fg="white",
                           relief="flat", padx=12, command=go)
        ok_btn.pack(side="left", padx=4)
        tk.Button(btns, text="닫기", font=f, relief="flat", padx=10, command=tip.destroy).pack(side="left", padx=4)
        e_link.bind("<Return>", go)
        e_link.focus_set()

    def poster_run(self, tip, path, title, end_d, floors, upload):
        if not path or not Path(path).is_file():
            self.say("올릴 포스터를 골라 주세요", "#c0392b", 5000); return
        if not title:
            self.say("제목을 적어 주세요", "#c0392b", 5000); return
        if not floors:
            self.say("올릴 층을 하나 이상 골라 주세요", "#c0392b", 5000); return
        if self.busy:
            return
        args = [str(PY), "-X", "utf8", str(POSTER_UP), str(path), "--제목", title, "--층", *[fl.replace("층", "") for fl in floors]]
        if end_d:
            args += ["--마감", end_d]
        if upload:
            args.append("--올리기")
            tip.destroy()
        self.busy = "포스터 올리는 중" if upload else "포스터 미리보기 중"

        def fn():
            t0 = time.time()
            try:
                with self.locks["poster"]:
                    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                       env=ENV, cwd=str(POSTER_UP.parent), creationflags=NO_WINDOW, timeout=300)
                out = [ln for ln in ((p.stdout or "") + "\n" + (p.stderr or "")).splitlines() if ln.strip()]
                res = next((json.loads(ln[12:]) for ln in reversed(out) if ln.startswith("RESULT_JSON ")), None)
            except Exception as e:
                out, res = [str(e)], None
            self.busy = None
            if res and res.get("error"):
                log("poster", ["FAIL " + res["error"][:120]], t0)
                self.root.after(0, self.info, "앗, 포스터를 못 올렸어요 (잘못하신 게 아닙니다).\n\n" + res["error"])
                return
            if not res:
                log("poster", ["FAIL " + " / ".join(out[-3:])[:200]], t0)
                why = "인터넷 보안 인증서 문제로 구글에 못 들어갔어요" if any("CERTIFICATE_VERIFY_FAILED" in ln for ln in out) else \
                    "\n".join(out[-3:])[:300]
                self.root.after(0, self.info, "앗, 포스터를 못 올렸어요 (잘못하신 게 아닙니다).\n\n" + why)
                return
            names = {"완료": "올라갔어요 ✔", "건너뜀": "같은 이름이 이미 있어 건너뜀", "확인실패": "올렸는데 확인을 못 했어요 — 드라이브를 직접 보세요",
                     "미리보기": "올릴 예정 (아직 안 올림)"}
            lines = ["• %s — %s" % (fl, names.get(st, st)) for fl, st in res.get("results", [])]
            log("poster%s" % (" up" if upload else " dry"), ["READY " + ",".join(fl + ":" + st for fl, st in res.get("results", []))], t0)
            head = ("포스터 올리기 끝" if upload else "미리보기 (올리지 않았어요)") + "\n" + res.get("name", "")
            self.root.after(0, self.info, head + "\n\n" + "\n".join(lines))
        threading.Thread(target=fn, daemon=True).start()

    # ── 복무 (근무상황 상신) ──
    def bokmu_form(self):
        c = cfg()
        now = round5(datetime.now().strftime("%H:%M"))
        end_default = c.get("work_end") or "16:20"
        tip, fr = self.popup("복무 상신 — 고르고 [상신]을 누르면 나이스에 승인요청까지 올립니다")
        g = tk.Frame(fr, bg=BG)
        g.pack(padx=12, pady=(0, 6), anchor="w")
        kind = tk.StringVar(value="조퇴")
        v_date = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        v_start = tk.StringVar(value=now)
        v_end = tk.StringVar(value=end_default)
        v_reason = tk.StringVar(value="")
        v_contact = tk.StringVar(value=c.get("contact", ""))
        v_line = tk.StringVar(value=c.get("approval_line", ""))
        f = ("Malgun Gothic", 9)

        def row(r, label, var, width=12):
            tk.Label(g, text=label, bg=BG, fg=INK, font=f).grid(row=r, column=0, sticky="w", pady=2)
            e = tk.Entry(g, textvariable=var, font=f, width=width)
            e.grid(row=r, column=1, sticky="w", padx=(8, 0), pady=2)
            return e
        tk.Label(g, text="종류", bg=BG, fg=INK, font=f).grid(row=0, column=0, sticky="w", pady=2)
        kinds = tk.Frame(g, bg=BG)
        kinds.grid(row=0, column=1, sticky="w", padx=(8, 0))
        for i, k in enumerate(BOKMU_TYPES):      # 한 줄에 셋 — 한 줄로 늘어놓으면 창 밖으로 나간다
            tk.Radiobutton(kinds, text=k, variable=kind, value=k, bg=BG, font=f, activebackground=BG, width=7, anchor="w").grid(row=i // 3, column=i % 3, sticky="w")
        # 날짜 — 치지 않고 단추를 눌러 달력에서 고른다
        tk.Label(g, text="날짜", bg=BG, fg=INK, font=f).grid(row=1, column=0, sticky="nw", pady=2)
        df = tk.Frame(g, bg=BG)
        df.grid(row=1, column=1, sticky="w", padx=(8, 0), pady=2)
        self.date_button(tip, df, v_date)
        # 육아시간만 — 끝날짜(여러 날) · 빼는날 · 자녀
        v_end_date = tk.StringVar(value="")
        v_skip = tk.StringVar(value="")
        v_child = tk.StringVar(value=c.get("yuga_child", ""))
        yuga = tk.Frame(g, bg=BG)
        tk.Label(yuga, text="끝날짜", bg=BG, fg=INK, font=f).grid(row=0, column=0, sticky="nw", pady=2)
        edf = tk.Frame(yuga, bg=BG)
        edf.grid(row=0, column=1, sticky="w", padx=(8, 0), pady=2)
        self.date_button(tip, edf, v_end_date, empty_text="하루면 그대로 (누르면 달력)")
        tk.Label(yuga, text="빼는날", bg=BG, fg=INK, font=f).grid(row=1, column=0, sticky="w", pady=2)
        tk.Entry(yuga, textvariable=v_skip, font=f, width=24).grid(row=1, column=1, sticky="w", padx=(8, 0), pady=2)
        tk.Label(yuga, text="자녀", bg=BG, fg=INK, font=f).grid(row=2, column=0, sticky="w", pady=2)
        tk.Entry(yuga, textvariable=v_child, font=f, width=12).grid(row=2, column=1, sticky="w", padx=(8, 0), pady=2)
        tk.Label(yuga, text="빼는날 예: 11/10, 11/16~18 (시험일 등) · 토·일은 저절로 빠집니다 · 자녀는 나이스 «자녀명» 목록 글자 그대로",
                 bg=BG, fg="#8a7a68", font=("Malgun Gothic", 8), justify="left", wraplength=420).grid(row=3, column=0, columnspan=2, sticky="w")
        row(3, "시작", v_start, 7)
        row(4, "종료", v_end, 7)
        e_reason = row(5, "사유", v_reason, 30)
        row(6, "연락처", v_contact, 16)
        row(7, "결재선", v_line, 24)
        hint = tk.Label(g, text="조퇴 종료 = 설정의 퇴근 시각 %s · 지각 시작 = 출근 시각 %s · 5분 단위\n결재선 = 나이스 «개인결재선»에 이름 붙여 저장해 둔 그 이름 (없으면 나이스에서 먼저 만들어 두세요)" % (end_default, c.get("work_start") or "08:40"),
                        bg=BG, fg="#8a7a68", font=("Malgun Gothic", 8), justify="left", wraplength=420)
        hint.grid(row=8, column=0, columnspan=2, sticky="w", pady=(2, 0))

        def on_kind(*_):
            k = kind.get()
            if k == "육아시간":
                yuga.grid(row=2, column=0, columnspan=2, sticky="w")
                v_start.set(c.get("yuga_start") or "08:30"); v_end.set(c.get("yuga_end") or "09:40")
                if not v_reason.get().strip():
                    v_reason.set("자녀돌봄")
            else:
                yuga.grid_remove()
                if k in ("조퇴", "병조퇴"):
                    v_start.set(round5(datetime.now().strftime("%H:%M"))); v_end.set(end_default)
                elif k in ("외출", "병외출"):
                    t = datetime.now(); v_start.set(round5(t.strftime("%H:%M"))); v_end.set(round5((t + timedelta(hours=1)).strftime("%H:%M")))
                else:
                    v_start.set(c.get("work_start") or "08:40"); v_end.set(round5(datetime.now().strftime("%H:%M")))
            self.place_tip(tip)
        kind.trace_add("write", on_kind)
        e_reason.focus_set()
        btns = tk.Frame(fr, bg=BG)
        btns.pack(pady=(0, 10))

        def go(dry):
            self.bokmu_submit(tip, kind.get(), v_date.get().strip(), v_start.get().strip(), v_end.get().strip(),
                              v_reason.get().strip(), v_contact.get().strip(), v_line.get().strip(), dry,
                              v_end_date.get().strip(), v_skip.get().strip(), v_child.get().strip())
        tk.Button(btns, text="채우기만", font=f, relief="groove", padx=10, command=lambda: go(True)).pack(side="left", padx=4)
        tk.Button(btns, text="상신", font=("Malgun Gothic", 9, "bold"), bg="#c2417a", fg="white", relief="flat", padx=12,
                  command=lambda: go(False)).pack(side="left", padx=4)
        tk.Button(btns, text="닫기", font=f, relief="flat", padx=10, command=tip.destroy).pack(side="left", padx=4)

    def date_button(self, tip, parent, var, empty_text=None):
        """날짜 단추 — 누르면 작은 달력. empty_text 가 있으면 비워 둘 수 있다 (옆 [×] 로 다시 비움)."""
        f = ("Malgun Gothic", 9)
        top = tk.Frame(parent, bg=BG)
        top.pack(anchor="w")
        db = tk.Button(top, font=f, relief="groove", bg="white", cursor="hand2", anchor="w")
        db.pack(side="left")
        cal = {"box": None}

        def label():
            db.config(text=date_label(var.get()) if var.get() else empty_text)

        def picked(iso):
            label()
            toggle()

        def toggle():
            if cal["box"]:
                cal["box"].destroy(); cal["box"] = None
            else:
                cal["box"] = date_picker(parent, var, BG, picked)
                cal["box"].pack(anchor="w", pady=(4, 2))
            self.place_tip(tip)                    # 크기가 바뀌었으니 다시 가운데로
        db.config(command=toggle)
        if empty_text:
            tk.Button(top, text="×", font=f, relief="flat", bg=BG, cursor="hand2",
                      command=lambda: (var.set(""), label())).pack(side="left", padx=(4, 0))
        label()
        return db

    def split_days(self, d, end_d, skip):
        """bokmu_split.py → [(시작, 끝), …] (토·일·빼는날을 빼고 이어지는 근무일끼리). 못 나누면 (None, 이유)."""
        args = [str(PY), "-X", "utf8", str(SPLIT), d] + ([end_d] if end_d else []) + ["--except", skip or ""]
        p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=ENV, cwd=str(SPLIT.parent), creationflags=NO_WINDOW, timeout=60)
        out = (p.stdout or "") + (p.stderr or "")
        m = re.search(r"RESULT_JSON=(\[.*\])", out)
        if p.returncode != 0 or not m:
            return None, (out.strip().splitlines() or ["날짜를 못 나눴어요"])[-1]
        return [(r["date"], r["end"]) for r in json.loads(m.group(1))], ""

    def bokmu_submit(self, tip, kind, d, start, end, reason, contact, line, dry=False, end_d="", skip="", child=""):
        for hm in (start, end):
            if not re.fullmatch(r"\d{1,2}:\d{2}", hm):
                self.say("시각은 15:30 처럼 적어 주세요", "#c0392b", 5000); return
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
            self.say("날짜는 2026-10-16 처럼 적어 주세요", "#c0392b", 5000); return
        if not reason:
            self.say("사유를 적어 주세요", "#c0392b", 5000); return
        if not re.fullmatch(r"[\d-]{9,14}", contact):
            self.say("연락처를 010-1234-5678 처럼 적어 주세요 (나이스가 요구해요)", "#c0392b", 6000); return
        if not line:
            self.say("결재선 이름을 적어 주세요 (나이스 개인결재선에 저장한 이름)", "#c0392b", 7000); return
        yuga = kind == "육아시간"
        if not yuga:
            end_d, skip, child = "", "", ""
        if end_d and end_d < d:
            self.say("끝날짜가 시작 날짜보다 앞이에요", "#c0392b", 5000); return
        runs = [(d, d)]
        if yuga and (end_d or skip):
            runs, why = self.split_days(d, end_d, skip)
            if runs is None:
                self.say("날짜를 못 나눴어요: " + why[:60], "#c0392b", 8000); return
        c = cfg()
        new = {"contact": contact, "approval_line": line}
        if yuga:
            new.update(yuga_child=child, yuga_start=round5(start), yuga_end=round5(end))
        if any(c.get(k) != v for k, v in new.items()):       # 다음부터 기본값으로
            save_cfg(new)

        def run_label(a, b):
            return date_label(a).replace("  📅", "") + ("" if a == b else " ~ " + date_label(b).replace("  📅", ""))
        plan = "\n".join("  %d. %s  %s~%s%s" % (i, run_label(a, b), round5(start), round5(end), "" if a == b else " (일반복)")
                         for i, (a, b) in enumerate(runs, 1))

        def start_runs():
            tip.destroy()
            self.busy = "복무 채우는 중" if dry else "복무 상신 중"
            threading.Thread(target=lambda: self.bokmu_runs(kind, runs, start, end, reason, contact, line, child, dry, plan,
                                                            end_d=end_d, skip=skip, first=d),
                             daemon=True).start()
        if len(runs) > 1 and not dry:
            self.confirm("%s %d건으로 나눠 올립니다 (건마다 한 번씩 상신):\n%s\n\n이대로 올릴까요?" % (kind, len(runs), plan),
                         "%d건 상신" % len(runs), start_runs)
        else:
            start_runs()

    def sheet(self, fn, *args):
        """시트연동.<fn>(*args) — 시트에 못 적어도 상신 결과는 그대로. 돌려주는 글자를 안내에 붙인다."""
        t0 = time.time()
        try:
            sys.path.insert(0, str(HERE))
            import 시트연동
            r = getattr(시트연동, fn)(*args)
            log("sheet %s" % fn, ["READY " + str(r)], t0)
            return "시트 기록: %s" % r
        except Exception as e:
            log("sheet %s" % fn, ["FAIL %r" % e], t0)
            return "시트에는 못 적었어요 (%s)" % str(e)[:80]

    def bokmu_runs(self, kind, runs, start, end, reason, contact, line, child, dry, plan, end_d="", skip="", first=""):
        """한 건씩 main_bokmu.py. 한 건이라도 안 되면 거기서 멈춘다 — 다시 돌리면 두 번 올라갈 수 있다."""
        done, fail = [], None
        ok, why = self.vpn_up()
        if not ok and runs:
            fail = (runs[0][0], runs[-1][1], [why])
        for a, b in (runs if ok else []):
            args = [str(PY), "-X", "utf8", str(BOKMU), "--type", kind, "--date", a, "--start", round5(start), "--end", round5(end),
                    "--reason", reason, "--contact", contact, "--approval-line", line]
            if a != b:
                args += ["--end-date", b, "--repeat", "일반복"]       # 하루짜리 건은 일반복을 체크하지 않는다
            if child:
                args += ["--child", child]
            if dry:
                args.append("--dry-run")
            t0 = time.time()
            try:
                with self.locks["neis"]:        # 나이스 크롬 프로필을 쓰는 동안 위젯의 나이스 데우기와 겹치지 않게
                    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                       env=ENV, cwd=str(BOKMU.parent), creationflags=NO_WINDOW, timeout=900)
                lines = [ln for ln in ((p.stdout or "") + "\n" + (p.stderr or "")).splitlines() if ln.strip()]
                ok = p.returncode == 0 and any(("폼 입력 완료" if dry else "상신 완료") in ln for ln in lines)
                log("bokmu%s %s %s~%s %s~%s" % (" dry" if dry else "", kind, a, b, start, end),
                    ["READY" if ok else "FAIL " + " / ".join(lines[-3:])[:200]], t0)
            except Exception as e:
                ok, lines = False, [str(e)]
            if not ok:
                fail = (a, b, lines)
                break
            done.append((a, b))
        sheet_note = ""
        if not dry and done:                     # 올라간 게 하나라도 있으면 시트 «복무» 탭에 한 줄
            from datetime import datetime as _dt
            status = ("올림 %s (위젯, %d건)" if not fail else "확인필요 %s (위젯, %d건만 올림)") % (_dt.now().strftime("%m/%d %H:%M"), len(done))
            sheet_note = "\n" + self.sheet("record_bokmu", kind, first or runs[0][0], end_d, skip, round5(start), round5(end),
                                           child, reason, status)
        self.busy = None
        what = "채우기" if dry else "상신"
        head = "%s %s — %d건 중 %d건 %s 완료\n%s%s" % (kind, what, len(runs), len(done), what, plan, sheet_note)
        if fail:
            msg = head + "\n\n앗, %s 건에서 멈췄어요. 그 뒤 건은 하지 않았습니다.\n%s\n\n(다시 누르기 전에 나이스 목록에서 이미 올라간 건을 꼭 보세요)" % (
                fail[0] if fail[0] == fail[1] else fail[0] + "~" + fail[1], "\n".join(fail[2][-3:])[:400])
        elif dry:
            msg = head + "\n\n승인요청은 누르지 않았습니다. 화면: 키트 폴더의 bokmu_form_filled.png"
        else:
            msg = head + "\n사유: %s\n\n나이스 개인근무상황관리에서 한 번 확인하세요." % reason
        self.root.after(0, self.info, msg)

    # ── 출장 (국내출장(관내)) ──
    def trip_form(self):
        c = cfg()
        tip, fr = self.popup("출장 신청 — 국내출장(관내). [채우기만]은 화면만, [상신]은 나이스에 승인요청까지 올립니다")
        g = tk.Frame(fr, bg=BG)
        g.pack(padx=12, pady=(0, 6), anchor="w")
        f = ("Malgun Gothic", 9)
        v_date = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        v_end_date = tk.StringVar(value="")
        v_start = tk.StringVar(value=round5(datetime.now().strftime("%H:%M")))
        v_end = tk.StringVar(value=c.get("work_end") or "16:20")
        v_place, v_purpose = tk.StringVar(value=""), tk.StringVar(value="")
        v_pay = tk.StringVar(value=c.get("trip_pay") or "미지급")
        v_line = tk.StringVar(value=c.get("trip_approval_line", ""))

        def label(r, text):
            tk.Label(g, text=text, bg=BG, fg=INK, font=f).grid(row=r, column=0, sticky="nw", pady=2)

        def entry(r, text, var, width):
            label(r, text)
            e = tk.Entry(g, textvariable=var, font=f, width=width)
            e.grid(row=r, column=1, sticky="w", padx=(8, 0), pady=2)
            return e
        label(0, "날짜")
        df = tk.Frame(g, bg=BG); df.grid(row=0, column=1, sticky="w", padx=(8, 0), pady=2)
        self.date_button(tip, df, v_date)
        label(1, "끝날짜")
        edf = tk.Frame(g, bg=BG); edf.grid(row=1, column=1, sticky="w", padx=(8, 0), pady=2)
        self.date_button(tip, edf, v_end_date, empty_text="하루면 그대로 (누르면 달력)")
        entry(2, "시작", v_start, 7)
        entry(3, "끝", v_end, 7)
        e_place = entry(4, "출장지", v_place, 30)
        entry(5, "출장목적", v_purpose, 36)
        label(6, "여비")
        pf = tk.Frame(g, bg=BG); pf.grid(row=6, column=1, sticky="w", padx=(8, 0))
        for k in ("미지급", "지급"):
            tk.Radiobutton(pf, text=k, variable=v_pay, value=k, bg=BG, font=f, activebackground=BG).pack(side="left")
        entry(7, "결재선", v_line, 24)
        tk.Label(g, text="미지급 = «여비지급하지않음» 체크 · 여비지급기관은 화면 기본값 그대로 · 연락처는 설정값 · 당일 몇 시간이면 «0일 N시간»으로 맞춥니다",
                 bg=BG, fg="#8a7a68", font=("Malgun Gothic", 8), justify="left", wraplength=420).grid(row=8, column=0, columnspan=2, sticky="w", pady=(2, 0))
        e_place.focus_set()
        btns = tk.Frame(fr, bg=BG)
        btns.pack(pady=(0, 10))

        def go(dry):
            self.trip_submit(tip, v_date.get().strip(), v_end_date.get().strip(), v_start.get().strip(), v_end.get().strip(),
                             v_place.get().strip(), v_purpose.get().strip(), v_pay.get() == "미지급", v_line.get().strip(), dry)
        tk.Button(btns, text="채우기만", font=f, relief="groove", padx=10, command=lambda: go(True)).pack(side="left", padx=4)
        tk.Button(btns, text="상신", font=("Malgun Gothic", 9, "bold"), bg="#0f7c8c", fg="white", relief="flat", padx=12,
                  command=lambda: go(False)).pack(side="left", padx=4)
        tk.Button(btns, text="닫기", font=f, relief="flat", padx=10, command=tip.destroy).pack(side="left", padx=4)

    def trip_submit(self, tip, d, end_d, start, end, place, purpose, no_pay, line, dry):
        for hm in (start, end):
            if not re.fullmatch(r"\d{1,2}:\d{2}", hm):
                self.say("시각은 15:30 처럼 적어 주세요", "#c0392b", 5000); return
        if end_d and end_d < d:
            self.say("끝날짜가 시작 날짜보다 앞이에요", "#c0392b", 5000); return
        if (not end_d or end_d == d) and round5(end) <= round5(start):
            self.say("끝 시각이 시작 시각보다 앞이에요", "#c0392b", 5000); return
        if not place or not purpose:
            self.say("출장지와 출장목적을 적어 주세요", "#c0392b", 5000); return
        if not line and not dry:
            self.say("결재선 이름을 적어 주세요 (나이스 개인결재선 — 예: 교내출장)", "#c0392b", 7000); return
        c = cfg()
        new = {"trip_approval_line": line, "trip_pay": "미지급" if no_pay else "지급"}
        if line and any(c.get(k) != v for k, v in new.items()):
            save_cfg(new)
        tip.destroy()
        self.busy = "출장 채우는 중" if dry else "출장 상신 중"
        args = [str(PY), "-X", "utf8", str(TRIP), "--date", d, "--start", round5(start), "--end", round5(end),
                "--place", place, "--purpose", purpose]
        if end_d and end_d != d:
            args += ["--end-date", end_d]
        if no_pay:
            args.append("--no-pay")
        if line:
            args += ["--approval-line", line]
        if dry:
            args.append("--dry-run")
        span = d if not end_d or end_d == d else d + "~" + end_d

        def fn():
            vpn_ok, why = self.vpn_up()
            t0 = time.time()
            try:
                if not vpn_ok:
                    raise RuntimeError(why)
                with self.locks["neis"]:
                    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                       env=ENV, cwd=str(TRIP.parent), creationflags=NO_WINDOW, timeout=900)
                lines = [ln for ln in ((p.stdout or "") + "\n" + (p.stderr or "")).splitlines() if ln.strip()]
                ok = p.returncode == 0 and any(("입력 완료" if dry else "상신 완료") in ln for ln in lines)
                log("trip%s %s %s~%s" % (" dry" if dry else "", span, start, end), ["READY" if ok else "FAIL " + " / ".join(lines[-3:])[:200]], t0)
            except Exception as e:
                ok, lines = False, [str(e)]
            sheet_note = ""
            if ok and not dry:                   # 시트 «출장» 탭에 한 줄
                from datetime import datetime as _dt
                sheet_note = "\n" + self.sheet("record_trip", d, end_d, round5(start), round5(end), place, purpose, no_pay,
                                               "올림 %s (위젯)" % _dt.now().strftime("%m/%d %H:%M"))
            self.busy = None
            days = next((ln.strip() for ln in lines if "신청시간" in ln), "") + sheet_note
            if ok and dry:
                msg = "출장 채우기 완료 — %s %s~%s\n%s · %s · 여비 %s\n%s\n\n승인요청은 누르지 않았습니다. 화면: 키트 폴더의 chuljang_form_filled.png" % (
                    span, start, end, place, purpose, "미지급" if no_pay else "지급", days)
            elif ok:
                msg = "출장 상신 완료 — %s %s~%s\n%s · %s\n%s\n\n나이스 개인출장관리에서 한 번 확인하세요." % (span, start, end, place, purpose, days)
            else:
                msg = "앗, 출장이 안 됐어요.\n\n" + "\n".join(lines[-4:])[:500] + "\n\n(다시 누르기 전에 나이스 개인출장관리 목록을 꼭 보세요)"
            self.root.after(0, self.info, msg)
        threading.Thread(target=fn, daemon=True).start()

    # ── 품의 (에듀파인 지출품의) ──
    def punui_form(self):
        from tkinter import ttk
        c = cfg()
        f, fs = ("Malgun Gothic", 9), ("Malgun Gothic", 8)
        tip, fr = self.popup("품의 — 시트 «품의» 탭과 같은 칸입니다. [결재올림]은 하지 않습니다 (기안기까지 채우고 선생님이 직접)")
        g = tk.Frame(fr, bg=BG)
        g.pack(padx=12, pady=(0, 4), anchor="w")
        v = {k: tk.StringVar(value=val) for k, val in {
            "틀": "AI교실 소모품", "용도": "", "목적": "", "예산": "", "과제카드": c.get("punui_card", ""),
            "공개여부": "공개", "결재선": c.get("punui_line", ""), "배송비": "무료", "배송비금액": "", "붙임": "",
            "범위": "화면 채우기만"}.items()}
        budgets = [c.get("punui_budget", "")] if c.get("punui_budget") else []
        r = 0

        def lab(text, row):
            tk.Label(g, text=text, bg=BG, fg=INK, font=f).grid(row=row, column=0, sticky="nw", pady=2)
        for key, width in (("틀", 18), ("용도", 30), ("목적", 30), ("예산", 40), ("과제카드", 34), ("결재선", 18)):
            lab(key, r)
            if key in ("틀", "예산", "결재선"):
                vals = PUNUI_KINDS if key == "틀" else budgets if key == "예산" else ["물품결제", "일반결제"]
                w = ttk.Combobox(g, textvariable=v[key], values=vals, font=f, width=width,
                                 state="readonly" if key == "틀" else "normal")
                if key == "예산":
                    budget_box = w
            else:
                w = tk.Entry(g, textvariable=v[key], font=f, width=width)
            w.grid(row=r, column=1, columnspan=3, sticky="w", padx=(8, 0), pady=2)
            r += 1
        lab("공개", r)
        pf = tk.Frame(g, bg=BG); pf.grid(row=r, column=1, columnspan=3, sticky="w", padx=(8, 0)); r += 1
        for k in ("공개", "비공개"):
            tk.Radiobutton(pf, text=k, variable=v["공개여부"], value=k, bg=BG, font=f, activebackground=BG).pack(side="left")
        lab("배송비", r)
        sf = tk.Frame(g, bg=BG); sf.grid(row=r, column=1, columnspan=3, sticky="w", padx=(8, 0)); r += 1
        for k in ("무료", "포함", "따로"):
            tk.Radiobutton(sf, text=k, variable=v["배송비"], value=k, bg=BG, font=f, activebackground=BG).pack(side="left")
        tk.Entry(sf, textvariable=v["배송비금액"], font=f, width=8).pack(side="left", padx=(6, 0))
        tk.Label(sf, text="원 (따로일 때 → 품목에 «배송비» 한 줄)", bg=BG, fg="#8a7a68", font=fs).pack(side="left")
        lab("붙임", r)
        tk.Entry(g, textvariable=v["붙임"], font=f, width=34).grid(row=r, column=1, columnspan=3, sticky="w", padx=(8, 0), pady=2); r += 1

        # 품목 표 — 5줄
        lab("품목", r)
        tf = tk.Frame(g, bg=BG); tf.grid(row=r, column=1, columnspan=3, sticky="w", padx=(8, 0)); r += 1
        for i, (h, w) in enumerate((("물품", 24), ("규격", 10), ("개수", 5), ("단가", 9), ("금액", 10))):
            tk.Label(tf, text=h, bg=BG, fg="#8a7a68", font=fs).grid(row=0, column=i, sticky="w")
        items = []
        for i in range(5):
            row_vars = [tk.StringVar() for _ in range(4)]
            for j, w in enumerate((24, 10, 5, 9)):
                tk.Entry(tf, textvariable=row_vars[j], font=f, width=w).grid(row=i + 1, column=j, padx=1, pady=1)
            amt = tk.Label(tf, text="", bg=BG, fg=INK, font=f, width=10, anchor="e")
            amt.grid(row=i + 1, column=4)
            items.append((row_vars, amt))
        total_lbl = tk.Label(g, text="합계 0원", bg=BG, fg="#8a6d00", font=("Malgun Gothic", 9, "bold"))
        total_lbl.grid(row=r, column=1, columnspan=3, sticky="w", padx=(8, 0)); r += 1

        def num(s):
            s = re.sub(r"[^\d]", "", s or "")
            return int(s) if s else 0

        def rows():
            out = []
            for rv, _ in items:
                name = rv[0].get().strip()
                if name:
                    out.append({"내용": name, "규격": rv[1].get().strip(), "수량": num(rv[2].get()), "단가": num(rv[3].get())})
            if v["배송비"].get() == "따로" and num(v["배송비금액"].get()) and not any(x["내용"] == "배송비" for x in out):
                out.append({"내용": "배송비", "규격": "", "수량": 1, "단가": num(v["배송비금액"].get())})
            return out

        def recalc(*_):
            for rv, amt in items:
                q, u = num(rv[2].get()), num(rv[3].get())
                amt.config(text="{:,}".format(q * u) if q and u else "")
            t = sum(x["수량"] * x["단가"] for x in rows())
            total_lbl.config(text="합계 {:,}원 ({})".format(t, korean_money(t)) if t else "합계 0원")
        for rv, _ in items:
            for x in rv:
                x.trace_add("write", recalc)
        for k in ("배송비", "배송비금액"):
            v[k].trace_add("write", recalc)

        lab("개요", r)
        txt = tk.Text(g, font=f, width=56, height=7, wrap="word")
        txt.grid(row=r, column=1, columnspan=3, sticky="w", padx=(8, 0), pady=2); r += 1
        lab("범위", r)
        rf = tk.Frame(g, bg=BG); rf.grid(row=r, column=1, columnspan=3, sticky="w", padx=(8, 0)); r += 1
        for k in PUNUI_SCOPES:
            tk.Radiobutton(rf, text=k, variable=v["범위"], value=k, bg=BG, font=f, activebackground=BG).pack(side="left")
        note = tk.Label(g, text="", bg=BG, fg="#8a7a68", font=fs, justify="left", wraplength=470)
        note.grid(row=r, column=0, columnspan=4, sticky="w")

        def make_overview():
            txt.delete("1.0", "end")
            txt.insert("1.0", punui_overview(v["틀"].get(), v["용도"].get().strip(), v["목적"].get().strip(), rows(), v["붙임"].get().strip()))

        def load_sheet():
            note.config(text="시트에서 불러오는 중…")
            tip.update_idletasks()

            def fn():
                try:
                    sys.path.insert(0, str(HERE))
                    import 시트연동
                    d = 시트연동.load_punui()
                except Exception as e:
                    d, err = None, str(e)[:80]
                else:
                    err = "" if d else "시트 설정 없음"

                def apply():
                    if not d:
                        note.config(text="시트를 못 읽었어요: " + err); return
                    fm = d["form"]
                    for key in ("틀", "용도", "목적", "예산", "과제카드", "결재선", "붙임"):
                        if fm.get(key):
                            v[key].set(fm[key])
                    if fm.get("공개여부") in ("공개", "비공개"):
                        v["공개여부"].set(fm["공개여부"])
                    if fm.get("배송비") in ("무료", "포함", "따로"):
                        v["배송비"].set(fm["배송비"])
                    budget_box.config(values=d["budgets"])
                    for i, (rv, _) in enumerate(items):
                        it = d["items"][i] if i < len(d["items"]) else {}
                        for j, k in enumerate(("내용", "규격", "수량", "단가")):
                            rv[j].set(it.get(k, ""))
                    ov = fm.get("개요 미리보기", "")
                    txt.delete("1.0", "end")
                    if ov and "○○" not in ov:
                        txt.insert("1.0", ov)
                    else:
                        make_overview()
                    note.config(text="시트에서 불러왔어요 (품목 %d줄). 개요를 확인해 주세요." % len(d["items"]))
                    self.place_tip(tip)
                self.root.after(0, apply)
            threading.Thread(target=fn, daemon=True).start()

        def open_sheet():
            """평소 브라우저에서 시트를 «품의» 탭으로 연다 — 거기서 고치고 [시트에서 불러오기]."""
            note.config(text="시트를 여는 중… 고치신 뒤 [시트에서 불러오기]를 누르세요", fg="#8a7a68")

            def fn():
                try:
                    sys.path.insert(0, str(HERE))
                    import 시트연동
                    url = 시트연동.sheet_url("품의")
                    if url:
                        os.startfile(url)
                    else:
                        self.root.after(0, lambda: note.config(text="시트 설정이 없어요 (sheet_id)", fg="#c0392b"))
                except Exception as e:
                    self.root.after(0, lambda: note.config(text="시트를 못 열었어요: %s" % str(e)[:60], fg="#c0392b"))
            threading.Thread(target=fn, daemon=True).start()

        btns = tk.Frame(fr, bg=BG)
        btns.pack(pady=(0, 10))
        tk.Button(btns, text="시트 열기", font=f, relief="groove", padx=8, command=open_sheet).pack(side="left", padx=4)
        tk.Button(btns, text="시트에서 불러오기", font=f, relief="groove", padx=8, command=load_sheet).pack(side="left", padx=4)
        tk.Button(btns, text="개요 만들기", font=f, relief="groove", padx=8, command=make_overview).pack(side="left", padx=4)
        tk.Button(btns, text="실행", font=("Malgun Gothic", 9, "bold"), bg="#8a6d00", fg="white", relief="flat", padx=12,
                  command=lambda: self.punui_run(tip, {k: x.get().strip() for k, x in v.items()}, rows(),
                                                 txt.get("1.0", "end").strip(), note)).pack(side="left", padx=4)
        tk.Button(btns, text="닫기", font=f, relief="flat", padx=10, command=tip.destroy).pack(side="left", padx=4)
        load_sheet()                                   # 열자마자 시트 값으로 채워 둔다 (예산 목록도)

    def punui_run(self, tip, fv, items, overview, note):
        def bad(t):
            note.config(text=t, fg="#c0392b")
        if not fv["용도"]:
            return bad("용도를 적어 주세요 (제목·개요에 들어갑니다)")
        if not fv["예산"]:
            return bad("예산을 골라 주세요 (예산선택 창의 «산출내역» 글자)")
        if not items or any(not x["수량"] or not x["단가"] for x in items):
            return bad("품목마다 개수와 단가를 숫자로 적어 주세요")
        if not overview or "○○" in overview:
            return bad("개요를 채워 주세요 ([개요 만들기] 뒤 고쳐 쓰셔도 됩니다)")
        scope = fv["범위"]
        if scope == "결재올림 전까지":
            if not (fv["과제카드"] and fv["결재선"]):
                return bad("결재올림 전까지 하려면 과제카드·결재선이 필요해요")
            if not cfg().get("punui_stop_before_submit"):
                return bad("설정에 «결재올림 전에 멈춤»이 꺼져 있어 실행하지 않습니다")
        total = sum(x["수량"] * x["단가"] for x in items)
        title = punui_title(fv["틀"], fv["용도"])
        plan = {"제목": title, "개요": overview, "예산": fv["예산"],
                "품목": [{k: x[k] for k in ("내용", "규격", "수량", "단가") if x[k] or k != "규격"} for x in items],
                "과제카드": fv["과제카드"], "공개여부": fv["공개여부"], "결재선": fv["결재선"]}
        c = cfg()
        new = {"punui_card": fv["과제카드"], "punui_line": fv["결재선"], "punui_budget": fv["예산"]}
        if any(c.get(k) != x for k, x in new.items()):
            save_cfg(new)

        def start():
            tip.destroy()
            self.busy = "품의 " + scope
            threading.Thread(target=lambda: self.punui_exec(plan, scope, total, fv), daemon=True).start()
        summary = "%s\n예산: %s · 합계 %s원 (%s)\n품목 %d줄 · 결재선 %s" % (title, fv["예산"], "{:,}".format(total), korean_money(total),
                                                                    len(items), fv["결재선"] or "-")
        if scope == "화면 채우기만":
            start()
        else:
            self.confirm("에듀파인에 «%s» 합니다 — 저장하면 품의번호가 생깁니다.\n%s%s\n\n이대로 할까요?" % (
                scope, summary, "\n※ 기안기까지 채우고 [결재올림]은 선생님이 직접 누르세요" if scope == "결재올림 전까지" else ""),
                scope, start)

    def punui_exec(self, plan, scope, total, fv):
        ok, why = self.vpn_up()
        if not ok:
            self.busy = None
            self.root.after(0, self.say, "앗, " + why, "#c0392b", 10000)
            return
        t0 = time.time()
        pj = PUNUI.parent / "품의.json"                    # gitignore
        pj.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        args = [str(PY), "-X", "utf8", str(PUNUI), "채우기", str(pj), "--창유지"]   # 끝나도 크롬 창은 남겨 이어서 하게
        if scope != "화면 채우기만":
            args.append("--저장")
        if scope == "결재올림 전까지":
            args.append("--결재요청")
        res, lines = {}, []
        try:
            p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               env=ENV, cwd=str(PUNUI.parent), creationflags=NO_WINDOW, timeout=900)
            lines = [ln for ln in ((p.stdout or "") + "\n" + (p.stderr or "")).splitlines() if ln.strip()]
            m = next((ln for ln in reversed(lines) if ln.startswith("RESULT_JSON=")), "")
            res = json.loads(m[len("RESULT_JSON="):]) if m else {}
        except Exception as e:
            lines = [str(e)]
        ok = bool(res.get("채움")) and res.get("일치", True)
        if scope != "화면 채우기만":
            ok = ok and res.get("저장") == "완료"
        if scope == "결재올림 전까지":
            ok = ok and res.get("결재요청") in ("결재올림 전", "완료")
        num = res.get("품의번호", "")
        log("punui %s %s" % (scope, plan["제목"]), ["READY %s" % num if ok else "FAIL " + " / ".join(lines[-3:])[:200]], t0)
        sheet_note = ""
        if num:                                           # 저장돼 번호가 생긴 건 성공이든 멈춤이든 대장에 남긴다
            result = {"결재올림 전": "기안기 결재올림 전 (선생님이 직접)", "완료": "품의결재요청"}.get(res.get("결재요청"), "저장됨")
            if not ok:
                result = "확인필요 — " + (res.get("이유") or res.get("오류") or "멈춤")[:60]
            sheet_note = "\n" + self.sheet("record_punui", plan["제목"], plan["예산"], total, scope, num, result, fv["결재선"])
        self.busy = None
        if ok and scope == "화면 채우기만":
            msg = "품의 화면 채우기 완료 — 요구금액 %s원 (계산과 같음)\n저장은 안 했습니다. 화면: 키트 폴더 캡처\\품의_채움.png" % res.get("요구금액", "")
        elif ok and scope == "저장까지":
            msg = "품의 저장 완료 — 품의번호 %s · %s원%s" % (num, "{:,}".format(total), sheet_note)
        elif ok:
            msg = ("품의번호 %s 저장 → 결재요청 → 기안기에 과제카드·공개·결재선까지 채웠습니다.\n"
                   "★ [결재올림]은 누르지 않았습니다. 기안기 창에서 확인하고 직접 누르세요.%s" % (num, sheet_note))
        else:
            msg = ("앗, 품의가 끝까지 안 됐어요.%s\n%s\n\n%s" % (
                " (품의번호 %s 는 저장됨 — 다시 누르면 하나 더 저장됩니다)" % num if num else "",
                res.get("이유") or res.get("오류") or "", "\n".join(lines[-3:])[:400])) + sheet_note
        self.root.after(0, self.info, msg)

    # ── 작은 창 ──
    def popup(self, text):
        tip = self._last_popup = tk.Toplevel(self.root)
        tip.overrideredirect(True)
        tip.attributes("-topmost", True)
        fr = tk.Frame(tip, bg=BG, highlightbackground=LINE, highlightthickness=2)
        fr.pack()
        tk.Label(fr, text=text, font=("Malgun Gothic", 9), bg=BG, fg=INK, wraplength=420, justify="left", padx=12, pady=10).pack(anchor="w")
        self.place_tip(tip)
        tip.after(30, lambda: tip.winfo_exists() and self.place_tip(tip))   # 단추·입력칸이 다 붙은 뒤 한 번 더
        return tip, fr

    def place_tip(self, tip):
        """작은 창은 위젯이 있는 모니터 안에서 위젯을 가리지 않는 자리에: 바로 아래 → 위 → 오른쪽 → 왼쪽. 다 안 되면 화면 안으로만."""
        tip.update_idletasks()
        w, h = tip.winfo_reqwidth(), tip.winfo_reqheight()
        rx, ry, rw, rh = self.root.winfo_x(), self.root.winfo_y(), self.root.winfo_width(), self.root.winfo_height()
        left, top, right, bottom = work_area(rx, ry, rw, rh) or (0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight() - 56)
        x = max(left, min(rx + rw // 2 - w // 2, right - w))
        y = max(top, min(ry + rh // 2 - h // 2, bottom - h))
        if ry + rh + 6 + h <= bottom:
            y = ry + rh + 6
        elif ry - h - 6 >= top:
            y = ry - h - 6
        elif rx + rw + 6 + w <= right:
            x = rx + rw + 6
        elif rx - w - 6 >= left:
            x = rx - w - 6
        tip.geometry("+%d+%d" % (x, y))

    def confirm(self, text, ok_label, on_ok):
        tip, fr = self.popup(text)
        row = tk.Frame(fr, bg=BG)
        row.pack(pady=(0, 10))
        tk.Button(row, text=ok_label, font=("Malgun Gothic", 9, "bold"), bg="#e5484d", fg="white", relief="flat", padx=10,
                  command=lambda: (tip.destroy(), on_ok())).pack(side="left", padx=4)
        tk.Button(row, text="닫기", font=("Malgun Gothic", 9), relief="flat", padx=10, command=tip.destroy).pack(side="left", padx=4)

    def info(self, text):
        tip, fr = self.popup(text)
        tk.Button(fr, text="확인", font=("Malgun Gothic", 9), relief="flat", command=tip.destroy).pack(pady=(0, 10))

    # ── 미리 열어두기 ──
    def warm(self, site, launch):
        if not configured() or not self.locks[site].acquire(blocking=False):
            return
        self.locks[site].release()
        self.run(site, "warm", ["--launch"] if launch else [], what="warm %s%s" % (site, " --launch" if launch else ""))

    def warm_all(self, launch):
        threading.Thread(target=self.warm, args=("neis", launch), daemon=True).start()
        threading.Thread(target=lambda: (self.warm("edufine", launch), self.kw_check()), daemon=True).start()

    def loop_warm(self):
        if self.prewarm and not self.busy:
            self.warm_all(False)
        elif not self.busy:
            threading.Thread(target=self.kw_check, daemon=True).start()   # 미리 열어두기를 꺼 놨어도 위젯 크롬이 떠 있으면 센다
        self.root.after(WARM_EVERY, self.loop_warm)

    def loop_relaunch(self):
        """닫힌 크롬을 다시 데운다 — 1분마다 포트만 보고, 없을 때만 warm --launch."""
        if self.prewarm and not self.busy and configured():
            for site, port in PORTS.items():
                if not port_alive(port):
                    threading.Thread(target=self.warm, args=(site, True), daemon=True).start()
        self.root.after(RELAUNCH_EVERY, self.loop_relaunch)

    def toggle_prewarm(self):
        self.prewarm = bool(self.prewarm_var.get())
        save_state(prewarm=self.prewarm)
        self.say("미리 열어둘게요" if self.prewarm else "미리 안 열어요")
        if self.prewarm:
            self.warm_all(True)

    # ── 키워드 알림 (문서등록대장 제목) ──
    def keywords(self):
        kws = cfg().get("alert_keywords")
        return DEFAULT_KEYWORDS[:] if kws is None else [k for k in kws if isinstance(k, str) and len(k) >= 2][:3]

    def kw_build(self):
        """키워드마다 작은 글자 하나. 아직 한 번도 못 셌으면 «AI ·» (에듀파인이 열려 있어야 센다)."""
        for w in self.kwbox.winfo_children():
            w.destroy()
        self.kw_labels = {}
        for kw in self.keywords():
            lb = tk.Label(self.kwbox, text=kw + " ·", bg=self.bar_bg, fg=self.readable(KW_NONE), font=("Malgun Gothic", 9, "bold"), padx=3, pady=6, cursor="hand2")
            lb.pack(side="left")
            self.bind_move(lb, lambda e, k=kw: self.kw_click(k))
            lb.bind("<Button-3>", self.menu)
            lb.bind("<Enter>", lambda e, w=lb: w.configure(bg=self.hover_bg))
            lb.bind("<Leave>", lambda e, w=lb: w.configure(bg=self.bar_bg))
            lb._original_color = KW_NONE
            self.kw_labels[kw] = lb
            if hasattr(self, "bar_percent"):
                self.resize_part(lb)
        # Tk 는 마지막 글자를 지워도 빈 틀을 줄이지 않는다 → 키워드가 없으면 틀째 뺀다 (12/22: 꺼도 그만큼 벌어져 있었다)
        if self.kw_labels:
            self.kwbox.pack(side="left", fill="y", after=self.buttons["문서등록대장"])
        else:
            self.kwbox.pack_forget()
        self.kw_paint()

    def kw_new(self, kw):
        return [r for r in self.kw_rows if r["kw"] == kw and r["id"] not in self.kw_seen]

    def kw_paint(self):
        for kw, lb in self.kw_labels.items():
            if not self.kw_ok or kw not in self.kw_counted:     # 아직 못 센 키워드 (방금 더한 것 포함)
                lb._original_color = KW_NONE
                lb.configure(text=kw + " ·", fg=self.readable(KW_NONE))
                continue
            n = len(self.kw_new(kw))
            lb._original_color = KW_NEW if n else KW_NONE
            lb.configure(text="%s %d" % (kw, n), fg=self.readable(lb._original_color))

    def kw_check(self):
        """엔진 `edufine kw` — 위젯 크롬이 떠 있고 로그인돼 있을 때만 센다(띄우지도·로그인하지도 않는다)."""
        if not configured() or not self.keywords() or not port_alive(PORTS["edufine"]):
            return
        if self.locks["edufine"].locked() or self.locks["kw"].locked():
            return                                   # 단추를 눌러 여는 중이거나 이미 세는 중 — 다음 차례에
        out, kws = [], self.keywords()
        self.run("edufine", "kw", what="kw", out=out)
        if not any(ln.startswith("KWOK") for ln in out):
            return                                   # KWSKIP·KWFAIL — 숫자는 그대로 둔다
        rows = []
        for ln in out:
            if ln.startswith("KW "):
                f = ln[3:].split("|", 5)
                if len(f) == 6:
                    rows.append(dict(zip(("id", "date", "from", "kw", "due", "title"), f)))
        self.kw_at = time.time()
        try:
            self.root.after(0, self.kw_apply, rows, kws)
        except Exception:
            pass                                     # 세는 동안 위젯을 껐다

    def kw_apply(self, rows, kws=None):
        today = datetime.now().strftime("%Y-%m-%d")
        kws = kws or self.keywords()
        for kw in kws:
            if kw not in self.kw_based:              # 처음 보는 키워드 — 어제까지 것은 본 것으로 치고 오늘 것만 새로
                self.kw_seen |= {r["id"] for r in rows if r["kw"] == kw and r["date"] < today}
                self.kw_based.add(kw)
        self.kw_rows, self.kw_ok, self.kw_counted = rows, True, set(kws)
        self.kw_save()
        self.kw_paint()

    def kw_save(self):
        live = {r["id"] for r in self.kw_rows}
        keep = [i for i in self.kw_seen if i in live] + [i for i in self.kw_seen if i not in live]
        self.kw_seen = set(keep[:1000])
        save_state(kw_seen=sorted(self.kw_seen), kw_based=sorted(self.kw_based))

    def kw_click(self, kw):
        if self.busy:
            return
        rows = [r for r in self.kw_rows if r["kw"] == kw]
        if not self.kw_ok or kw not in self.kw_counted:
            self.say("에듀파인을 한 번 열면 5분마다 세요", INK, 5000)
            return
        if not rows:
            self.request_click("edufine", "open", "문서등록대장")
            return
        self.kw_list(kw, rows)

    def kw_list(self, kw, rows):
        """목록 창 — 한 건 = NEW 딱지 + 굵은 제목 / 회색 «받은 날 · 마감 D-n · 보낸 곳». 새 것 먼저."""
        from datetime import date
        old = getattr(self, "kw_tip", None)
        if old is not None and old.winfo_exists():
            old.destroy()
        new_ids = {r["id"] for r in self.kw_new(kw)}
        rows = sorted(rows, key=lambda r: r["date"], reverse=True)
        rows = sorted(rows, key=lambda r: r["id"] not in new_ids)
        shown = rows[:8]                             # 화면 밖으로 안 넘치게 8건까지 — 나머지는 «외 N건»
        tip = tk.Toplevel(self.root)
        self.kw_tip = tip
        tip.overrideredirect(True)
        tip.attributes("-topmost", True)
        fr = tk.Frame(tip, bg=BG, highlightbackground=LINE, highlightthickness=2)
        fr.pack()
        head = "«%s» 들어간 공문 — 새 것 %d건 (최근 7일, 모두 %d건)" % (kw, len(new_ids), len(rows))
        tk.Label(fr, text=head, font=("Malgun Gothic", 9, "bold"), bg=BG, fg=INK, padx=12, pady=8).pack(anchor="w")
        today = date.today()
        for i, r in enumerate(shown):
            if i:
                tk.Frame(fr, bg=LINE, height=1).pack(fill="x", padx=12)
            box = tk.Frame(fr, bg=BG, padx=12, pady=5)
            box.pack(fill="x")
            top = tk.Frame(box, bg=BG)
            top.pack(fill="x")
            if r["id"] in new_ids:
                tk.Label(top, text="NEW", bg=KW_NEW, fg="white", font=("Malgun Gothic", 7, "bold"), padx=3).pack(side="left", anchor="n", padx=(0, 6), pady=2)
            tk.Label(top, text=r["title"], bg=BG, fg=INK, font=("Malgun Gothic", 10, "bold"), wraplength=440, justify="left").pack(side="left", anchor="w")
            sub = tk.Frame(box, bg=BG)
            sub.pack(fill="x")
            g = {"bg": BG, "fg": "#8a7a68", "font": ("Malgun Gothic", 8)}
            tk.Label(sub, text="%s 받음" % r["date"][5:].replace("-", "/"), **g).pack(side="left")
            if r["due"]:
                try:
                    left = (date.fromisoformat(r["due"]) - today).days
                    d = "마감 %s (%s)" % (r["due"][5:].replace("-", "/"), "오늘" if left == 0 else "D-%d" % left)
                    tk.Label(sub, text=" · ", **g).pack(side="left")
                    tk.Label(sub, text=d, bg=BG, fg="#c0392b" if left <= 3 else "#8a7a68",
                             font=("Malgun Gothic", 8, "bold" if left <= 3 else "normal")).pack(side="left")
                except ValueError:
                    pass
            if r["from"]:
                tk.Label(sub, text=" · " + r["from"][:30], **g).pack(side="left")
        if len(rows) > len(shown):
            tk.Label(fr, text="… 외 %d건은 문서등록대장에서" % (len(rows) - len(shown)), bg=BG, fg="#8a7a68",
                     font=("Malgun Gothic", 8), padx=12).pack(anchor="w")
        row = tk.Frame(fr, bg=BG)
        row.pack(pady=(8, 10))

        def seen_all():
            self.kw_seen |= {r["id"] for r in rows}
            self.kw_save()
            self.kw_paint()
            tip.destroy()

        def open_list():
            tip.destroy()
            self.request_click("edufine", "open", "문서등록대장")
        tk.Button(row, text="다 봤어요", font=("Malgun Gothic", 9, "bold"), bg=KW_NEW, fg="white", relief="flat", padx=10,
                  command=seen_all).pack(side="left", padx=4)
        tk.Button(row, text="문서등록대장 열기", font=("Malgun Gothic", 9), relief="flat", padx=10, command=open_list).pack(side="left", padx=4)
        tk.Button(row, text="닫기", font=("Malgun Gothic", 9), relief="flat", padx=10, command=tip.destroy).pack(side="left", padx=4)
        self.place_tip(tip)
        tip.after(30, lambda: tip.winfo_exists() and self.place_tip(tip))

    def kw_edit(self):
        """알림 키워드 바꾸기 — 쉼표로 여러 개(최대 3개), 한 글자는 안 된다(에듀파인 화면도 1자 검색은 막는다). 비우면 알림 끔."""
        tip, fr = self.popup("문서등록대장 제목에 이 낱말이 들어간 공문이 오면 알려 드려요.\n"
                             "쉼표로 여러 개 (최대 3개, 두 글자 이상). 다 지우면 알림을 꺼요.")
        var = tk.StringVar(value=", ".join(self.keywords()))
        ent = tk.Entry(fr, textvariable=var, font=("Malgun Gothic", 10), width=30)
        ent.pack(padx=12, pady=(0, 6))
        ent.focus_set()
        msg = tk.Label(fr, text="", bg=BG, fg="#c0392b", font=("Malgun Gothic", 8))
        msg.pack()
        row = tk.Frame(fr, bg=BG)
        row.pack(pady=(4, 10))

        def save():
            kws, bad = [], []
            for k in var.get().replace("，", ",").split(","):
                k = " ".join(k.split())
                if k and k not in kws:
                    (kws if len(k) >= 2 and "|" not in k else bad).append(k)
            if bad:
                msg.configure(text="두 글자 이상만 돼요 (| 는 못 써요): " + ", ".join(bad))
                return
            if len(kws) > 3:
                msg.configure(text="최대 3개까지예요")
                return
            try:
                c = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
                c["alert_keywords"] = kws
                BASE.mkdir(parents=True, exist_ok=True)
                tmp = CONFIG.with_suffix(".json.tmp")
                tmp.write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
                os.replace(tmp, CONFIG)
            except Exception as e:
                msg.configure(text="저장 못 했어요: %s" % e)
                return
            tip.destroy()
            self.kw_rows = [r for r in self.kw_rows if r["kw"] in kws]
            self.kw_build()
            self.say("키워드: " + (", ".join(kws) if kws else "끔"), "#2f7d4f")
            threading.Thread(target=self.kw_check, daemon=True).start()
        ent.bind("<Return>", lambda e: save())
        tk.Button(row, text="저장", font=("Malgun Gothic", 9, "bold"), bg="#2f7d4f", fg="white", relief="flat", padx=10,
                  command=save).pack(side="left", padx=4)
        tk.Button(row, text="닫기", font=("Malgun Gothic", 9), relief="flat", padx=10, command=tip.destroy).pack(side="left", padx=4)
        self.place_tip(tip)

    # ── 설정·닫기 ──
    def open_setup(self):
        # 마우스로 고르는 설정 창 (클로드 없이 쓰는 선생님도 같은 창). 검은 창판(바로가기_설정.py)은 클로드 지시서용으로 남겨 둔다
        subprocess.Popen([str(PY.with_name("pythonw.exe")), str(HERE / "바로가기_설정창.pyw")], cwd=str(HERE), env=ENV)
        self.say("설정 창에서 마쳐 주세요", INK, 8000)

    def close_chrome(self):
        def fn():
            for site in ("neis", "edufine"):
                self.run(site, "close", what="close " + site)
            self.root.after(0, self.say, "닫았어요")
        threading.Thread(target=fn, daemon=True).start()

    def mainloop(self):
        self.root.after(200, self.keep_visible)      # 저장해 둔 자리가 지금 화면 밖이면 바로 안으로 (크기가 잡힌 뒤)
        self.tick()
        self.root.after(WARM_EVERY, self.loop_warm)
        self.root.after(RELAUNCH_EVERY, self.loop_relaunch)
        log_line("widget  시작 (설정 %s)" % CONFIG)
        self.root.after(800, self.boot_check, 0)
        self.root.mainloop()

    def boot_check(self, n):
        """껐다 켠 직후엔 몇십 초 동안 설정 파일을 못 읽은 적이 있다 (11/09·11/10) — 바로 «인증서 설정부터» 를 띄우지 않고
        5초마다 2분까지 다시 본다. 그동안은 «준비 중», 끝내 못 읽을 때만 안내한다."""
        if configured(tries=1):
            if n:
                log_line("widget  켠 뒤 %d초 만에 설정을 읽음" % (n * 5))
                self.say("준비됐어요", INK, 2000)
            if self.prewarm:
                self.root.after(700, lambda: self.warm_all(True))
            return
        if n < 24:
            if not self.busy and not self.status.cget("text"):
                self.show_status("준비 중…", "#8a7a68")
            self.root.after(5000, self.boot_check, n + 1)
            return
        self.say("오른쪽 클릭 → 인증서 설정부터 해 주세요", "#c0392b", 15000)


def breakaway():
    """클로드(코드 화면)가 띄운 명령은 «잡(job)»으로 묶여서, 클로드 쪽 프로세스가 끝나거나 죽으면 같이 죽는다
    (10/16 엔드투엔드 실측: 클로드 프로세스를 끊자 위젯도 사라짐). 잡 안에서 시작됐으면 잡 밖으로 나를 다시 띄우고 끝낸다."""
    if "--unjobbed" in sys.argv:
        return False
    try:
        k = ctypes.windll.kernel32
        injob = ctypes.c_int(0)
        if not k.IsProcessInJob(k.GetCurrentProcess(), None, ctypes.byref(injob)) or not injob.value:
            return False
        flags = 0x01000000 | 0x00000008 | 0x00000200          # CREATE_BREAKAWAY_FROM_JOB | DETACHED | NEW_PROCESS_GROUP
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--unjobbed"], cwd=str(HERE),
                         creationflags=flags, close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False          # 잡이 breakaway 를 안 허용하면 그냥 이대로 돈다


# school-widget-loader-v1
def _school_widget(host):
    import os, runpy
    from pathlib import Path
    kind = "shortcut"
    base = Path(os.environ["LOCALAPPDATA"]) / "SchoolWidgetUpdates" / kind
    def create(folder):
        ui = runpy.run_path(str(folder / "ui.py"))["extend"](host)
        return runpy.run_path(str(folder / "client.py"))["attach"](ui, base, kind)

    # An interrupted trial never replaces the last working release.
    pending, trial = base / "pending", base / "trial"
    active, previous = base / "active", base / "previous"
    if not active.exists() and previous.exists():
        previous.rename(active)
    if trial.exists() and active.exists():
        import shutil
        shutil.rmtree(trial, ignore_errors=True)
    if pending.exists() and not trial.exists():
        try:
            pending.rename(trial)
            candidate = create(trial)
            class Trial(candidate):
                def __init__(self):
                    super().__init__()
                    self.root.after(750, self.accept_update)

                def accept_update(self):
                    import shutil
                    if not self.root.winfo_exists() or not trial.exists():
                        return
                    if previous.exists():
                        shutil.rmtree(previous)
                    if active.exists():
                        active.rename(previous)
                    try:
                        trial.rename(active)
                    except OSError:
                        if not active.exists() and previous.exists():
                            previous.rename(active)
            return Trial
        except Exception:
            pass
    try:
        return create(active)
    except Exception:
        if previous.exists():
            return create(previous)
        return host


if __name__ == "__main__":
    def Widget(_original=Widget):
        try:
            current = _school_widget(_original)
        except Exception:
            current = _original
        return current()
# end-school-widget-loader


if __name__ == "__main__":
    if breakaway():
        sys.exit(0)
    if single_instance():      # 이미 떠 있다 → 그 위젯을 앞으로 꺼내고 나는 끝
        sys.exit(0)
    Widget().mainloop()
