"""Windows desktop dock for collapsed widgets only. No account or schedule access."""
import ctypes as C
from ctypes import wintypes as W
import json
import os
from pathlib import Path
import subprocess
import time
import tkinter as tk
import runpy
import uuid

colors = runpy.run_path(str(Path(__file__).with_name("client.py")))

u = C.windll.user32
kernel = C.windll.kernel32
ORDER = ("lesson", "usage", "shortcut", "calendar")
TITLES = {"시간표 위젯":"lesson", "AI 사용량 위젯":"usage", "tk":"shortcut", "달력 위젯":"calendar"}
CONF = Path(os.environ["LOCALAPPDATA"]) / "SchoolWidgetLauncher" / "dock.json"
ENUM = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
u.GetAncestor.restype = W.HWND
u.WindowFromPoint.restype = W.HWND
u.GetWindow.restype = W.HWND
u.GetWindow.argtypes = (W.HWND, W.UINT)


class Monitor(C.Structure):
    _fields_ = [("size",W.DWORD), ("area",W.RECT), ("work",W.RECT), ("flags",W.DWORD)]


def workarea(x=0, y=0):
    u.MonitorFromPoint.restype = W.HMONITOR
    m = Monitor()
    m.size = C.sizeof(m)
    monitor = u.MonitorFromPoint(W.POINT(x,y), 2)
    if not u.GetMonitorInfoW(W.HMONITOR(monitor), C.byref(m)):
        u.SystemParametersInfoW(48,0,C.byref(m.work),0)
    a = m.work
    return a.left, a.top, a.right, a.bottom


def rect(hwnd):
    b = W.RECT()
    u.GetWindowRect(W.HWND(hwnd), C.byref(b))
    return b.left,b.top,b.right-b.left,b.bottom-b.top


def cursor():
    p = W.POINT()
    u.GetCursorPos(C.byref(p))
    return p.x,p.y


def move(hwnd,x,y):
    # Do not activate widgets or change their relative stacking.
    u.SetWindowPos(W.HWND(hwnd), None, int(x), int(y), 0, 0, 0x15)


def is_shortcut(pid):
    # The shortcut has Tk's generic window title. Verify its executable argument.
    try:
        import psutil
        return any(Path(arg).name == "바로가기위젯.pyw" for arg in psutil.Process(pid).cmdline()[1:])
    except Exception:
        command = ("$p=Get-CimInstance Win32_Process -Filter 'ProcessId="+str(pid)+"';"
                   "if($p.CommandLine -match '바로가기위젯\\.pyw'){exit 0};exit 1")
        try:
            return subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",command],
                                  creationflags=0x08000000, timeout=4).returncode == 0
        except Exception:
            return False


def matches_entry(pid,paths):
    """Only close a window belonging to the installed script in this session."""
    try:
        import psutil
        args = psutil.Process(pid).cmdline()[1:]
        return any(Path(arg) in paths for arg in args)
    except Exception:
        import re
        try:
            command = f"(Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}').CommandLine"
            proc = subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",
                                   "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"+command],
                                  stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=4,
                                  creationflags=0x08000000)
            line = proc.stdout.decode("utf8").replace("/","\\")
            return any(re.search(r'(?:^|[\s"])'+re.escape(str(p))+r'(?=["\s]|$)',line,re.I) for p in paths)
        except (OSError,ValueError,subprocess.TimeoutExpired):
            return False


def widget_windows(verified, folded_only=True):
    found = {}
    @ENUM
    def visit(h, _):
        if folded_only and (not u.IsWindowVisible(h) or u.IsIconic(h)):
            return True
        x,y,w,hgt = rect(h)
        if folded_only and not (60 <= w <= 400 and abs(w*28/96-hgt) <= 2):
            return True
        name = C.create_unicode_buffer(80)
        u.GetClassNameW(h,name,len(name))
        cls = name.value
        if cls != "TkTopLevel" and not cls.startswith("HwndWrapper["):
            return True
        u.GetWindowTextW(h,name,len(name))
        key = TITLES.get(name.value)
        if not key or (key == "usage") != cls.startswith("HwndWrapper["):
            return True
        if key == "shortcut":
            pid = W.DWORD()
            u.GetWindowThreadProcessId(h,C.byref(pid))
            token = (h,pid.value)
            if token not in verified:
                verified[token] = is_shortcut(pid.value)
            if not verified[token]:
                return True
        found[key] = (h,w,hgt)
        return True
    u.EnumWindows(visit,0)
    return found


def folded_windows(verified):
    return widget_windows(verified)


def buried(h):
    """«항상 위» 표시는 있는데 일반 창 밑에 깔린 상태인지 (윈도우가 가끔 이렇게 남긴다)."""
    above = u.GetWindow(W.HWND(h),3)      # GW_HWNDPREV
    while above:
        if u.IsWindowVisible(above) and not u.IsIconic(above) and not u.GetWindowLongW(above,-20) & 8:
            cloaked = W.DWORD()
            C.windll.dwmapi.DwmGetWindowAttribute(above,14,C.byref(cloaked),4)
            if not cloaked.value:
                return True
        above = u.GetWindow(above,3)
    return False


def lift(handles):
    for h in handles:
        if u.GetWindowLongW(W.HWND(h),-20) & 8 and buried(h):
            u.SetWindowPos(W.HWND(h),W.HWND(-1),0,0,0,0,0x13)   # HWND_TOPMOST, 자리·크기·활성 그대로


def restore_minimized(verified):
    """화면 조작 도구나 «바탕 화면 보기»가 위젯을 최소화하면 되돌릴 버튼이 없다.
    그림은 남아 있어 켜진 것처럼 보이지만 정렬에서 빠지므로, 활성화하지 않고 되살린다."""
    for h,_,_ in widget_windows(verified, folded_only=False).values():
        if u.IsWindowVisible(h) and u.IsIconic(h):
            u.ShowWindowAsync(W.HWND(h),4)      # SW_SHOWNOACTIVATE


class Dock:
    def __init__(self):
        self.root = r = tk.Tk()
        r.withdraw()
        r.title("위젯 정렬판")
        r.overrideredirect(True)
        r.attributes("-topmost",True)
        self.set_transparency(self.read_transparency())
        self.unit = r.winfo_fpixels("1i")/96
        self.grip = round(16*self.unit)
        self.gap = round(5*self.unit)
        self.bar = tk.Canvas(r, highlightthickness=0, bd=0, cursor="fleur", bg="#282A34")
        self.palette = colors["PALETTE"]
        self.theme = tk.StringVar(r, "검정")
        try:
            name = CONF.with_name("theme.txt").read_text(encoding="utf8").split(":",1)[-1]
            if name in self.palette:
                self.theme.set(name)
        except (OSError,ValueError):
            pass
        self.tint()
        self.bar.pack(fill="both",expand=True)
        self.bar.bind("<ButtonPress-1>",self.start)
        self.bar.bind("<B1-Motion>",self.drag)
        self.bar.bind("<ButtonRelease-1>",self.end)
        self.bar.bind("<Button-3>",self.popup)
        self.bar.bind("<Enter>",lambda e:self.bar.configure(bg=self.hover))
        self.bar.bind("<Leave>",lambda e:self.bar.configure(bg=self.background))
        self.menu = tk.Menu(r, tearoff=False, font=("맑은 고딕",10))
        self.launch_menu = tk.Menu(self.menu, tearoff=0, font=("맑은 고딕",10),
                                   postcommand=self.fill_launch_menu)
        self.pending = {}
        self.menu.add_cascade(label="위젯 관리",menu=self.launch_menu)
        self.menu.add_separator()
        self.menu.add_command(label="정렬", command=self.arrange)
        self.order = ORDER
        self.editor = None
        self.side = tk.StringVar(r, value="left")
        self.menu.add_command(label="순서 바꾸기…",command=self.order_dialog)
        self.menu.add_command(label="전체 위젯 배경색…",command=lambda:r.after_idle(lambda:colors["palette_window"](self)))
        self.menu.add_command(label="접힌 위젯 크기…",command=lambda:r.after_idle(self.size_dialog))
        self.menu.add_command(label="접힌 위젯 투명도…",command=self.transparency_dialog)
        self.menu.add_separator()
        for key,label in (("left","왼쪽 아래로"),("right","오른쪽 아래로")):
            self.menu.add_radiobutton(label=label,variable=self.side,value=key,command=self.snap)
        self.menu.add_separator()
        self.menu.add_command(label="정렬판만 끄기",command=r.destroy)
        self.verified = {}
        self.windows = {}
        self.dragging = self.pressed = None
        self.targets = {}
        self.anim = {}
        self.lifted = 0
        self.preview = None
        self.height = 0
        self.default()
        try:
            state = json.loads(CONF.read_text(encoding="utf8"))
            position = int(state["x"]), int(state["bottom"])
            self.free = set(state["free"]).intersection(ORDER)
            self.x, self.bottom = position
            side = state.get("side","custom")
            self.side.set(side if side in ("left","right") else "custom")
            order = state.get("order")
            if isinstance(order,list) and all(isinstance(k,str) for k in order) and sorted(order)==sorted(ORDER):
                self.order = tuple(order)
        except (OSError,ValueError,TypeError,KeyError):
            self.default()
        self.poll()

    def tint(self):
        self.background = self.palette[self.theme.get()]
        light = int(self.background[1:3],16)>160
        self.dots = "#353144" if light else "#F1F3FC"
        self.hover = "#FFFFFF" if light else "#474459"
        self.bar.configure(bg=self.background)
        self.bar.itemconfigure("all",fill=self.dots)

    def change_background(self):
        path = CONF.with_name("theme.txt")
        try:
            path.parent.mkdir(parents=True,exist_ok=True)
            temp = path.with_suffix(".tmp")
            temp.write_text(uuid.uuid4().hex+":"+self.theme.get(), encoding="utf8")
            temp.replace(path)
            self.tint()
        except OSError:
            from tkinter import messagebox
            self.theme.set(next(k for k,v in self.palette.items() if v==self.background))
            messagebox.showerror("전체 위젯 배경색","색상을 저장하지 못했습니다.",parent=self.root)

    def default(self):
        left,_,_,bottom = workarea()
        self.x,self.bottom = left+14,bottom-14
        self.free = set()

    def store(self):
        CONF.parent.mkdir(exist_ok=True,parents=True)
        temp = CONF.with_suffix(".tmp")
        temp.write_text(json.dumps(dict(x=self.x,bottom=self.bottom,order=self.order,side=self.side.get(),free=sorted(self.free))),encoding="utf8")
        os.replace(temp,CONF)

    def running_widgets(self):
        return set(widget_windows(self.verified, folded_only=False))

    def paths(self):
        folder = Path((CONF.parent/"root.txt").read_text(encoding="utf-8-sig").strip())/"widget"
        return {"lesson": [folder/"시간표위젯.pyw"],
                "shortcut": [folder/"바로가기위젯.pyw"],
                "calendar": [folder/"달력위젯.pyw",folder/"kit_calendar.pyw"],
                "usage": [CONF.parent.parent/"school-usage-widget"/"usage"/"widget.ps1"]}

    def fill_launch_menu(self):
        menu = self.launch_menu
        menu.delete(0,"end")
        active = self.running_widgets()
        names = {"lesson":"다음 수업","usage":"AI 사용량","shortcut":"바로가기","calendar":"캘린더"}
        try:
            installed = {k:any(path.is_file() for path in paths) for k,paths in self.paths().items()}
        except (ValueError,OSError):
            installed = dict.fromkeys(ORDER,False)
        available = {k for k in self.order if k not in active and installed[k] and k not in self.pending}
        self.checks = {}
        for key in self.order:
            checked = tk.BooleanVar(self.root,value=key in active)
            self.checks[key] = checked
            busy = key in self.pending
            suffix = ("  ·  켜는 중" if self.pending.get(key) else "  ·  끄는 중") if busy else ""
            if not installed[key] and key not in active:
                suffix = "  ·  미설치"
            menu.add_checkbutton(label=names[key]+suffix,variable=checked,
                state="normal" if not busy and (key in active or key in available) else "disabled",
                command=lambda k=key,v=checked:self.toggle_widget(k,v.get()))
        menu.add_separator()
        menu.add_command(label="꺼진 위젯 모두 켜기",state="normal" if available else "disabled",
                         command=lambda:self.start_widgets("widgets",available))
        menu.add_command(label="위젯 모두 끄기",state="normal" if active-set(self.pending) else "disabled",
                         command=self.stop_widgets)

    def start_widgets(self, key, selected):
        if self.launch(key):
            for item in selected:
                self.watch(item,True)

    def stop_widgets(self):
        # 한꺼번에 끄는 것은 잠깐 치우는 것이라, 다음 로그인 때 켤 선택은 그대로 둔다.
        running = self.running_widgets()
        for key in self.order:
            if key in running:
                self.toggle_widget(key,False,keep=True)

    def remember(self,key,wanted):
        path = CONF.with_name("startup.json")
        try:
            saved = json.loads(path.read_text(encoding="utf-8-sig"))["checked"]
            if not isinstance(saved,list):
                raise ValueError
            checked = {k for k in ORDER if k in saved}
        except (FileNotFoundError,ValueError,KeyError,TypeError):
            checked = self.running_widgets()
        if wanted:
            checked.add(key)
        else:
            checked.discard(key)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps({"checked":sorted(checked)}),encoding="utf8")
        os.replace(temp,path)

    def watch(self,key,wanted,remaining=40,keep=False):
        from tkinter import messagebox
        self.pending[key] = wanted
        if (key in self.running_widgets()) == wanted:
            self.pending.pop(key,None)
            try:
                if not keep:
                    self.remember(key,wanted)
            except OSError:
                messagebox.showwarning("위젯 관리","다음 로그인에 사용할 선택을 저장하지 못했습니다.",parent=self.root)
        elif remaining:
            self.root.after(250,lambda:self.watch(key,wanted,remaining-1,keep))
        else:
            self.pending.pop(key,None)
            if not wanted:
                messagebox.showwarning("위젯 관리","위젯이 아직 열려 있습니다. 진행 중인 작업이나 설정 창을 확인해 주세요.",parent=self.root)

    def toggle_widget(self,key,wanted,keep=False):
        from tkinter import messagebox
        if key in self.pending:
            return
        windows = widget_windows(self.verified,folded_only=False)
        if wanted:
            if key not in windows:
                self.start_widgets(key,{key})
            return
        if key not in windows:
            return
        try:
            paths = self.paths()[key]
            if key=="shortcut" and paths[0].with_name("widget_connection.py").is_file():
                if not messagebox.askyesno("바로가기 끄기","위젯이 연결한 업무망도 끊길 수 있습니다. 바로가기 위젯을 끌까요?",parent=self.root):
                    return
            h = windows[key][0]
            pid = W.DWORD()
            u.GetWindowThreadProcessId(W.HWND(h), C.byref(pid))
            if not pid.value or not matches_entry(pid.value,paths):
                raise OSError
            # Recheck after the process lookup in case the window was already replaced.
            current = W.DWORD()
            u.GetWindowThreadProcessId(W.HWND(h), C.byref(current))
            if current.value != pid.value or not u.PostMessageW(W.HWND(h),0x0010,0,0):
                raise OSError
        except (OSError,ValueError):
            messagebox.showwarning("위젯 관리","해당 위젯의 실행 경로를 확인하지 못해 종료하지 않았습니다.",parent=self.root)
            return
        self.watch(key,False,keep=keep)

    def launch(self, key):
        from tkinter import messagebox
        script = Path(__file__).resolve().with_name("Start-Widgets.ps1")
        try:
            if not script.is_file():
                raise FileNotFoundError
            shell = Path(os.environ["SystemRoot"])/"System32"/"WindowsPowerShell"/"v1.0"/"powershell.exe"
            subprocess.Popen([str(shell),"-NoProfile","-NonInteractive","-WindowStyle","Hidden",
                              "-ExecutionPolicy","Bypass","-File",str(script),"-Only",key],
                             cwd=script.parent,creationflags=0x08000000)
            return True
        except OSError:
            messagebox.showerror("위젯 관리","실행 도구를 찾을 수 없습니다. 정렬판을 다시 설치해 주세요.",parent=self.root)

    def popup(self,e):
        try:
            self.menu.tk_popup(e.x_root,e.y_root)
        finally:
            self.menu.grab_release()

    @staticmethod
    def read_transparency():
        try:
            n = int(CONF.with_name("transparency.txt").read_text(encoding="ascii"))
            return n if 0 <= n <= 80 else 0
        except (OSError, ValueError):
            return 0

    def set_transparency(self, percent):
        self.root.attributes("-alpha", (100-percent)/100)

    def transparency_dialog(self):
        from tkinter import ttk
        existing = getattr(self, "opacity_editor", None)
        if existing and existing.winfo_exists():
            existing.lift()
            return
        path = CONF.with_name("transparency.txt")
        original = self.read_transparency()
        win = self.opacity_editor = tk.Toplevel(self.root)
        win.title("접힌 위젯 투명도")
        win.attributes("-topmost", True)
        win.resizable(False, False)
        box = ttk.Frame(win, padding=16)
        box.pack()
        ttk.Label(box, text="접힌 위젯 투명도", font=("맑은 고딕", 11, "bold")).pack(anchor="w")
        row = ttk.Frame(box)
        row.pack(pady=(12, 6))
        value = tk.StringVar(win, str(original))
        slider = ttk.Scale(row, from_=0, to=80, length=round(212*self.unit), value=original)
        slider.pack(side="left")
        entry = ttk.Entry(row, textvariable=value, width=4, justify="center")
        entry.pack(side="left", padx=(12,4))
        ttk.Label(row, text="%").pack(side="left")
        hint = ttk.Label(box, text="0%는 불투명 · 80%가 가장 투명합니다.")
        hint.pack(anchor="w")
        footer = ttk.Frame(box)
        footer.pack(fill="x", pady=(14, 0))
        pending = None
        def write(n):
            nonlocal pending
            pending = None
            try:
                path.parent.mkdir(parents=True,exist_ok=True)
                tmp = path.with_suffix(".tmp")
                tmp.write_text(str(n), encoding="ascii")
                os.replace(tmp,path)
                self.set_transparency(n)
                return True
            except OSError:
                hint.configure(text="설정을 저장하지 못했습니다. 다시 시도하세요.")
                return False
        def preview(*_):
            nonlocal pending
            raw = value.get()
            valid = raw.isascii() and raw.isdigit() and len(raw)<=2 and int(raw)<=80
            save.configure(state="normal" if valid else "disabled")
            hint.configure(foreground="#51586B" if valid else "#B91C1C")
            if valid:
                n = int(raw)
                if round(slider.get()) != n:
                    slider.set(n)
                if pending:
                    win.after_cancel(pending)
                pending = win.after(45,lambda:write(n))
        def close(commit=False):
            nonlocal pending
            if commit and save.instate(["disabled"]):
                return
            if pending:
                win.after_cancel(pending)
                pending = None
            if write(int(value.get()) if commit else original):
                win.destroy()
        ttk.Button(footer,text="원래대로",command=lambda:value.set("0")).pack(side="left")
        save = ttk.Button(footer,text="저장",command=lambda:close(True))
        save.pack(side="right")
        ttk.Button(footer,text="취소",command=close).pack(side="right",padx=5)
        value.trace_add("write",preview)
        slider.configure(command=lambda v:value.set(str(round(float(v)))) if value.get()!=str(round(float(v))) else None)
        win.protocol("WM_DELETE_WINDOW", close)
        win.bind("<Escape>",lambda e:close())
        win.bind("<Return>",lambda e:close(True))
        win.update_idletasks()
        l,t,r,b = workarea(self.x,self.bottom-1)
        w,h = win.winfo_reqwidth(),win.winfo_reqheight()
        x = min(r-w-16,max(l+12,self.x))
        y = max(t+12,min(b-h-52,self.bottom-self.height-h-55))
        win.geometry(f"+{x}+{y}")
        win.grab_set()
        entry.focus_force()
        entry.selection_range(0,"end")

    def size_dialog(self):
        from tkinter import ttk
        existing = getattr(self, "size_editor", None)
        if existing and existing.winfo_exists():
            existing.lift()
            return
        path = CONF.with_name("size.txt")
        try:
            original = int(path.read_text(encoding="ascii").split(":",1)[1])
        except (OSError, ValueError, IndexError):
            original = 100
        original = original if 70 <= original <= 200 else 100
        win = self.size_editor = tk.Toplevel(self.root)
        win.title("접힌 위젯 크기")
        win.attributes("-topmost", True)
        win.resizable(False, False)
        box = ttk.Frame(win, padding=16)
        box.pack()
        ttk.Label(box, text="접힌 위젯 크기", font=("맑은 고딕", 11, "bold")).pack(anchor="w")
        row = ttk.Frame(box)
        row.pack(pady=(12, 6))
        value = tk.IntVar(win, original)
        text = tk.StringVar(win, f"{original}%")
        ttk.Scale(row, from_=70, to=200, length=round(212*self.unit), value=original,
                  command=lambda v:(value.set(5*round(float(v)/5)), text.set(f"{value.get()}%"))).pack(side="left")
        ttk.Label(row, textvariable=text, width=5, anchor="e").pack(side="left", padx=(10,0))
        hint = ttk.Label(box, text="적용을 누르면 접힌 위젯이 모두 이 크기가 됩니다.")
        hint.pack(anchor="w")
        footer = ttk.Frame(box)
        footer.pack(fill="x", pady=(14, 0))
        def apply():
            try:
                path.parent.mkdir(parents=True,exist_ok=True)
                temp = path.with_suffix(".tmp")
                temp.write_text(f"{uuid.uuid4().hex}:{value.get()}", encoding="ascii")
                os.replace(temp,path)
            except OSError:
                hint.configure(text="설정을 저장하지 못했습니다. 다시 시도하세요.")
        ttk.Button(footer,text="닫기",command=win.destroy).pack(side="right")
        ttk.Button(footer,text="적용",command=apply).pack(side="right",padx=5)
        win.bind("<Escape>",lambda e:win.destroy())
        win.update_idletasks()
        l,t,r,b = workarea(self.x,self.bottom-1)
        w,h = win.winfo_reqwidth(),win.winfo_reqheight()
        x = min(r-w-16,max(l+12,self.x))
        y = max(t+12,min(b-h-52,self.bottom-self.height-h-55))
        win.geometry(f"+{x}+{y}")

    def order_dialog(self):
        if self.editor is not None and self.editor.winfo_exists():
            self.editor.lift()
            return
        from tkinter import ttk
        win = self.editor = tk.Toplevel(self.root)
        win.title("위젯 순서")
        win.attributes("-topmost", True)
        win.resizable(False,False)
        box = ttk.Frame(win,padding=16)
        box.pack()
        ttk.Label(box,text="위에서 아래로 표시할 순서",font=("맑은 고딕",10,"bold")).pack(anchor="w",pady=(0,10))
        row = ttk.Frame(box)
        row.pack(fill="x")
        items = tk.Listbox(row,height=4,width=18,activestyle="none",exportselection=False,
                           font=("맑은 고딕",11),highlightthickness=1,bd=0,
                           selectbackground="#DBE9FF",selectforeground="#154599")
        items.pack(side="left",fill="both")
        controls = ttk.Frame(row)
        controls.pack(side="left",padx=(12,0))
        names = {"lesson":"다음 수업","usage":"AI 사용량","shortcut":"바로가기","calendar":"캘린더"}
        order = list(self.order)
        def select(i):
            items.delete(0,"end")
            for index,k in enumerate(order,1):
                items.insert("end",f"  {index}    {names[k]}")
            items.selection_set(i)
            items.activate(i)
            update_buttons()
        def update_buttons(*args):
            selected = items.curselection()
            up.configure(state="normal" if selected and selected[0]>0 else "disabled")
            down.configure(state="normal" if selected and selected[0]<len(order)-1 else "disabled")
        def shift(delta):
            if not items.curselection():
                return "break"
            i = items.curselection()[0]
            j = i+delta
            if 0<=j<len(order):
                order[i],order[j] = order[j],order[i]
                select(j)
            return "break"
        up = ttk.Button(controls,text="▲ 위로",command=lambda:shift(-1))
        down = ttk.Button(controls,text="▼ 아래로",command=lambda:shift(1))
        up.pack(pady=2)
        down.pack(pady=2)
        items.bind("<<ListboxSelect>>",update_buttons)
        items.bind("<Control-Up>",lambda e:shift(-1))
        items.bind("<Control-Down>",lambda e:shift(1))
        def apply():
            self.order = tuple(order)
            self.layout()
            self.store()
            win.destroy()
        def reset_order():
            order[:] = ORDER
            select(0)
        footer = ttk.Frame(box)
        footer.pack(fill="x",pady=(14,0))
        ttk.Button(footer,text="기본 순서",command=reset_order).pack(side="left")
        ttk.Button(footer,text="저장",command=apply).pack(side="right")
        ttk.Button(footer,text="취소",command=win.destroy).pack(side="right",padx=5)
        win.bind("<Escape>",lambda e:win.destroy())
        select(0)
        win.update_idletasks()
        l,t,r,b = workarea(self.x,self.bottom-1)
        w,h = win.winfo_reqwidth(),win.winfo_reqheight()
        x = min(r-w-16,max(l+12,self.x))
        y = max(t+12,min(b-h-52,self.bottom-self.height-h-55))
        win.geometry(f"+{x}+{y}")
        items.focus_force()

    def snap(self):
        self.arrange()

    def arrange(self):
        restore_minimized(self.verified)
        self.free.clear()
        self.pressed = None
        self.layout()
        self.store()

    def start(self,e):
        self.dragging = (e.x_root-self.x, e.y_root-self.bottom)
        self.pressed = None

    def drag(self,e):
        if self.dragging:
            dest = e.x_root-self.dragging[0], e.y_root-self.dragging[1]
            if dest != (self.x,self.bottom):
                self.side.set("custom")
                self.x,self.bottom = dest
            self.layout()

    def end(self,e):
        self.drag(e)
        self.dragging = None
        self.store()

    def slot(self, key):
        """끌고 있는 위젯이 정렬판 가까이에 있으면, 끼워 넣을 순서를 돌려준다."""
        h,w,hh = self.windows[key]
        x,y = rect(h)[:2]
        others = [k for k in self.order if k in self.windows and k not in self.free and k != key]
        width = max([w]+[self.windows[k][1] for k in others])
        height = sum(self.windows[k][2]+self.gap for k in others)+hh
        m = round(48*self.unit)
        top = self.bottom-height
        if not (x < self.x+self.grip+self.gap+width+m and x+w > self.x-m and y < self.bottom+m and y+hh > top-m):
            return None
        edge, index = top, 0
        for k in others:
            if y+hh/2 > edge+self.windows[k][2]/2:
                index += 1
            edge += self.windows[k][2]+self.gap
        order = [k for k in self.order if k != key]
        at = order.index(others[index]) if index < len(others) else (order.index(others[-1])+1 if others else 0)
        order.insert(at,key)
        return tuple(order)

    def glide(self, h, point):
        if h in self.anim and self.anim[h][1] == point:
            return
        start = rect(h)[:2]
        if start == point:
            self.anim.pop(h,None)
            return
        running = bool(self.anim)
        self.anim[h] = (start, point, time.monotonic())
        if not running:
            self.tick()

    def tick(self):
        for h,(start,end,since) in list(self.anim.items()):
            t = min(1.0,(time.monotonic()-since)/0.18)
            ease = 1-(1-t)**3
            move(h, start[0]+(end[0]-start[0])*ease, start[1]+(end[1]-start[1])*ease)
            if t >= 1:
                del self.anim[h]
        if self.anim:
            self.root.after(12,self.tick)

    def layout(self):
        order = self.preview or self.order
        keys = [k for k in order if k in self.windows and
                (self.preview is not None if k == self.pressed else k not in self.free)]
        gap = self.gap
        width = max((self.windows[k][1] for k in keys),default=0)
        height = sum(self.windows[k][2] for k in keys)+gap*(len(keys)-1) if keys else round(28*self.unit)
        l,t,r,b = workarea(self.x+5,self.bottom-5)
        if self.side.get() in ("left","right"):
            self.x = l+14 if self.side.get()=="left" else r-width-gap-self.grip-14
            self.bottom = b-14
        self.x = max(l,min(self.x,r-width-gap-self.grip))
        self.bottom = max(t+height,min(self.bottom,b))
        y = self.bottom-height
        if height != self.height or not self.root.winfo_ismapped():
            self.height = height
            self.root.geometry(f"{self.grip}x{height}+{self.x}+{y}")
            self.bar.delete("all")
            for dx in (-2,2):
                for dy in (-6,0,6):
                    a,b = self.grip//2+dx, height//2+dy
                    self.bar.create_oval(a-1,b-1,a+1,b+1,outline="",fill=self.dots)
            self.root.deiconify()
            self.root.update_idletasks()
            h = int(self.root.wm_frame(),16)
            g = C.windll.gdi32
            g.CreateRoundRectRgn.restype = W.HRGN
            u.SetWindowRgn(W.HWND(h),W.HRGN(g.CreateRoundRectRgn(0,0,self.grip+1,height+1,14,14)),True)
        handle = int(self.root.wm_frame(),16)
        if rect(handle)[:2] != (self.x,y):
            move(handle,self.x,y)
        self.targets = {}
        for key in keys:
            h,w,hh = self.windows[key]
            point = self.x+self.grip+gap,y
            self.targets[key] = point
            if key == self.pressed:
                self.anim.pop(h,None)
            elif self.dragging:
                self.anim.pop(h,None)
                move(h,*point)
            else:
                self.glide(h,point)
            y += hh+gap

    def poll(self):
        try:
            self.scan()
        finally:
            self.root.after(65 if self.windows else 350,self.poll)

    def scan(self):
        if self.dragging:
            return
        now = folded_windows(self.verified)
        changed = now != self.windows or not self.height
        for key in self.windows.keys()-now.keys():
            if key in self.free and u.IsWindowVisible(self.windows[key][0]):
                self.free.discard(key)
                self.store()
        self.windows = now
        down = bool(u.GetAsyncKeyState(1) & 0x8000)
        if down and not self.pressed:
            h = u.GetAncestor(u.WindowFromPoint(W.POINT(*cursor())),2)
            self.pressed = next((k for k,(handle,_,_) in now.items() if handle==h),None)
        if self.pressed and down and self.pressed in now:
            preview = self.slot(self.pressed)
            if preview != self.preview:
                self.preview = preview
                self.bar.configure(bg=self.hover if preview else self.background)
                changed = True
        if self.pressed and not down:
            key,self.pressed = self.pressed,None
            self.preview = None
            self.bar.configure(bg=self.background)
            if key in now:
                order = self.slot(key)
                if order:
                    self.order = order
                    self.free.discard(key)
                else:
                    self.free.add(key)
                self.store()
            changed = True
        if changed or (now and not down):
            self.layout()
        if not down and time.monotonic()-self.lifted > 1:
            self.lifted = time.monotonic()
            restore_minimized(self.verified)
            own = [int(self.root.wm_frame(),16)] if self.root.winfo_ismapped() else []
            lift(own+[h for h,_,_ in now.values()])


if __name__ == "__main__":
    kernel.CreateMutexW.restype = W.HANDLE
    lock = kernel.CreateMutexW(None,False,"Local\\SchoolWidgetDock")
    if kernel.GetLastError() != 183:
        # 프로그램 전체에 건다 — 스레드에만 걸면 배율이 다른 확장 화면에서 메뉴의 보이는 줄과 눌리는 줄이 어긋난다
        try:
            C.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError,OSError):
            pass
        u.SetThreadDpiAwarenessContext(C.c_void_p(-2))
        Dock().root.mainloop()
