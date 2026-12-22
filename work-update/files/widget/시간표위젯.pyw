# -*- coding: utf-8 -*-
"""다음 시간 · 다다음 시간 위젯 — 컴시간알리미 웹에서 내 시간표를 읽어 화면 구석에 띄운다.

  .\\.venv\\Scripts\\pythonw.exe widget\\시간표위젯.pyw

  ┌ 시간표 · (선생님)  12:30 ───────────┐
  │ 다음    3교시 10:50   2-4 기가A      │   노란 글씨 = 컴시간에서 «변경» 으로 표시된 칸
  │ 그다음  4교시 11:45   공강           │   (원래 있던 수업이 빠졌으면 «공강 · 2-2 빠짐»)
  └──────────────────────────────────────┘
  - 30분마다(설정) 컴시간을 다시 읽는다. 지난번과 달라졌으면 제목에 «★ 바뀜» 이 뜬다 (위젯을 두 번 누르면 꺼진다).
  - 두 번 누르기 / 오른쪽 클릭 → [이번 주] 표 · [설정] 탭 (학교코드 · 학교 찾기 · 선생님 · 새로고침 간격 · 시작프로그램)
  - 끌어서 옮길 수 있다. 자리는 기억한다.

설정·자리·마지막으로 읽은 시간표는 %LOCALAPPDATA%\\neis-automation\\ 에 둔다 (저장소 밖 — 선생님 이름이 들어가므로).
안 될 때: 같은 폴더 timetable_widget.log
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
import tkinter.font as tkfont
from datetime import date, datetime, timedelta
from pathlib import Path
from tkinter import ttk

FROZEN = getattr(sys, "frozen", False)          # exe 로 묶여 돌고 있나 (배포용 — 키트 없이 혼자 돈다)
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import 시간표_엔진 as engine  # noqa: E402

def _frozen_base():
    """exe 의 설정 폴더. 2026-11-14 실측: 클로드 데스크톱 앱(MSIX) 안에서 띄운 위젯이 [저장]한 설정은
    윈도우가 몰래 %LOCALAPPDATA%\\Packages\\Claude_*\\LocalCache\\Local\\시간표위젯 으로 옮겨 쓴다.
    컴퓨터를 켤 때 시작프로그램이 띄운 위젯은 원래 자리를 읽으므로 «다음날 미리 보기» 체크가 풀린 채 떴다.
    그 숨은 자리에 설정이 있으면 누가 띄우든 그 실제 위치를 직접 쓴다 (teacher_config._find_config_dir 와 같은 방법)."""
    local = Path(os.environ.get("LOCALAPPDATA", Path.home()))
    try:
        hidden = [p.parent for p in (local / "Packages").glob("Claude_*/LocalCache/Local/시간표위젯/timetable_widget.json")]
    except OSError:
        hidden = []
    return hidden[0] if hidden else local / "시간표위젯"


if FROZEN:
    BASE = _frozen_base()
else:                                            # 키트 안: 다른 위젯과 같은 설정 폴더 (클로드 앱 MSIX 함정을 teacher_config 가 피한다)
    sys.path.insert(0, str(HERE.parent))
    import teacher_config  # noqa: E402
    BASE = teacher_config.CONFIG_DIR
CONF = BASE / "timetable_widget.json"
STATE = BASE / "timetable_state.json"
CACHE = BASE / "timetable_cache.json"
LOG = BASE / "timetable_widget.log"
NO_WINDOW = 0x08000000
STARTUP_LNK = Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs\Startup\시간표위젯.lnk"

# time_fix: 컴시간 일과시간과 실제가 다를 때 {"5": "13:20"} (점심시간 때문에 5교시가 늦는 학교 등)
DEFAULTS = {"school": "", "teacher": "", "refresh_min": 30, "lesson_min": 45, "time_fix": {},
            "show_next_day": False}   # 11/12 선생님 요청: 기본은 «오늘 것만» — 다음날 시간표는 설정에서 켜야 보인다
# 배경색 — 기본(검정) + 파스텔 10가지. 글자색은 배경을 보고 대비를 계산해 자동으로 고른다 (theme_colors)
THEMES = [("기본", "#18181b"), ("벚꽃", "#f9d5dc"), ("복숭아", "#fddcc4"), ("레몬", "#fff3b8"), ("연두", "#e3f2c1"),
          ("민트", "#c9efdf"), ("하늘", "#cfe6f7"), ("라벤더", "#ded6f5"), ("라일락", "#f1d6ee"), ("크림", "#faf3e3"),
          ("구름", "#e6e8ec")]


def _lum(hexcolor):
    """WCAG 상대 휘도 (0=검정 ~ 1=흰색)."""
    rgb = [int(hexcolor[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    rgb = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def theme_colors(bg):
    """배경에 맞춰 {bg, ink(본문), gray(보조), accent(변경 표시)} — 모두 대비 4.5:1 이상이 되는 첫 후보를 고른다.
    어두운 배경엔 밝은 글자·노란 변경, 밝은(파스텔) 배경엔 짙은 글자·짙은 빨강 변경."""
    dark = _lum(bg) < 0.25

    def pick(cands):
        ok = [c for c in cands if contrast(c, bg) >= 4.5]
        return ok[0] if ok else max(cands, key=lambda c: contrast(c, bg))
    if dark:
        return {"bg": bg, "ink": pick(["#ffffff"]), "gray": pick(["#a1a1aa", "#d4d4d8"]), "accent": pick(["#facc15", "#fde047"])}
    return {"bg": bg, "ink": pick(["#1f2328", "#000000"]), "gray": pick(["#57606a", "#4b5563", "#374151"]),
            "accent": pick(["#c0262d", "#a4161a", "#8b1014"])}
FONT, FONTB = ("맑은 고딕", 9), ("맑은 고딕", 9, "bold")
VERSION = "1.4"
SCALE_MIN, SCALE_MAX = 0.8, 2.5          # 위젯 크기 (1 = 처음 크기). 오른쪽 아래 모서리를 끌거나 Ctrl+휠
DAYS = "월화수목금토일"


def log(msg):
    try:
        BASE.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(datetime.now().strftime("%m-%d %H:%M:%S ") + msg + "\n")
    except Exception:
        pass


def read_json(p, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def write_json(p, obj):
    try:
        BASE.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as e:
        log("저장 실패 %s: %s" % (p.name, e))


def load_conf():
    """설정 = 기본값 ← 배포판에 넣은 학교 기본값(시간표_기본값.json) ← 선생님 설정.
    시간표_기본값.json 은 exe 를 만들 때만 끼워 넣는다 (학교코드가 들어가므로 저장소에 두지 않는다)."""
    built = built_defaults()
    conf = {**DEFAULTS, **built, **read_json(CONF, {})}
    if not str(conf.get("school") or "").strip() and built.get("school"):
        conf["school"] = built["school"]          # 교내용: 학교코드가 비면 우리 학교 코드로 (2026-11-12 선생님 요청)
    return conf


def built_defaults():
    """exe 에 끼워 넣은 학교 기본값. 1순위 모듈(시간표_기본값.py — 프로그램 안에 묶여 파일 읽기 실패가 없다),
    2순위 같은 내용의 json. 둘 다 exe 를 만들 때만 넣는다 (학교코드가 들어가므로 저장소에 두지 않는다)."""
    try:
        import 시간표_기본값 as b                  # noqa: 빌드 때만 있다
        built = dict(b.DEFAULTS)
    except Exception:
        built = read_json(Path(getattr(sys, "_MEIPASS", HERE)) / "시간표_기본값.json", {})
    built.pop("teacher", None)                    # 선생님 이름은 기본값으로 두지 않는다 — 처음에 묻는다
    return built


def run_engine(args):
    """엔진을 같은 프로그램 안에서 부른다 (스레드에서). args: ["--school", s, "--teacher", t] 또는 ["--search", 이름]"""
    a = dict(zip(args[::2], args[1::2]))
    try:
        if "--search" in a:
            return {"ok": True, "schools": engine.search(a["--search"])}
        return {"ok": True, **engine.fetch(a["--school"], a.get("--teacher", "").strip())}
    except Exception as e:
        return {"ok": False, "error": (str(e).splitlines() or [type(e).__name__])[0][:200]}


def period_times(data, fix=None):
    """교시별 (시, 분) — 컴시간 «1(09:00)» 에 설정의 time_fix 를 덮는다."""
    times = []
    for i, t in enumerate(data.get("times") or []):
        v = (fix or {}).get(str(i + 1)) or (t.split("(")[1].rstrip(")") if "(" in t else "")
        try:
            hh, mm = v.split(":")
            times.append((int(hh), int(mm)))
        except Exception:
            times.append(None)
    return times


def parse_fix(text):
    """«5=13:20, 6=14:15» → {"5": "13:20", "6": "14:15"} (틀리면 ValueError)"""
    out = {}
    for part in re.split(r"[,\s]+", text.strip()):
        if not part:
            continue
        m = re.fullmatch(r"(\d{1,2})\s*(?:교시)?\s*=\s*(\d{1,2}):(\d{2})", part)
        if not m or int(m.group(2)) > 23 or int(m.group(3)) > 59:
            raise ValueError(part)
        out[str(int(m.group(1)))] = "%02d:%s" % (int(m.group(2)), m.group(3))
    return out


# ── 시간표 → 교시 칸 ──────────────────────────────────────────────
def build_slots(data, lesson_min, fix=None):
    """[{start, end, day, p, items:[...], removed:[...], hidden}] — 이번 주·다음 주, 교시 순서대로."""
    times = period_times(data, fix)
    slots = []
    for w in data.get("weeks") or []:
        try:
            monday = date.fromisoformat(w["start"])
        except Exception:
            continue
        try:
            limit = date.fromisoformat(w.get("limit") or "")
            if limit.year < 2014:
                limit = None
        except Exception:
            limit = None
        for d in range(1, 6):
            day = monday + timedelta(days=d - 1)
            n = int((w.get("perDay") or {}).get(str(d), 0) or 0)
            for p in range(1, n + 1):
                if p > len(times) or not times[p - 1]:
                    continue
                start = datetime.combine(day, datetime.min.time()).replace(hour=times[p - 1][0], minute=times[p - 1][1])
                here = [l for l in w.get("lessons", []) if l["d"] == d and l["p"] == p]
                slots.append({"start": start, "end": start + timedelta(minutes=lesson_min), "day": day, "p": p,
                              "items": [l for l in here if not l.get("removed")],
                              "removed": [l for l in here if l.get("removed")],
                              "hidden": bool(limit and day >= limit)})
    slots.sort(key=lambda s: s["start"])
    return slots


def upcoming(slots, now):
    """보여 줄 교시들. 교시가 시작해도 «수업 시간의 절반»이 지날 때까지는 그 교시를 맨 위에 남긴다
    (2026-11-11 선생님 요청: 5교시가 끝나면 6교시 · 다음날 1교시 → 6교시 중간이 지나면 다음날 1교시 · 2교시)."""
    return [s for s in slots if s["start"] + (s["end"] - s["start"]) / 2 > now]


def visible(slots, now, show_next_day):
    """위젯 두 줄에 보여 줄 (교시들, 줄 글자들).
    show_next_day 가 꺼져 있으면(기본) 오늘 교시만 — 오늘 수업이 끝나면 다음날 것을 미리 보여 주지 않는다
    (2026-11-12 선생님 요청: 다음날 시간표가 미리 뜨면 마음이 불편하다)."""
    up = upcoming(slots, now)
    if not show_next_day:
        up = [s for s in up if s["day"] == now.date()]
    lines = [slot_text(s) for s in up[:2]]
    if not lines:
        if show_next_day:
            lines.append(("", "다음 주 시간표가 아직 없어요", False))
        elif any(s["day"] == now.date() for s in slots):
            lines.append(("", "오늘 수업 끝! 수고하셨어요", False))
        else:
            lines.append(("", "오늘은 수업이 없어요", False))
    elif len(lines) == 1 and not show_next_day:
        lines.append(("", "오늘 마지막 수업이에요", False))
    while len(lines) < 2:
        lines.append(("", "", False))
    return up, lines


def slot_text(s):
    """(왼쪽 «3교시 10:50», 오른쪽 «2-4 기가A», 노란색?)"""
    today = date.today()
    pre = "" if s["day"] == today else ("내일 " if s["day"] == today + timedelta(days=1) else DAYS[s["day"].weekday()] + " ")
    left = "%s%d교시 %s" % (pre, s["p"], s["start"].strftime("%H:%M"))
    if s["hidden"]:
        return left, "아직 공개 안 됨", False
    if s["items"]:
        right = ", ".join("%d-%d %s" % (l["g"], l["c"], l["subj"]) for l in s["items"])
        changed = any(l.get("changed") for l in s["items"]) or bool(s["removed"])
        return left, right + (" · 변경" if changed else ""), changed
    if s["removed"]:
        return left, "공강 · " + ", ".join("%d-%d" % (l["g"], l["c"]) for l in s["removed"]) + " 빠짐", True
    return left, "공강", False


def signature(data):
    return json.dumps([(w.get("start"), sorted((l["d"], l["p"], l["g"], l["c"], l["subj"], bool(l.get("removed")))
                                               for l in w.get("lessons", []))) for w in data.get("weeks") or []],
                      ensure_ascii=False)


# ── 모니터 ───────────────────────────────────────────────────────
def on_some_monitor(x, y):
    try:
        return bool(ctypes.windll.user32.MonitorFromPoint(wt.POINT(int(x) + 20, int(y) + 10), 0))   # 0 = 없으면 NULL
    except Exception:
        return True


def set_startup(on):
    try:
        if on:
            if FROZEN:
                target, args, wd = Path(sys.executable), "", Path(sys.executable).parent
            else:
                target, args, wd = Path(sys.executable).with_name("pythonw.exe"), '"%s"' % Path(__file__).resolve(), HERE.parent
            q = lambda s: str(s).replace("'", "''")
            ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s');$s.TargetPath='%s';"
                  "$s.Arguments='%s';$s.WorkingDirectory='%s';$s.Save()") % (q(STARTUP_LNK), q(target), q(args), q(wd))
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=NO_WINDOW, timeout=30)
        elif STARTUP_LNK.exists():
            STARTUP_LNK.unlink()
    except Exception as e:
        log("시작프로그램 %s 실패: %s" % ("등록" if on else "빼기", e))
    return STARTUP_LNK.exists()


# ── 위젯 ─────────────────────────────────────────────────────────
class Widget:
    def __init__(self):
        self.conf = load_conf()
        self.state = read_json(STATE, {})
        self.data = read_json(CACHE, {})
        self.note = ""
        self.fetching = False
        self.win = None

        r = self.root = tk.Tk()
        r.title("시간표 위젯")
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        r.attributes("-alpha", 0.92)
        self.col = theme_colors(dict(THEMES).get(self.conf.get("theme"), THEMES[0][1]))
        sw, sh = r.winfo_screenwidth(), r.winfo_screenheight()
        x, y = self.state.get("x", sw - 300), self.state.get("y", sh - 170)
        if not on_some_monitor(x, y):
            x, y = sw - 300, sh - 170
        r.geometry("+%d+%d" % (x, y))

        self.scale = min(SCALE_MAX, max(SCALE_MIN, float(self.state.get("scale", 1.0) or 1.0)))
        self.f = tkfont.Font(family="맑은 고딕", size=9)
        self.fb = tkfont.Font(family="맑은 고딕", size=9, weight="bold")
        self.title = tk.Label(r, font=self.fb, anchor="w")
        self.title.grid(row=0, column=0, columnspan=4, sticky="w", padx=(12, 12), pady=(6, 2))
        self.rows = []
        for i, name in enumerate(("다음", "그다음")):
            a = tk.Label(r, text=name, font=self.f, anchor="w", width=5)
            b = tk.Label(r, font=self.f, anchor="w")
            c = tk.Label(r, font=self.fb, anchor="w")
            a.grid(row=i + 1, column=0, sticky="w", padx=(12, 0))
            b.grid(row=i + 1, column=1, sticky="w", padx=(0, 8))
            c.grid(row=i + 1, column=2, sticky="w", padx=(0, 4))
            self.rows.append((a, b, c))
        self.spacer = tk.Frame(r, height=6)
        self.spacer.grid(row=3, column=0)
        # 크기 손잡이 — 오른쪽 아래 모서리. 끌면 글씨와 위젯이 같이 커진다 (2026-11-12 선생님 요청)
        self.grip = tk.Label(r, text="◢", font=("맑은 고딕", 8), cursor="size_nw_se", padx=2, pady=0)
        self.grip.grid(row=2, column=3, rowspan=2, sticky="se", padx=(0, 6), pady=(0, 3))   # 제 칸을 가져 글자를 가리지 않는다
        self.grip.bind("<ButtonPress-1>", self.grip_start)
        self.grip.bind("<B1-Motion>", self.grip_move)
        self.grip.bind("<ButtonRelease-1>", self.grip_end)
        self.set_scale(self.scale)
        self.apply_theme()
        self.round_size = None
        r.bind("<Configure>", lambda e: e.widget is r and self.round_corners())

        self.menu = tk.Menu(r, tearoff=0)
        self.menu.add_command(label="이번 주 시간표", command=lambda: self.open_window(0))
        self.menu.add_command(label="설정", command=lambda: self.open_window(1))
        self.menu.add_command(label="지금 새로고침", command=self.refresh)
        self.menu.add_command(label="크기 원래대로", command=lambda: self.set_scale(1.0, save=True))
        self.menu.add_separator()
        self.menu.add_command(label="끄기", command=r.destroy)
        for w in [r, self.title] + [x for row in self.rows for x in row]:
            w.bind("<ButtonPress-1>", self.drag_start)
            w.bind("<B1-Motion>", self.drag_move)
            w.bind("<ButtonRelease-1>", self.drag_end)
            w.bind("<Double-Button-1>", lambda e: self.open_window(0))
            w.bind("<Button-3>", lambda e: self.menu.tk_popup(e.x_root, e.y_root))
            w.bind("<Control-MouseWheel>", lambda e: self.set_scale(self.scale * (1.1 if e.delta > 0 else 1 / 1.1), save=True))

        self.draw()
        r.after(300, self.refresh)
        r.after(30000, self.tick)
        if not CONF.exists():                    # 맨 처음 한 번만 — 그 뒤로는 [설정] 탭에서 바꾼다
            r.after(400, self.first_run)
        elif not self.conf["school"] or not self.conf["teacher"]:
            r.after(500, lambda: self.open_window(1))

    # ── 맨 처음: 선생님 이름 묻기 ───────────────────────────────
    def first_run(self):
        d = self.first = tk.Toplevel(self.root)
        d.title("시간표 위젯 — 처음 설정")
        d.attributes("-topmost", True)
        d.resizable(False, False)
        f = ttk.Frame(d, padding=16)
        f.pack()
        ttk.Label(f, text="처음 오셨네요! 컴시간알리미에 적힌 선생님 이름을 넣어 주세요.",
                  font=("맑은 고딕", 10, "bold")).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
        ttk.Label(f, text="선생님 이름").grid(row=1, column=0, sticky="w", pady=4)
        v_name = tk.StringVar()
        e = ttk.Entry(f, textvariable=v_name, width=16)
        e.grid(row=1, column=1, sticky="w")
        ttk.Label(f, text="학교코드").grid(row=2, column=0, sticky="w", pady=4)
        built_school = str(built_defaults().get("school") or "")
        v_school = tk.StringVar(value=str(self.conf["school"] or built_school))
        ttk.Entry(f, textvariable=v_school, width=10).grid(row=2, column=1, sticky="w")
        ttk.Label(f, text="우리 학교 코드가 미리 들어가 있어요 — 이름만 넣으시면 됩니다." if built_school else
                  "학교코드를 모르면 비워 두세요 — 다음 화면 [설정]의 «학교 찾기»로 고를 수 있어요.",
                  foreground="#666").grid(row=3, column=0, columnspan=2, sticky="w")
        log("처음 설정 창 — 학교코드 칸: %s" % ("채워짐" if v_school.get() else "비어 있음"))
        msg = ttk.Label(f, foreground="#c00", wraplength=380)
        msg.grid(row=4, column=0, columnspan=2, sticky="w", pady=(8, 0))
        btn = ttk.Button(f, text="시작하기")
        btn.grid(row=5, column=1, sticky="e", pady=(8, 0))

        def done(res, name, school):
            if not d.winfo_exists():
                return
            btn.state(["!disabled"])
            if not res.get("ok"):
                msg.config(text="컴시간을 못 읽었어요: %s\n인터넷을 확인하고 다시 눌러 주세요." % res.get("error"))
                return
            if not res.get("found"):
                msg.config(text="컴시간(%s)에 «%s» 선생님이 없어요. 컴시간에 적힌 그대로 넣어 주세요 (예: 끝에 * 가 붙는 학교도 있어요)."
                           % (res.get("school") or school, name))
                return
            self.save_first(school, name)
            self.got(res, dict(self.conf))
            d.destroy()

        def go(*_):
            name, school = v_name.get().strip(), (v_school.get().strip() or built_school)
            if not name:
                msg.config(text="선생님 이름을 넣어 주세요.")
                return
            if not school:                         # 학교코드 모름 → 이름만 저장하고 설정 탭의 학교 찾기로
                self.save_first("", name)
                d.destroy()
                self.open_window(1)
                return
            if not school.isdigit():
                msg.config(text="학교코드는 숫자입니다.")
                return
            msg.config(text="컴시간에서 확인하는 중…", foreground="#666")
            btn.state(["disabled"])
            threading.Thread(target=lambda: self.root.after(0, lambda r=run_engine(
                ["--school", school, "--teacher", name]): (msg.config(foreground="#c00"), done(r, name, school))),
                daemon=True).start()

        btn.config(command=go)
        e.bind("<Return>", go)
        d.protocol("WM_DELETE_WINDOW", lambda: None)   # 이름을 넣기 전엔 닫지 않는다 (끄려면 위젯 오른쪽 클릭 → 끄기)
        d.update_idletasks()
        sw, sh = d.winfo_screenwidth(), d.winfo_screenheight()
        d.geometry("+%d+%d" % ((sw - d.winfo_reqwidth()) // 2, (sh - d.winfo_reqheight()) // 3))
        e.focus_force()

    def save_first(self, school, name):
        self.conf = {**self.conf, "school": school, "teacher": name}
        write_json(CONF, self.conf)
        if FROZEN:
            set_startup(True)                     # 배포판: 처음 한 번 켜 두면 다음부터 컴퓨터 켤 때 같이 뜬다 (설정에서 끌 수 있다)
        self.draw()

    def apply_theme(self, name=None):
        """배경색을 바꾸고 글자색을 그 배경에 맞춰 다시 칠한다 (설정에서 색을 누르면 바로 바뀐다)."""
        if name is not None:
            self.col = theme_colors(dict(THEMES).get(name, THEMES[0][1]))
        c = self.col
        self.root.configure(bg=c["bg"])
        self.spacer.configure(bg=c["bg"])
        self.title.configure(bg=c["bg"], fg=c["gray"])
        self.grip.configure(bg=c["bg"], fg=c["gray"])
        for a, b, cc in self.rows:
            a.configure(bg=c["bg"], fg=c["gray"])
            b.configure(bg=c["bg"], fg=c["ink"])
            cc.configure(bg=c["bg"], fg=c["ink"])
        if name is not None:
            self.draw()

    # ── 크기 ──
    def set_scale(self, s, save=False):
        """글씨 크기를 바꾸면 라벨·창이 따라 커진다 (창 크기를 따로 정하지 않으므로)."""
        self.scale = min(SCALE_MAX, max(SCALE_MIN, s))
        size = max(7, round(9 * self.scale))
        if self.f.cget("size") != size:
            self.f.configure(size=size)
            self.fb.configure(size=size)
            self.grip.configure(font=("맑은 고딕", max(8, round(8 * self.scale))))
        if save:
            self.state["scale"] = round(self.scale, 2)
            write_json(STATE, self.state)

    def grip_start(self, e):
        self.g0 = (e.x_root, self.scale, max(1, self.root.winfo_width()))

    def grip_move(self, e):
        x0, s0, w0 = self.g0
        self.set_scale(s0 * (w0 + e.x_root - x0) / w0)

    def grip_end(self, e):
        self.set_scale(self.scale, save=True)
        # 커진 위젯이 화면 밖으로 나가면 안쪽으로 당긴다
        self.root.update_idletasks()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        x, y = self.root.winfo_x(), self.root.winfo_y()
        w, h = self.root.winfo_width(), self.root.winfo_height()
        if on_some_monitor(x, y) and not on_some_monitor(x + w - 30, y + h - 20) and x + w > sw:
            self.root.geometry("+%d+%d" % (max(0, sw - w - 8), y if y + h < sh else max(0, sh - h - 48)))
            self.drag_end(None)

    def pick_theme(self, name):
        """설정의 색 칸을 누르면 — 바로 바꾸고 바로 저장한다 ([저장]을 안 눌러도 된다)."""
        self.conf["theme"] = name
        saved = read_json(CONF, {})
        saved["theme"] = name
        write_json(CONF, saved)
        self.apply_theme(name)
        self.mark_swatch()

    def mark_swatch(self):
        cur = self.conf.get("theme") if self.conf.get("theme") in dict(THEMES) else THEMES[0][0]
        for name, b in self.swatches.items():
            b.configure(highlightbackground="#2563eb" if name == cur else "#d0d0d0",
                        highlightcolor="#2563eb" if name == cur else "#d0d0d0",
                        text=("✓" + name) if name == cur else name)

    def round_corners(self):
        """클로드 사용량 위젯처럼 모서리를 둥글게 — 크기가 바뀔 때마다 둥근 영역을 다시 씌운다."""
        try:
            w, h = self.root.winfo_width(), self.root.winfo_height()
            if (w, h) == self.round_size or w < 20:
                return
            self.round_size = (w, h)
            rad = int(14 * self.root.winfo_fpixels("1i") / 96)
            hwnd = int(self.root.wm_frame(), 16)
            rgn = ctypes.windll.gdi32.CreateRoundRectRgn(0, 0, w + 1, h + 1, rad, rad)
            ctypes.windll.user32.SetWindowRgn(hwnd, rgn, True)      # 영역은 창이 가져간다 (지우지 않는다)
        except Exception as e:
            log("둥근 모서리: %s" % e)

    # 끌기
    def drag_start(self, e):
        self.sx, self.sy, self.wx, self.wy = e.x_root, e.y_root, self.root.winfo_x(), self.root.winfo_y()

    def drag_move(self, e):
        self.root.geometry("+%d+%d" % (self.wx + e.x_root - self.sx, self.wy + e.y_root - self.sy))

    def drag_end(self, e):
        self.state.update(x=self.root.winfo_x(), y=self.root.winfo_y())
        write_json(STATE, self.state)

    # 30초마다: 시각이 흘렀으니 다시 그리기 · 자리 되돌리기 · 때가 되면 새로 읽기
    def tick(self):
        try:
            x, y = self.state.get("x"), self.state.get("y")
            if x is not None and (self.root.winfo_x(), self.root.winfo_y()) != (x, y) and on_some_monitor(x, y):
                self.root.geometry("+%d+%d" % (x, y))     # 켤 때 왼쪽 모니터가 늦게 잡힌 경우
            self.root.attributes("-topmost", True)
            last = self.data.get("_at")
            every = max(5, int(self.conf.get("refresh_min") or 30))
            fail = self.note.startswith("갱신 실패")
            if not last or datetime.now() - datetime.fromisoformat(last) > timedelta(minutes=2 if fail else every):
                self.refresh()
            self.draw()
        except Exception as e:
            log("tick: %s" % e)
        self.root.after(30000, self.tick)

    def refresh(self):
        if self.fetching or not self.conf["school"] or not self.conf["teacher"]:
            self.draw()
            return
        self.fetching = True
        conf = dict(self.conf)
        threading.Thread(target=lambda: self.root.after(0, self.got, run_engine(
            ["--school", str(conf["school"]), "--teacher", conf["teacher"]]), conf), daemon=True).start()

    def got(self, res, conf):
        self.fetching = False
        if conf["school"] != self.conf["school"] or conf["teacher"] != self.conf["teacher"]:
            return self.refresh()                   # 읽는 사이에 설정이 바뀜
        if not res.get("ok"):
            self.note = "갱신 실패"
            self.data["_at"] = datetime.now().isoformat(timespec="seconds")
            log("읽기 실패: %s" % res.get("error"))
        elif not res.get("found"):
            self.note = "선생님 이름을 못 찾음"
            self.data = {**res, "_at": datetime.now().isoformat(timespec="seconds"), "_key": [conf["school"], conf["teacher"]]}
        else:
            sig = signature(res)
            old = self.data.get("_sig") if self.data.get("_key") == [conf["school"], conf["teacher"]] else None
            # 첫 배포판은 11/11 15:48 컴시간 변경 뒤 시작일·일과시간 없이 읽은 «깨진 시간표»를 저장해 두었다 →
            # 그것과 비교하면 새 판으로 바꾼 순간 가짜 «★ 바뀜» 이 뜬다. 깨진 저장본과는 비교하지 않는다.
            if not self.data.get("times") or any(not w.get("start") for w in self.data.get("weeks") or []):
                old = None
                self.state.pop("changed_at", None)          # 깨진 판이 띄워 둔 가짜 «★ 바뀜» 도 지운다
                write_json(STATE, self.state)
            if old and old != sig:
                self.state["changed_at"] = datetime.now().strftime("%m/%d %H:%M")
                write_json(STATE, self.state)
                log("시간표가 바뀜")
            self.note = ""
            self.data = {**res, "_at": datetime.now().isoformat(timespec="seconds"), "_sig": sig,
                         "_key": [conf["school"], conf["teacher"]]}
            write_json(CACHE, self.data)
        self.draw()
        if self.win and self.win.winfo_exists():
            self.teacher_box["values"] = sorted(set(self.data.get("teachers") or []))
            self.fill_week()

    def draw(self):
        c = self.conf
        at = self.data.get("_at", "")
        at = at[11:16] if len(at) >= 16 else ""
        head = "시간표 · %s  %s" % (c["teacher"] or "선생님 미설정", at)
        if self.fetching and not at:
            head += "  읽는 중…"
        if self.note:
            head += "  · " + self.note
        changed = self.state.get("changed_at")
        if changed:
            head += "  ★ 바뀜 " + changed[-5:]
        self.title.config(text=head, fg=self.col["accent"] if changed else self.col["gray"])

        names = ("다음", "그다음")
        if not c["school"] or not c["teacher"]:
            lines = [("", "오른쪽 클릭 → 설정", False), ("", "", False)]
        elif self.data.get("_key") != [c["school"], c["teacher"]] or not self.data.get("weeks"):
            lines = [("", "시간표 읽는 중…" if not self.note else self.note, False), ("", "", False)]
        else:
            now = datetime.now()
            slots = build_slots(self.data, int(c.get("lesson_min") or 45), c.get("time_fix"))
            up, lines = visible(slots, now, c.get("show_next_day"))
            if up and up[0]["start"] <= datetime.now():
                names = ("지금", "다음")             # 수업 중(앞 절반) — 그 교시를 위에 둔다
        for (a, b, cc), name, (left, right, yel) in zip(self.rows, names, lines):
            a.config(text=name if left else "")      # «오늘 수업 끝» 같은 안내 줄엔 다음/그다음을 안 붙인다
            b.config(text=left)
            cc.config(text=right, fg=self.col["accent"] if yel else self.col["ink"])

    # ── 창: [이번 주] [설정] ─────────────────────────────────────
    def open_window(self, tab):
        if self.state.pop("changed_at", None):
            write_json(STATE, self.state)
            self.draw()
        if self.win and self.win.winfo_exists():
            self.nb.select(tab)
            self.win.deiconify()
            self.win.lift()
            return
        w = self.win = tk.Toplevel(self.root)
        w.title("시간표 위젯 V" + VERSION)
        w.attributes("-topmost", True)
        w.resizable(False, False)
        self.nb = ttk.Notebook(w)
        self.nb.pack(fill="both", expand=True, padx=8, pady=8)

        wk = ttk.Frame(self.nb, padding=8)
        self.nb.add(wk, text="  이번 주  ")
        top = ttk.Frame(wk)
        top.pack(fill="x")
        self.week_pick = ttk.Combobox(top, state="readonly", width=22)
        self.week_pick.pack(side="left")
        self.week_pick.bind("<<ComboboxSelected>>", lambda e: self.fill_week())
        ttk.Button(top, text="새로고침", command=self.refresh).pack(side="right")
        self.grid_box = ttk.Frame(wk)
        self.grid_box.pack(pady=(8, 0))
        self.week_note = ttk.Label(wk, foreground="#666")
        self.week_note.pack(anchor="w", pady=(6, 0))

        st = ttk.Frame(self.nb, padding=12)
        self.nb.add(st, text="  설정  ")
        self.v_school = tk.StringVar(value=str(self.conf["school"]))
        self.v_teacher = tk.StringVar(value=self.conf["teacher"])
        self.v_refresh = tk.StringVar(value=str(self.conf["refresh_min"]))
        self.v_lesson = tk.StringVar(value=str(self.conf["lesson_min"]))
        self.v_startup = tk.BooleanVar(value=STARTUP_LNK.exists())
        self.v_find = tk.StringVar()
        row = 0
        ttk.Label(st, text="학교코드").grid(row=row, column=0, sticky="w", pady=3)
        ttk.Entry(st, textvariable=self.v_school, width=12).grid(row=row, column=1, sticky="w")
        row += 1
        ttk.Label(st, text="학교 찾기").grid(row=row, column=0, sticky="w", pady=3)
        f = ttk.Frame(st)
        f.grid(row=row, column=1, sticky="w")
        ttk.Entry(f, textvariable=self.v_find, width=14).pack(side="left")
        ttk.Button(f, text="찾기", command=self.find_school).pack(side="left", padx=4)
        row += 1
        self.find_list = tk.Listbox(st, height=4, width=34)
        self.find_list.grid(row=row, column=1, sticky="w")
        self.find_list.bind("<<ListboxSelect>>", self.pick_school)
        self.found = []
        row += 1
        ttk.Label(st, text="선생님").grid(row=row, column=0, sticky="w", pady=3)
        self.teacher_box = ttk.Combobox(st, textvariable=self.v_teacher, width=14,
                                        values=sorted(set(self.data.get("teachers") or [])))
        self.teacher_box.grid(row=row, column=1, sticky="w")
        row += 1
        ttk.Label(st, text="새로고침(분)").grid(row=row, column=0, sticky="w", pady=3)
        ttk.Spinbox(st, from_=5, to=240, increment=5, textvariable=self.v_refresh, width=6).grid(row=row, column=1, sticky="w")
        row += 1
        ttk.Label(st, text="수업 길이(분)").grid(row=row, column=0, sticky="w", pady=3)
        ttk.Spinbox(st, from_=30, to=60, increment=5, textvariable=self.v_lesson, width=6).grid(row=row, column=1, sticky="w")
        row += 1
        ttk.Label(st, text="교시 시각 고치기").grid(row=row, column=0, sticky="w", pady=3)
        self.v_fix = tk.StringVar(value=", ".join("%s=%s" % kv for kv in sorted(
            (self.conf.get("time_fix") or {}).items(), key=lambda kv: int(kv[0]))))
        f2 = ttk.Frame(st)
        f2.grid(row=row, column=1, sticky="w")
        ttk.Entry(f2, textvariable=self.v_fix, width=18).pack(side="left")
        ttk.Label(f2, text=" 예) 5=13:20", foreground="#888").pack(side="left")
        row += 1
        ttk.Label(st, text="배경색").grid(row=row, column=0, sticky="nw", pady=4)
        sw = ttk.Frame(st)
        sw.grid(row=row, column=1, sticky="w", pady=4)
        self.swatches = {}
        for i, (name, bg) in enumerate(THEMES):
            col = theme_colors(bg)
            b = tk.Label(sw, text=name, bg=bg, fg=col["ink"], font=("맑은 고딕", 8), width=6, height=1,
                         bd=2, relief="flat", highlightthickness=2, cursor="hand2")
            b.grid(row=i // 6, column=i % 6, padx=2, pady=2)
            b.bind("<Button-1>", lambda e, n=name: self.pick_theme(n))
            self.swatches[name] = b
        self.mark_swatch()
        row += 1
        self.v_nextday = tk.BooleanVar(value=bool(self.conf.get("show_next_day")))
        ttk.Checkbutton(st, text="다음날 시간표도 미리 보기 (끄면 오늘 수업만)",
                        variable=self.v_nextday).grid(row=row, column=1, sticky="w", pady=(6, 0))
        row += 1
        ttk.Checkbutton(st, text="컴퓨터 켜면 위젯도 켜기", variable=self.v_startup).grid(row=row, column=1, sticky="w", pady=6)
        row += 1
        self.set_msg = ttk.Label(st, foreground="#666")
        self.set_msg.grid(row=row, column=0, columnspan=2, sticky="w")
        row += 1
        ttk.Button(st, text="저장", command=self.save_settings).grid(row=row, column=1, sticky="e", pady=(6, 0))

        self.fill_week()
        self.nb.select(tab)
        w.update_idletasks()
        x = min(max(0, self.root.winfo_x() + self.root.winfo_width() - w.winfo_reqwidth()),
                self.root.winfo_screenwidth() - w.winfo_reqwidth())
        y = self.root.winfo_y() - w.winfo_reqheight() - 40
        if y < 0:
            y = self.root.winfo_y() + self.root.winfo_height() + 8
        w.geometry("+%d+%d" % (x, y))

    def fill_week(self):
        if not (self.win and self.win.winfo_exists()):
            return
        for x in self.grid_box.winfo_children():
            x.destroy()
        weeks = self.data.get("weeks") or [] if self.data.get("_key") == [self.conf["school"], self.conf["teacher"]] else []
        labels = ["%s 주 (%s~)" % ("이번" if i == 0 else "다음" if i == 1 else str(i + 1), w["start"][5:].replace("-", "/"))
                  for i, w in enumerate(weeks)]
        self.week_pick["values"] = labels
        if not weeks:
            self.week_pick.set("")
            ttk.Label(self.grid_box, text="아직 읽은 시간표가 없어요 — [설정]에서 학교코드·선생님을 확인하세요").grid()
            return
        i = self.week_pick.current()
        if i < 0 or i >= len(weeks):
            i = 0
            self.week_pick.current(0)
        sl = build_slots({**self.data, "weeks": [weeks[i]]}, int(self.conf.get("lesson_min") or 45), self.conf.get("time_fix"))
        maxp = max([s["p"] for s in sl] or [0])
        monday = date.fromisoformat(weeks[i]["start"])
        for d in range(5):
            day = monday + timedelta(days=d)
            tk.Label(self.grid_box, text="%s(%d)" % (DAYS[d], day.day), width=11, relief="ridge",
                     bg="#dbeafe" if day == date.today() else "#f1f1ff").grid(row=0, column=d + 1, sticky="nsew")
        times = period_times(self.data, self.conf.get("time_fix"))
        for p in range(1, maxp + 1):
            t = times[p - 1] if p <= len(times) else None
            tk.Label(self.grid_box, text="%d(%02d:%02d)" % (p, *t) if t else str(p), width=9, relief="ridge",
                     bg="#f1f1ff").grid(row=p, column=0, sticky="nsew")
        for s in sl:
            _, right, yel = slot_text(s)
            txt = "" if right == "공강" else right.replace(", ", "\n").replace(" · 변경", "\n(변경)").replace(" · ", "\n")
            tk.Label(self.grid_box, text=txt, width=11, height=2, relief="ridge", font=("맑은 고딕", 9),
                     bg="#ffff66" if yel else ("#fffeee" if txt else "#ffffff")).grid(
                row=s["p"], column=s["day"].weekday() + 1, sticky="nsew")
        self.week_note.config(text="노란 칸 = 컴시간에서 바뀐 칸 · 마지막으로 읽은 시각 %s" % (self.data.get("_at", "")[5:16].replace("T", " ")))

    def find_school(self):
        name = self.v_find.get().strip()
        if not name:
            return
        self.set_msg.config(text="찾는 중…")
        self.find_list.delete(0, "end")

        def work():
            res = run_engine(["--search", name], timeout=60)
            self.root.after(0, self.show_found, res)
        threading.Thread(target=work, daemon=True).start()

    def show_found(self, res):
        if not (self.win and self.win.winfo_exists()):
            return
        self.found = res.get("schools") or []
        for s in self.found:
            self.find_list.insert("end", "%s  %s  (%s)" % (s["region"], s["name"], s["code"]))
        self.set_msg.config(text=("%d곳 — 눌러서 고르세요" % len(self.found)) if self.found
                            else ("못 찾음" if res.get("ok") else "찾기 실패: %s" % res.get("error")))

    def pick_school(self, e):
        sel = self.find_list.curselection()
        if sel:
            self.v_school.set(self.found[sel[0]]["code"])

    def save_settings(self):
        try:
            refresh, lesson = int(self.v_refresh.get()), int(self.v_lesson.get())
        except ValueError:
            self.set_msg.config(text="새로고침·수업 길이는 숫자로 넣어 주세요")
            return
        school = self.v_school.get().strip()
        if not school.isdigit():
            self.set_msg.config(text="학교코드는 숫자입니다 (학교 찾기로 고를 수 있어요)")
            return
        try:
            fix = parse_fix(self.v_fix.get())
        except ValueError as e:
            self.set_msg.config(text="교시 시각은 «5=13:20» 처럼 써 주세요 (틀린 곳: %s)" % e)
            return
        self.conf = {**self.conf, "school": school, "teacher": self.v_teacher.get().strip(),
                     "refresh_min": max(5, refresh), "lesson_min": lesson, "time_fix": fix,
                     "show_next_day": bool(self.v_nextday.get())}
        write_json(CONF, self.conf)
        on = set_startup(self.v_startup.get())
        self.set_msg.config(text="저장했어요 · 시간표를 다시 읽어요" + (" · 시작프로그램 등록됨" if on else ""))
        self.note = ""
        self.draw()
        self.refresh()


def other_widget_windows():
    """다른 프로그램(예전 판 exe · 키트의 pyw)이 띄운 시간표 위젯 창들."""
    u = ctypes.windll.user32
    me, found = os.getpid(), []
    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)

    def each(h, _):
        n = u.GetWindowTextLengthW(h)
        if n:
            buf = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(h, buf, n + 1)
            pid = wt.DWORD()
            u.GetWindowThreadProcessId(h, ctypes.byref(pid))
            if buf.value.startswith("시간표 위젯") and pid.value != me:
                found.append(h)
        return True
    u.EnumWindows(CB(each), 0)
    return found


def main():
    ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\TimetableWidget")
    if ctypes.windll.kernel32.GetLastError() == 183:
        # 이미 떠 있다 — 새 판을 받아 더블클릭한 경우가 대부분이므로, 떠 있던 것을 닫고 «지금 누른 것»이 뜬다 (2026-11-11).
        # 같은 판을 또 눌렀어도 다시 켜질 뿐이다. 설정·자리는 같은 폴더를 쓰니 그대로 이어진다.
        for h in other_widget_windows():
            ctypes.windll.user32.PostMessageW(h, 0x0010, 0, 0)          # WM_CLOSE
        for _ in range(50):                                              # 5초까지 기다린다
            if not other_widget_windows():
                break
            time.sleep(0.1)
        log("떠 있던 위젯을 닫고 새로 켬 (%s)" % Path(sys.executable).name)
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    if FROZEN and STARTUP_LNK.exists():
        # 시작프로그램이 예전 판 파일을 가리키고 있으면 다음 부팅 때 예전 판이 뜬다 → 켤 때마다 «지금 이 파일»로 고쳐 둔다
        threading.Thread(target=set_startup, args=(True,), daemon=True).start()
    Widget().root.mainloop()


# school-widget-loader-v1
def _school_widget(host):
    import os, runpy
    from pathlib import Path
    kind = "lesson"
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
    main()
