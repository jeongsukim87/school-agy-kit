# -*- coding: utf-8 -*-
"""달력 위젯 — 구글 캘린더 일정을 한 달 달력으로 화면 구석에 띄운다 (2026-11-12).

  .\\.venv\\Scripts\\pythonw.exe widget\\달력위젯.pyw

  ┌ ‹ 2026년 11월 ›              ↻ 09:55 ┐
  │ 일 월 화 수 목 금 토                  │   날짜 밑 점 = 그날 일정 (캘린더 색)
  │  1  2  3 …                            │   오늘 = 파란 동그라미 · 누른 날 = 회색 테두리
  ├───────────────────────────────────────┤
  │ 11월 12일 (목)                        │   누른 날의 일정 목록. 줄을 누르면 구글 캘린더에서 그 일정이 열린다
  │ ● 15:00  학년 협의회                  │
  └───────────────────────────────────────┘
  - 날짜를 누르면 그날 일정 · 두 번 누르면 구글 캘린더에서 그날이 열린다
  - 2분마다 다시 읽는다 (클로드에게 말로 넣은 일정도 곧 뜬다). ↻ 를 누르면 바로
  - 끌어서 옮길 수 있다 (위 제목 줄·아래 목록의 빈 곳). 자리는 기억한다. 오른쪽 클릭 → 메뉴
  - 일정을 넣는 것은 클로드에게 말로 («11/20 오후 3시 학년 협의회 넣어 줘») — 이 위젯은 보기만 한다

구글 열쇠: 설정(calendar_widget.json)의 token_file → 키트 토큰 → ~/claude-mcp/google-mcp/token.json 순서로 찾는다.
자리·마지막으로 읽은 일정은 %LOCALAPPDATA%\\neis-automation\\ 에 둔다 (저장소 밖 — 일정 제목이 들어가므로).
안 될 때: 같은 폴더 calendar_widget.log
"""
import calendar as _cal
import ctypes
import ctypes.wintypes as wt
import json
import os
import subprocess
import sys
import threading
import tkinter as tk
import tkinter.font as tkfont
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import teacher_config  # noqa: E402  다른 위젯과 같은 설정 폴더

BASE = teacher_config.CONFIG_DIR
CONF = BASE / "calendar_widget.json"
STATE = BASE / "calendar_state.json"
# 학생 이름이 적히는 출결 캘린더 9개 — 교실 화면에 보이지 않게 읽지 않는다
ATTENDANCE = {a + b for a in ("질병", "미인정", "출석인정") for b in ("결석", "지각", "조퇴")}
CACHE = BASE / "calendar_cache.json"
LOG = BASE / "calendar_widget.log"
NO_WINDOW = 0x08000000
STARTUP_LNK = Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs\Startup\달력위젯.lnk"
MUTEX = "calendar-widget-obsidian"
REFRESH_MIN = 2
GCAL = "https://calendar.google.com/calendar/r"

# 색 — 사용량 위젯 · 바로가기 위젯과 같은 검은 바탕
BG, HOVER, INK, GRAY, DIM, LINE = "#18181b", "#27272a", "#f4f4f5", "#a1a1aa", "#52525b", "#3f3f46"
RED, BLUE, TODAY = "#f87171", "#60a5fa", "#3b82f6"
FONT, FONTB, FONTS = ("맑은 고딕", 9), ("맑은 고딕", 9, "bold"), ("맑은 고딕", 8)
PAD = 10                            # 바깥 여백
# 보기 두 가지 (오른쪽 클릭 메뉴로 바꾼다, 기억한다) — 칸 너비·높이
MODES = {"text": (74, 46), "dots": (38, 30)}   # text = 칸 안에 제목 2줄 (기본) · dots = 작게, 점만
FONT_EV = ("맑은 고딕", 8)
# 크기 — 가장자리·모서리를 마우스로 끌어 키운다 (11/12 선생님 요청). 글자·칸이 같은 비율로 커진다. 기억한다
SCALE_MIN, SCALE_MAX = 0.7, 2.2
GRIP = 6                            # 끌 수 있는 가장자리 폭 (픽셀)
LIST_ROWS = 6                       # 목록에 보이는 줄 수 (넘치면 «외 N건»)
WEEK = "일월화수목금토"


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
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
    except Exception as e:
        log("저장 실패 %s: %s" % (p.name, e))


def token_file():
    cands = [read_json(CONF, {}).get("token_file"), teacher_config.TOKEN_FILE,
             Path.home() / "agy-mcp" / "google-mcp" / "token.json",
             Path.home() / "claude-mcp" / "google-mcp" / "token.json"]
    for c in cands:
        if c and Path(c).exists():
            return Path(c)
    return None


def grid_start(y, m):
    """그 달 달력의 첫 칸 (일요일 시작)."""
    first = date(y, m, 1)
    return first - timedelta(days=(first.weekday() + 1) % 7)


# ── 구글에서 읽기 (스레드에서) ─────────────────────────────────────
def fetch(y, m):
    """{"YYYY-MM-DD": [ {t, s, e, c, link, all, hol}, ... ]} — 그 달 달력에 보이는 6주치, 보이는 캘린더 전부."""
    try:
        import truststore
        truststore.inject_into_ssl()               # 학교망 HTTPS 검사 — 윈도우 인증서 저장소를 믿는다
    except Exception:
        pass
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build

    tf = token_file()
    if not tf:
        raise RuntimeError("구글 열쇠(token.json)를 못 찾음")
    creds = Credentials.from_authorized_user_file(str(tf))
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        tf.write_text(creds.to_json(), encoding="utf-8")
    svc = build("calendar", "v3", credentials=creds, cache_discovery=False)

    palette = svc.colors().get().execute().get("event", {})
    cals, tok = [], None
    while True:
        r = svc.calendarList().list(pageToken=tok).execute()
        cals += [c for c in r.get("items", []) if c.get("selected") and not c.get("hidden")
                 and c.get("summary") not in ATTENDANCE]
        tok = r.get("nextPageToken")
        if not tok:
            break

    lo = grid_start(y, m)
    hi = lo + timedelta(days=42)
    days = {}
    for c in cals:
        hol = "holiday" in c["id"]
        tok = None
        while True:
            r = svc.events().list(calendarId=c["id"], singleEvents=True, orderBy="startTime", pageToken=tok,
                                  timeMin=f"{lo}T00:00:00+09:00", timeMax=f"{hi}T00:00:00+09:00").execute()
            for ev in r.get("items", []):
                if ev.get("status") == "cancelled":
                    continue
                color = palette.get(ev.get("colorId"), {}).get("background") or c.get("backgroundColor") or BLUE
                item = {"t": ev.get("summary") or "(제목 없음)", "c": color, "link": ev.get("htmlLink", ""), "hol": hol}
                st, en = ev.get("start", {}), ev.get("end", {})
                if "date" in st:                    # 종일 — 끝 날짜는 «다음 날»
                    d0, d1 = date.fromisoformat(st["date"]), date.fromisoformat(en["date"]) - timedelta(days=1)
                    item.update(all=True, s="", e="")
                else:
                    a = datetime.fromisoformat(st["dateTime"].replace("Z", "+00:00")).astimezone()
                    b = datetime.fromisoformat(en["dateTime"].replace("Z", "+00:00")).astimezone()
                    d0, d1 = a.date(), (b - timedelta(seconds=1)).date()
                    item.update(all=False, s=a.strftime("%H:%M"), e=b.strftime("%H:%M"))
                d = max(d0, lo)
                while d <= min(d1, hi):
                    days.setdefault(d.isoformat(), []).append(item)
                    d += timedelta(days=1)
            tok = r.get("nextPageToken")
            if not tok:
                break
    for v in days.values():                         # 종일 먼저, 그다음 시각 순
        v.sort(key=lambda i: (not i["all"], i["s"], i["t"]))
    return days


def set_startup(on):
    try:
        if on:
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


def on_some_monitor(x, y):
    try:
        return bool(ctypes.windll.user32.MonitorFromPoint(wt.POINT(int(x) + 20, int(y) + 10), 0))
    except Exception:
        return True


class _MONINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


def keep_on_monitor(x, y, w, h):
    """창 가운데와 가장 가까운 모니터의 작업 영역(작업 표시줄 뺀 곳) 안으로 들인다 — 커지거나 펼칠 때 화면 밖으로 안 나가게."""
    try:
        u = ctypes.windll.user32
        u.MonitorFromPoint.restype = wt.HMONITOR
        mon = u.MonitorFromPoint(wt.POINT(int(x + w / 2), int(y + h / 2)), 2)   # 2 = 가장 가까운 모니터
        mi = _MONINFO()
        mi.cbSize = ctypes.sizeof(_MONINFO)
        if not u.GetMonitorInfoW(mon, ctypes.byref(mi)):
            return x, y
        a = mi.rcWork
        x = max(a.left, min(x, a.right - w))
        y = max(a.top, min(y, a.bottom - h))
    except Exception as e:
        log("모니터 안으로: %s" % e)
    return x, y


# ── 위젯 ─────────────────────────────────────────────────────────
class Widget:
    def __init__(self):
        self.state = read_json(STATE, {})
        self.cache = read_json(CACHE, {})           # {"2026-11": {"at": iso, "days": {...}}}
        today = date.today()
        self.today = today
        self.ym = (today.year, today.month)
        self.sel = today
        self.fetching = set()
        self.note = ""

        r = self.root = tk.Tk()
        r.title("달력 위젯")
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        self.bar_bg = BG
        self.unit = round(r.winfo_fpixels("1i")) / 96
        self.folded = self.chip_layer = self.dragging = False
        self.press = None
        self.previewing = False
        self.panel = tk.Frame(r, bg=BG)
        self.panel.pack()
        r.configure(bg=BG)
        sw, sh = r.winfo_screenwidth(), r.winfo_screenheight()
        x, y = self.state.get("x", sw - 320), self.state.get("y", sh - 480)
        if not on_some_monitor(x, y):
            x, y = sw - 320, sh - 480
        r.geometry("+%d+%d" % (x, y))
        self.want_pos = None

        # 크기 배율 — 글꼴은 이름 붙은 글꼴로 만들어, 크기만 바꾸면 모든 글자가 따라 바뀐다
        global FONT, FONTB, FONTS
        try:
            initial = float(self.state.get("scale") or 1.0)
        except (ValueError, TypeError):
            initial = 1.0
        self.scale = initial if SCALE_MIN <= initial <= SCALE_MAX else 1.0
        FONT = tkfont.Font(root=r, family="맑은 고딕", size=9)
        FONTB = tkfont.Font(root=r, family="맑은 고딕", size=9, weight="bold")
        FONTS = tkfont.Font(root=r, family="맑은 고딕", size=8)
        self.evfont = tkfont.Font(root=r, family=FONT_EV[0], size=FONT_EV[1])

        # 양옆 가장자리 = 끌어서 크기 바꾸기 (오른쪽 아래 모서리 ◢ 도)
        for side in ("left", "right"):
            g = tk.Frame(self.panel, bg=BG, width=GRIP, cursor="sb_h_double_arrow")
            g.pack(side=side, fill="y")
            self.resizable(g, side)
        body = tk.Frame(self.panel, bg=BG)
        body.pack(side="left")

        # 제목 줄: ‹ 2026년 11월 ›   ↻ 09:55
        head = self.head = tk.Frame(body, bg=BG)
        head.pack(fill="x", padx=max(0, PAD - 4 - GRIP), pady=(7, 2))
        self.arrow = self.btn(head, "▶", self.toggle_fold)
        self.arrow.configure(padx=4)
        self.arrow.pack(side="right")
        self.btn(head, "‹", lambda: self.move(-1)).pack(side="left")
        self.title = tk.Label(head, bg=BG, fg=INK, font=FONTB, padx=2)
        self.title.pack(side="left")
        self.btn(head, "›", lambda: self.move(1)).pack(side="left")
        self.btn(head, "↻", self.refresh_now).pack(side="right")
        self.stamp = tk.Label(head, bg=BG, fg=GRAY, font=FONTS)
        self.stamp.pack(side="right")

        # 달력 (캔버스 하나에 그린다)
        # 켤 때는 늘 «작게 보기(점)» (11/12 선생님: 작은 게 낫다, 컴퓨터 켰을 때 이렇게). 글씨 보기는 메뉴로 잠깐 펼쳐 본다
        self.mode = "dots"
        self.cv = tk.Canvas(body, bg=BG, highlightthickness=0, bd=0)
        self.cv.pack(padx=PAD - GRIP, pady=(0, 2))
        self.draggable(self.cv, self.on_click)
        self.cv.bind("<Double-Button-1>", lambda e: self.drag_start(e, self.on_double))

        self.line = tk.Frame(body, bg=LINE, height=1)
        self.line.pack(fill="x", padx=PAD - GRIP, pady=(2, 4))
        self.listf = tk.Frame(body, bg=BG)
        self.listf.pack(fill="x", padx=PAD - GRIP, pady=(0, 9))
        corner = tk.Label(self.panel, text="◢", bg=BG, fg=DIM, font=("맑은 고딕", 7), cursor="size_nw_se", padx=0, pady=0)
        corner.place(relx=1.0, rely=1.0, x=-3, y=-2, anchor="se")
        self.resizable(corner, "corner")
        self.apply_scale()

        self.round_size = None
        r.bind("<Configure>", lambda e: e.widget is r and self.round_corners())

        self.menu = tk.Menu(r, tearoff=0, font=("맑은 고딕", 9))
        self.menu.add_command(label="오늘로", command=self.go_today)
        self.menu.add_command(label="지금 새로고침", command=self.refresh_now)
        self.menu.add_command(label="구글 캘린더 열기", command=lambda: self.open_url(GCAL))
        self.menu.add_separator()
        self.mode_var = tk.StringVar(value=self.mode)
        self.menu.add_radiobutton(label="글씨로 보기 (칸에 제목)", value="text", variable=self.mode_var,
                                  command=lambda: self.set_mode("text"))
        self.menu.add_radiobutton(label="작게 보기 (점)", value="dots", variable=self.mode_var,
                                  command=lambda: self.set_mode("dots"))
        self.menu.add_command(label="접기", command=self.toggle_fold)
        self.fold_index = self.menu.index("end")
        self.menu.add_command(label="위젯 크기", command=self.size_dialog)
        self.size_index = self.menu.index("end")
        self.build_chip()
        self.menu.add_separator()
        self.startup_var = tk.BooleanVar(value=STARTUP_LNK.exists())
        self.menu.add_checkbutton(label="컴퓨터 켤 때 같이 켜기", variable=self.startup_var,
                                  command=lambda: self.startup_var.set(set_startup(self.startup_var.get())))
        self.menu.add_command(label="끄기", command=r.destroy)
        for w in (self.panel, body, head, self.title, self.stamp, self.listf, self.line):
            self.draggable(w)
        self.cv.bind("<Button-3>", self.popup_menu)

        self.draw()
        self.place_by_corner()
        r.update_idletasks()
        if self.state.get("folded"):
            self.toggle_fold()
        r.bind("<Control-MouseWheel>", self.wheel_size)
        r.after(200, self.refresh)
        r.after(30000, self.tick)

    def size_dialog(self):
        from tkinter import ttk
        original = round(self.scale*100)
        pos = self.root.winfo_x(), self.root.winfo_y()
        self.previewing = True
        dialog = tk.Toplevel(self.root)
        dialog.title("캘린더 · 위젯 크기")
        dialog.attributes("-topmost", True)
        dialog.resizable(False, False)
        panel = ttk.Frame(dialog, padding=18)
        panel.pack()
        ttk.Label(panel, text="펼친 위젯 크기", font=("Malgun Gothic", 11, "bold")).pack(anchor="w")
        row = ttk.Frame(panel)
        row.pack(fill="x", pady=10)
        text = tk.StringVar(dialog, str(original))
        slider = ttk.Scale(row, from_=70, to=220, length=round(220*self.unit), value=original)
        slider.pack(side="left")
        entry = ttk.Entry(row, width=5, justify="center", textvariable=text)
        entry.pack(side="left", padx=6)
        ttk.Label(row, text="%").pack(side="left")
        hint = ttk.Label(panel, text="70~220% · 1% 단위")
        hint.pack(anchor="w")
        buttons = ttk.Frame(panel)
        buttons.pack(fill="x", pady=(14, 0))

        def close(commit=False):
            if commit:
                if save.instate(["disabled"]):
                    return
                self.state.update(scale=round(self.scale, 2))
                if self.folded:
                    write_json(STATE, self.state)
                else:
                    self.resize_end()
            else:
                self.resize_to(original/100, "corner")
                self.move_to(*pos)
            self.previewing = False
            dialog.destroy()

        def preview(*args):
            raw = text.get()
            valid = len(raw) in (2, 3) and raw.isascii() and raw.isdigit() and not raw.startswith("0") and 70 <= int(raw) <= 220
            save.configure(state="normal" if valid else "disabled")
            hint.configure(foreground="#505866" if valid else "#B91C1C")
            if valid:
                value = int(raw)
                if round(slider.get()) != value:
                    slider.set(value)
                self.resize_to(value/100, "corner")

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

    def wheel_size(self, e):
        if self.folded or self.previewing or not e.delta:
            return
        value = round(self.scale + (0.1 if e.delta > 0 else -0.1), 2)
        self.resize_to(max(SCALE_MIN, min(SCALE_MAX, value)), "corner", save=True)
        return "break"

    def size_label(self):
        self.menu.entryconfigure(self.size_index, label=f"위젯 크기  {round(self.scale*100)}%…")

    def build_chip(self):
        self.size_label()
        self.palette = {
            "검정": "#202024", "남색": "#182D49", "청록": "#103C3A",
            "자두색": "#412540", "갈색": "#402C24", "로즈": "#762D50",
            "하늘": "#D3E9FF", "민트": "#C5F2E3", "라벤더": "#E5DAFF",
            "크림": "#FFF1C6", "살구": "#FFDCC6", "핑크": "#FFD3E5",
        }
        name = self.state.get("background", "검정")
        self.theme = tk.StringVar(value=name if name in self.palette else "검정")
        colors = tk.Menu(self.menu, tearoff=0)
        self.swatches = []
        u = self.root.winfo_fpixels("1i") / 96
        w, h = round(82*u), round(17*u)
        for label, color in self.palette.items():
            swatch = tk.PhotoImage(master=self.root, width=w, height=h)
            swatch.put(color, to=(0, 0, w, h))
            self.swatches.append(swatch)
            colors.add_radiobutton(image=swatch, variable=self.theme, value=label, command=self.change_background)
        self.menu.add_cascade(label="배경색", menu=colors)
        u = self.unit
        c = self.chip = tk.Canvas(self.root, width=round(96*u), height=round(28*u),
                                  borderwidth=0, highlightthickness=0, cursor="hand2")
        self.chip_dot = c.create_oval(10*u, 10.5*u, 17*u, 17.5*u, fill="#74B9FF", outline="")
        self.chip_title = c.create_text(48*u, 14*u, text="캘린더", fill="#F4F4F5", font=("Malgun Gothic", -round(12*u), "bold"))
        self.chip_arrow = c.create_line(86*u, 10*u, 82*u, 14*u, 86*u, 18*u, fill="#BDC3CE",
                      width=round(1.5*u), joinstyle="round", capstyle="round")
        self.draggable(c, lambda e: self.toggle_fold())
        c.bind("<Enter>", lambda e: self.paint_chip(True))
        c.bind("<Leave>", lambda e: self.paint_chip(False))
        self.change_background(False)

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
        global BG, INK, HOVER, LINE, GRAY, DIM, RED, BLUE, TODAY
        BG = self.bar_bg = self.palette[self.theme.get()]
        light = int(BG[1:3], 16) > 160
        INK, GRAY, DIM = ("#212333", "#454659", "#676075") if light else ("#f4f4f5", "#C9CAD4", "#9899A6")
        RED, BLUE = ("#A01E40", "#154BA1") if light else ("#FF9696", "#83C3FF")
        TODAY = "#2666CD"
        HOVER = self.hover_bg = "#ffffff" if light else "#393949"
        LINE = "#AAA4B3" if light else "#555565"
        self.arrow_fg = GRAY
        self.root.configure(bg=BG)
        def tint(w):
            w.configure(bg=BG)
            if isinstance(w, tk.Label):
                w.configure(fg=INK if w is self.title else GRAY)
            for child in w.winfo_children():
                tint(child)
        tint(self.panel)
        self.line.configure(bg=LINE)
        self.chip.itemconfigure(self.chip_title, fill=INK)
        self.chip.itemconfigure(self.chip_dot, fill="#B44B0B" if light else "#FFB457")
        self.chip.itemconfigure(self.chip_arrow, fill=GRAY)
        self.draw()
        self.paint_chip()
        if persist:
            self.state["background"] = self.theme.get()
            write_json(STATE, self.state)

    def hwnd(self):
        return int(self.root.wm_frame(), 16)

    def toggle_fold(self):
        r = self.root
        r.update_idletasks()
        x, y, w, h = r.winfo_x(), r.winfo_y(), r.winfo_width(), r.winfo_height()
        self.folded = not self.folded
        self.round_size = self.want_pos = None
        if self.folded:
            self.state.update(x=x, y=y)
            self.save_corner()
            self.panel.pack_forget()
            self.chip.pack()
            x = self.state.get("chip_x", x+w-round(96*self.unit))
            y = self.state.get("chip_y", y+(h-round(28*self.unit))//2)
        else:
            self.clear_chip_layer()
            self.chip.pack_forget()
            self.panel.pack()
            x, y = self.state["x"], self.state["y"]
        r.update_idletasks()
        x, y = keep_on_monitor(x, y, r.winfo_reqwidth(), r.winfo_reqheight())
        self.move_to(x, y)
        r.update_idletasks()
        if self.folded:
            self.state.update(chip_x=x, chip_y=y)
            self.paint_chip()
        else:
            self.state.update(x=x, y=y)
            self.round_corners()
        self.menu.entryconfigure(self.fold_index, label="펼치기" if self.folded else "접기")
        self.state.update(folded=self.folded)
        write_json(STATE, self.state)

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
            text = "캘린더"
            x0, y0, x1, y1 = draw.textbbox((0, 0), text, font=font)
            draw.text((192-(x1+x0)//2, 56-(y1+y0)//2), text, font=font,
                      fill=self.chip.itemcget(self.chip_title, "fill"))
            draw.line([(344, 40), (328, 56), (344, 72)], fill=self.arrow_fg, width=6, joint="curve")
            pixels = image.resize((width, height), Image.Resampling.LANCZOS).convert("RGBa")
            self.present_chip(width, height, pixels.tobytes("raw", "BGRa"))
        except Exception:
            # Pillow나 합성이 지원되지 않으면 기존 Tk 버튼으로 계속 사용할 수 있다.
            self.clear_chip_layer()
            self.round_size = None
            self.round_corners()

    def clear_chip_layer(self):
        if not getattr(self, "chip_layer", False):
            return
        u = ctypes.windll.user32
        hwnd = wt.HWND(self.hwnd())
        u.SetWindowLongW(hwnd, -20, u.GetWindowLongW(hwnd, -20) & ~0x80000)
        self.chip_layer = False
        self.round_size = None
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

    def place_by_corner(self):
        """저장한 오른쪽 아래 모서리에 맞춰 놓는다 — 지난번에 글씨 보기(넓게)로 끝냈어도 작게 켜질 때 같은 구석에 붙는다."""
        rb = (self.state.get("right"), self.state.get("bottom"))
        if None in rb:
            return
        r = self.root
        r.update_idletasks()
        x, y = rb[0] - r.winfo_reqwidth(), rb[1] - r.winfo_reqheight()   # 왼쪽 모니터는 좌표가 음수 — 0 으로 자르지 않는다
        x, y = keep_on_monitor(x, y, r.winfo_reqwidth(), r.winfo_reqheight())
        self.move_to(x, y)
        self.state.update(x=x, y=y)
        write_json(STATE, self.state)

    # ── 크기 (가장자리·모서리 끌기) ──
    def k(self, v):
        """설계 크기(배율 1) → 지금 배율의 픽셀."""
        return int(round(v * self.scale))

    def apply_scale(self):
        s = self.scale
        self.arrow.configure(font=("Malgun Gothic", -round(11*self.unit*s)))
        FONT.configure(size=max(7, round(9 * s)))
        FONTB.configure(size=max(7, round(9 * s)))
        FONTS.configure(size=max(6, round(8 * s)))
        self.evfont.configure(size=max(6, round(FONT_EV[1] * s)))
        base = MODES[self.mode]
        self.cw, self.ch = self.k(base[0]), self.k(base[1])
        self.cv.configure(width=self.cw * 7, height=self.k(18) + self.ch * 6)
        self.draw()

    def resizable(self, w, side):
        w.bind("<ButtonPress-1>", lambda e: self.resize_start(e, side))
        w.bind("<B1-Motion>", lambda e: self.resize_move(e, side))
        w.bind("<ButtonRelease-1>", lambda e: self.resize_end())
        w.bind("<Button-3>", self.popup_menu)

    def resize_start(self, e, side):
        r = self.root
        self.rs = (e.x_root, e.y_root, r.winfo_width(), r.winfo_height(), self.scale)

    def resize_move(self, e, side):
        x0, y0, w0, h0, s0 = self.rs
        dx, dy = e.x_root - x0, e.y_root - y0
        if side == "left":
            dx = -dx                                   # 왼쪽 가장자리는 왼쪽으로 끌수록 커진다
        if side == "corner":                           # 모서리: 가로·세로 중 더 많이 끈 쪽을 따른다
            f = max((w0 + dx) / w0, (h0 + dy) / h0)
        else:
            f = (w0 + dx) / w0
        s = min(SCALE_MAX, max(SCALE_MIN, s0 * f))
        if abs(s - self.scale) >= 0.03:
            self.resize_to(s, side)

    def resize_end(self):
        self.save_corner()
        self.state.update(scale=round(self.scale, 2), x=self.root.winfo_x(), y=self.root.winfo_y())
        write_json(STATE, self.state)

    def resize_to(self, s, side, save=False):
        """배율을 바꾼다. 오른쪽(모서리)을 끌면 왼쪽 위가 그대로, 왼쪽을 끌면 오른쪽 위가 그대로."""
        r = self.root
        r.update_idletasks()
        x, y, w = r.winfo_x(), r.winfo_y(), r.winfo_width()
        self.scale = s
        self.size_label()
        self.apply_scale()
        r.update_idletasks()
        if self.folded:
            return
        nx = x + w - r.winfo_reqwidth() if side == "left" else x
        self.move_to(*keep_on_monitor(nx, y, r.winfo_reqwidth(), r.winfo_reqheight()))
        if save:
            self.resize_end()

    def move_to(self, x, y):
        self.want_pos = (x, y)
        self.root.geometry("+%d+%d" % (x, y))

    def save_corner(self):
        r = self.root
        r.update_idletasks()
        self.state.update(right=r.winfo_x() + r.winfo_width(), bottom=r.winfo_y() + r.winfo_height())

    # ── 작은 도우미 ──
    def btn(self, parent, text, cmd):
        b = tk.Label(parent, text=text, bg=BG, fg=GRAY, font=FONTB, padx=6, cursor="hand2")
        self.draggable(b, lambda e: cmd())
        b.bind("<Enter>", lambda e: b.configure(bg=HOVER, fg=INK))
        b.bind("<Leave>", lambda e: b.configure(bg=BG, fg=GRAY))
        b.bind("<Button-3>", self.popup_menu)
        return b

    def draggable(self, w, action=None):
        w.bind("<ButtonPress-1>", lambda e: self.drag_start(e, action))
        w.bind("<B1-Motion>", self.drag_move)
        w.bind("<ButtonRelease-1>", self.drag_end)
        w.bind("<Button-3>", self.popup_menu)

    def popup_menu(self, e):
        self.menu.tk_popup(e.x_root, e.y_root)

    def open_url(self, url):
        try:
            os.startfile(url)
        except Exception as e:
            log("주소 열기 실패: %s" % e)

    def round_corners(self):
        """사용량 위젯처럼 둥근 모서리 — 크기가 바뀔 때마다 (목록 줄 수가 바뀌면 높이가 바뀐다)."""
        try:
            w, h = self.root.winfo_width(), self.root.winfo_height()
            if self.chip_layer or (w, h) == self.round_size or w < 20:
                return
            self.round_size = (w, h)
            rad = int(14 * self.root.winfo_fpixels("1i") / 96)
            hwnd = int(self.root.wm_frame(), 16)
            rgn = ctypes.windll.gdi32.CreateRoundRectRgn(0, 0, w + 1, h + 1, rad, rad)
            ctypes.windll.user32.SetWindowRgn(hwnd, rgn, True)
            # 둥근 영역을 씌우면 Tk 가 창을 옛 자리로 되돌린다 (11/12 실측) → 잠시 뒤 원하는 자리로 다시
            if self.want_pos:
                self.root.after(120, lambda p=self.want_pos: self.want_pos == p and not self.dragging and self.root.geometry("+%d+%d" % p))
        except Exception as e:
            log("둥근 모서리: %s" % e)

    # ── 끌기 ──
    def drag_start(self, e, action=None):
        self.press = (e.x_root, e.y_root, self.root.winfo_x(), self.root.winfo_y(), action)
        self.dragging = False

    def drag_move(self, e):
        if not self.press:
            return
        sx, sy, wx, wy, _ = self.press
        dx, dy = e.x_root-sx, e.y_root-sy
        if not self.dragging and max(abs(dx), abs(dy)) < 4*self.unit:
            return
        self.dragging = True
        self.move_to(wx+dx, wy+dy)

    def drag_end(self, e):
        if not self.press:
            return
        self.drag_move(e)
        action = self.press[-1]
        self.press = None
        if self.dragging:
            self.dragging = False
            r = self.root
            r.update_idletasks()
            x, y = keep_on_monitor(r.winfo_x(), r.winfo_y(), r.winfo_width(), r.winfo_height())
            self.move_to(x, y)
            if self.folded:
                self.state.update(chip_x=x, chip_y=y)
            else:
                self.state.update(x=x, y=y)
                self.save_corner()
            write_json(STATE, self.state)
        elif action and 0 <= e.x < e.widget.winfo_width() and 0 <= e.y < e.widget.winfo_height():
            action(e)

    # ── 달 넘기기 · 고르기 ──
    def key(self, ym=None):
        y, m = ym or self.ym
        return "%04d-%02d" % (y, m)

    def move(self, step):
        y, m = self.ym
        m += step
        y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
        self.ym = (y, m)
        self.sel = self.today if (y, m) == (self.today.year, self.today.month) else date(y, m, 1)
        self.draw()
        if self.stale(REFRESH_MIN):
            self.refresh()

    def go_today(self):
        self.ym, self.sel = (self.today.year, self.today.month), self.today
        self.draw()
        self.refresh()

    def set_mode(self, mode):
        """보기를 바꾼다. 위젯의 오른쪽 아래 모서리는 그 자리에 두고 크기만 바꾼다 (다른 위젯 쪽으로 밀고 들어가지 않게)."""
        if self.folded:
            self.toggle_fold()
        if mode == self.mode or mode not in MODES:
            return
        r = self.root
        r.update_idletasks()
        # 기준 모서리 = 마지막으로 끌어 놓은 자리 (펼쳤다 접어도 제자리로 — 펼칠 때 화면 끝에 밀려 들어온 자리를 기준으로 삼지 않는다)
        right = self.state.get("right", r.winfo_x() + r.winfo_width())
        bottom = self.state.get("bottom", r.winfo_y() + r.winfo_height())
        self.mode = mode
        self.apply_scale()
        r.update_idletasks()
        x, y = keep_on_monitor(right - r.winfo_reqwidth(), bottom - r.winfo_reqheight(), r.winfo_reqwidth(), r.winfo_reqheight())
        self.move_to(x, y)
        self.state.update(mode=mode, x=x, y=y, right=right, bottom=bottom)
        write_json(STATE, self.state)

    def fit(self, text, width):
        """칸 너비에 맞게 자르고 «…»."""
        if self.evfont.measure(text) <= width:
            return text
        while text and self.evfont.measure(text + "…") > width:
            text = text[:-1]
        return text + "…"

    def cell_date(self, e):
        top = self.k(18)
        col, row = int(e.x // self.cw), int((e.y - top) // self.ch)
        if e.y < top or not (0 <= col < 7 and 0 <= row < 6):
            return None
        return grid_start(*self.ym) + timedelta(days=row * 7 + col)

    def on_click(self, e):
        d = self.cell_date(e)
        if not d:
            return
        if (d.year, d.month) != self.ym:             # 앞뒤 달 칸을 누르면 그 달로 넘어간다
            self.ym = (d.year, d.month)
            if self.stale(REFRESH_MIN):
                self.refresh()
        self.sel = d
        self.draw()

    def on_double(self, e):
        d = self.cell_date(e)
        if d:
            self.open_url("%s/day/%d/%d/%d" % (GCAL, d.year, d.month, d.day))

    # ── 읽기 ──
    def stale(self, minutes):
        at = self.cache.get(self.key(), {}).get("at")
        return not at or datetime.now() - datetime.fromisoformat(at) > timedelta(minutes=minutes)

    def refresh_now(self):
        self.refresh(force=True)

    def refresh(self, force=False):
        ym = self.ym
        if self.key(ym) in self.fetching:
            return
        self.fetching.add(self.key(ym))
        self.draw()

        def run():
            try:
                res = {"ok": True, "days": fetch(*ym)}
            except Exception as e:
                res = {"ok": False, "error": "%s: %s" % (type(e).__name__, (str(e).splitlines() or [""])[0][:150])}
            self.root.after(0, self.got, ym, res)
        threading.Thread(target=run, daemon=True).start()

    def got(self, ym, res):
        k = self.key(ym)
        self.fetching.discard(k)
        if res["ok"]:
            self.note = ""
            self.cache[k] = {"at": datetime.now().isoformat(timespec="seconds"), "days": res["days"]}
            keep = {self.key((self.today.year, self.today.month)), k}   # 오늘 달과 지금 보는 달만 남긴다
            self.cache = {kk: v for kk, v in self.cache.items() if kk in keep}
            write_json(CACHE, self.cache)
        else:
            self.note = "못 읽음"
            log("읽기 실패: %s" % res["error"])
            if "RefreshError" in res["error"] or "열쇠" in res["error"]:
                self.note = "구글 연결 끊김"
        self.draw()

    def tick(self):
        try:
            if date.today() != self.today:              # 자정이 지났다
                old = self.today
                self.today = date.today()
                if self.sel == old:
                    self.sel = self.today
                if self.ym == (old.year, old.month):
                    self.ym = (self.today.year, self.today.month)
            x, y = self.state.get("x"), self.state.get("y")
            if not (self.folded or self.press or self.previewing) and x is not None and (self.root.winfo_x(), self.root.winfo_y()) != (x, y) and on_some_monitor(x, y):
                self.root.geometry("+%d+%d" % (x, y))   # 켤 때 왼쪽 모니터가 늦게 잡힌 경우
            if not self.folded:
                self.root.attributes("-topmost", True)
            if self.stale(REFRESH_MIN):
                self.refresh()
            self.draw()
        except Exception as e:
            log("tick: %s" % e)
        self.root.after(30000, self.tick)

    # ── 그리기 ──
    def draw(self):
        y, m = self.ym
        self.title.config(text="%d년 %d월" % (y, m))
        entry = self.cache.get(self.key(), {})
        days = entry.get("days", {})
        if self.key() in self.fetching and not entry:
            self.stamp.config(text="읽는 중…", fg=GRAY)
        elif self.note:
            self.stamp.config(text=self.note, fg=RED)
        else:
            at = entry.get("at", "")
            self.stamp.config(text=at[11:16] if at else "", fg=GRAY)

        cv = self.cv
        cv.delete("all")
        CW, CH, k = self.cw, self.ch, self.k
        HT = k(18)                                  # 요일 줄 높이
        for i, w in enumerate(WEEK):
            cv.create_text(i * CW + CW / 2, k(9), text=w, font=FONTS, fill=RED if i == 0 else BLUE if i == 6 else GRAY)
        start = grid_start(y, m)
        if self.mode == "text":
            self.draw_text_cells(start, m, days)
            self.draw_list(days)
            return
        for n in range(42):
            d = start + timedelta(days=n)
            row, col = divmod(n, 7)
            cx, top = col * CW + CW / 2, HT + row * CH
            evs = days.get(d.isoformat(), [])
            inmonth = d.month == m
            hol = any(e.get("hol") for e in evs)
            fg = (RED if col == 0 or hol else BLUE if col == 6 else INK) if inmonth else DIM
            ny = top + k(11)
            rx, ry = k(11), k(10)
            if d == self.today:
                cv.create_oval(cx - rx, ny - ry, cx + rx, ny + ry, fill=TODAY, outline="")
                fg = "#ffffff"
            elif d == self.sel:
                cv.create_oval(cx - rx, ny - ry, cx + rx, ny + ry, outline=GRAY, width=1)
            cv.create_text(cx, ny, text=str(d.day), font=FONTB if d == self.today else FONT, fill=fg)
            dots = [e["c"] for e in evs if not e.get("hol")][:3]
            dr = max(2, k(2))
            for j, c in enumerate(dots):
                dx = cx + (j - (len(dots) - 1) / 2) * k(6)
                cv.create_oval(dx - dr, top + k(25) - dr, dx + dr, top + k(25) + dr, fill=self.readable(c) if inmonth else DIM, outline="")
        self.draw_list(days)

    def draw_text_cells(self, start, m, days):
        """글씨 보기 — 칸마다 날짜(왼쪽 위) + 일정 제목 2줄(색 막대 + 제목) + 더 있으면 «+N»(오른쪽 위)."""
        cv, CW, CH, k = self.cv, self.cw, self.ch, self.k
        HT = k(18)
        for i in range(1, 6):                                   # 주 사이 옅은 가로줄
            cv.create_line(2, HT + i * CH, CW * 7 - 2, HT + i * CH, fill=HOVER)
        for n in range(42):
            d = start + timedelta(days=n)
            row, col = divmod(n, 7)
            x0, top = col * CW, HT + row * CH
            evs = days.get(d.isoformat(), [])
            inmonth = d.month == m
            hol = any(e.get("hol") for e in evs)
            fg = (RED if col == 0 or hol else BLUE if col == 6 else INK) if inmonth else DIM
            if d == self.sel and d != self.today:
                cv.create_rectangle(x0 + 1, top + 1, x0 + CW - 1, top + CH - 1, outline=GRAY)
            nx, ny = x0 + k(12), top + k(10)
            if d == self.today:
                cv.create_oval(nx - k(9), ny - k(8), nx + k(9), ny + k(8), fill=TODAY, outline="")
                fg = "#ffffff"
            cv.create_text(nx, ny, text=str(d.day), font=FONTB if d == self.today else FONTS, fill=fg)
            shown = evs[:2]
            if len(evs) > 2:
                cv.create_text(x0 + CW - k(4), ny, text="+%d" % (len(evs) - 2), font=FONTS, fill=GRAY, anchor="e")
            for j, e in enumerate(shown):
                ly = top + k(23) + j * k(12)
                c = self.readable(e["c"]) if inmonth else DIM
                cv.create_rectangle(x0 + k(3), ly - k(5), x0 + k(3) + max(2, k(2)), ly + k(5), fill=c, outline="")
                ink = (RED if e.get("hol") else INK) if inmonth else DIM
                cv.create_text(x0 + k(8), ly, text=self.fit(e["t"], CW - k(11)), font=self.evfont, fill=ink, anchor="w")

    def draw_list(self, days):
        for w in self.listf.winfo_children():
            w.destroy()
        d = self.sel
        evs = days.get(d.isoformat(), [])
        wd = WEEK[(d.weekday() + 1) % 7]
        head = "%d월 %d일 (%s)" % (d.month, d.day, wd) + ("  · 오늘" if d == self.today else "")
        h = tk.Label(self.listf, text=head, bg=BG, fg=GRAY, font=FONTB, anchor="w")
        h.grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 2))
        self.draggable(h)
        if not evs:
            loading = self.key() in self.fetching and self.key() not in self.cache
            t = tk.Label(self.listf, text="읽는 중…" if loading else "일정 없음", bg=BG, fg=DIM, font=FONT, anchor="w")
            t.grid(row=1, column=0, columnspan=3, sticky="w")
            self.draggable(t)
            return
        shown = evs[:LIST_ROWS] if len(evs) <= LIST_ROWS else evs[:LIST_ROWS - 1]
        for i, e in enumerate(shown, start=1):
            title = e["t"] if len(e["t"]) <= 20 else e["t"][:19] + "…"
            parts = [tk.Label(self.listf, text="●", bg=BG, fg=self.readable(e["c"]), font=FONTS),
                     tk.Label(self.listf, text="종일" if e["all"] else e["s"], bg=BG, fg=GRAY, font=FONT, width=5, anchor="w"),
                     tk.Label(self.listf, text=title, bg=BG, fg=RED if e.get("hol") else INK, font=FONT, anchor="w")]
            for c, w in enumerate(parts):
                w.grid(row=i, column=c, sticky="w", padx=(0, 4))
                self.draggable(w)
                if e.get("link"):
                    w.configure(cursor="hand2")
                    self.draggable(w, lambda ev, u=e["link"]: self.open_url(u))
                    w.bind("<Enter>", lambda ev, p=parts: [x.configure(bg=HOVER) for x in p])
                    w.bind("<Leave>", lambda ev, p=parts: [x.configure(bg=BG) for x in p])
                w.bind("<Button-3>", self.popup_menu)
        if len(evs) > len(shown):
            more = tk.Label(self.listf, text="외 %d건 — 날짜를 두 번 누르면 구글 캘린더에서 다 보여요" % (len(evs) - len(shown)),
                            bg=BG, fg=DIM, font=FONTS, anchor="w")
            more.grid(row=len(shown) + 1, column=0, columnspan=3, sticky="w")
            self.draggable(more)


def single_instance():
    """이미 떠 있으면 새로 뜨지 않는다 (시작프로그램 + 바로가기를 같이 눌러도 하나만)."""
    k = ctypes.windll.kernel32
    k.CreateMutexW(None, False, MUTEX)
    return k.GetLastError() != 183                   # ERROR_ALREADY_EXISTS


# school-widget-loader-v1
def _school_widget(host):
    import os, runpy
    from pathlib import Path
    kind = "calendar"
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
    if not single_instance():
        sys.exit(0)
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    log("시작")
    Widget().root.mainloop()
