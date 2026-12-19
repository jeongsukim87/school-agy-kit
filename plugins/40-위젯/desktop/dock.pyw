"""Windows desktop dock for collapsed widgets only. No account or schedule access."""
import ctypes as C
from ctypes import wintypes as W
import json
import os
from pathlib import Path
import subprocess
import tkinter as tk

u = C.windll.user32
kernel = C.windll.kernel32
ORDER = ("lesson", "usage", "shortcut", "calendar")
TITLES = {"시간표 위젯":"lesson", "AI 사용량 위젯":"usage", "tk":"shortcut", "달력 위젯":"calendar"}
CONF = Path(os.environ["LOCALAPPDATA"]) / "SchoolWidgetLauncher" / "dock.json"
ENUM = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
u.GetAncestor.restype = W.HWND
u.WindowFromPoint.restype = W.HWND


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


def folded_windows(verified):
    found = {}
    @ENUM
    def visit(h, _):
        if not u.IsWindowVisible(h) or u.IsIconic(h):
            return True
        x,y,w,hgt = rect(h)
        if not (90 <= w <= 400 and abs(w*28/96-hgt) <= 2):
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


class Dock:
    def __init__(self):
        self.root = r = tk.Tk()
        r.withdraw()
        r.title("위젯 정렬판")
        r.overrideredirect(True)
        r.attributes("-topmost",True)
        r.attributes("-alpha",0.80)
        self.unit = r.winfo_fpixels("1i")/96
        self.grip = round(16*self.unit)
        self.gap = round(5*self.unit)
        self.bar = tk.Canvas(r, highlightthickness=0, bd=0, cursor="fleur", bg="#282A34")
        self.bar.pack(fill="both",expand=True)
        self.bar.bind("<ButtonPress-1>",self.start)
        self.bar.bind("<B1-Motion>",self.drag)
        self.bar.bind("<ButtonRelease-1>",self.end)
        self.bar.bind("<Button-3>",self.popup)
        self.bar.bind("<Enter>",lambda e:self.bar.configure(bg="#414656"))
        self.bar.bind("<Leave>",lambda e:self.bar.configure(bg="#282A34"))
        self.menu = tk.Menu(r, tearoff=False, font=("맑은 고딕",10))
        self.menu.add_command(label="정렬", command=self.arrange)
        self.menu.add_command(label="왼쪽 아래로", command=self.reset)
        self.menu.add_separator()
        self.menu.add_command(label="정렬판만 끄기",command=r.destroy)
        self.verified = {}
        self.windows = {}
        self.dragging = self.pressed = None
        self.targets = {}
        self.height = 0
        self.default()
        try:
            state = json.loads(CONF.read_text(encoding="utf8"))
            position = int(state["x"]), int(state["bottom"])
            self.free = set(state["free"]).intersection(ORDER)
            self.x, self.bottom = position
        except (OSError,ValueError,TypeError,KeyError):
            self.default()
        self.poll()

    def default(self):
        left,_,_,bottom = workarea()
        self.x,self.bottom = left+14,bottom-14
        self.free = set()

    def store(self):
        CONF.parent.mkdir(exist_ok=True,parents=True)
        temp = CONF.with_suffix(".tmp")
        temp.write_text(json.dumps(dict(x=self.x,bottom=self.bottom,free=sorted(self.free))),encoding="utf8")
        os.replace(temp,CONF)

    def popup(self,e):
        try:
            self.menu.tk_popup(e.x_root,e.y_root)
        finally:
            self.menu.grab_release()

    def reset(self):
        self.default()
        self.arrange()

    def arrange(self):
        self.free.clear()
        self.pressed = None
        self.layout()
        self.store()

    def start(self,e):
        self.dragging = (e.x_root-self.x, e.y_root-self.bottom)
        self.pressed = None

    def drag(self,e):
        if self.dragging:
            self.x,self.bottom = e.x_root-self.dragging[0], e.y_root-self.dragging[1]
            self.layout()

    def end(self,e):
        self.drag(e)
        self.dragging = None
        self.store()

    def layout(self):
        keys = [k for k in ORDER if k in self.windows and k not in self.free]
        if not self.windows:
            self.root.withdraw()
            self.targets = {}
            self.height = 0
            return
        gap = self.gap
        width = max((self.windows[k][1] for k in keys),default=0)
        height = sum(self.windows[k][2] for k in keys)+gap*(len(keys)-1) if keys else round(28*self.unit)
        l,t,r,b = workarea(self.x+5,self.bottom-5)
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
                    self.bar.create_oval(a-1,b-1,a+1,b+1,outline="",fill="#D7DBE9")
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
            if key != self.pressed and rect(h)[:2] != point:
                move(h,*point)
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
        changed = now != self.windows
        for key in self.windows.keys()-now.keys():
            if key in self.free and u.IsWindowVisible(self.windows[key][0]):
                self.free.discard(key)
                self.store()
        self.windows = now
        down = bool(u.GetAsyncKeyState(1) & 0x8000)
        if down and not self.pressed:
            h = u.GetAncestor(u.WindowFromPoint(W.POINT(*cursor())),2)
            self.pressed = next((k for k,(handle,_,_) in now.items() if handle==h),None)
        if self.pressed and not down:
            key,self.pressed = self.pressed,None
            if key in now and key in self.targets:
                x,y = rect(now[key][0])[:2]
                a,b = self.targets[key]
                if max(abs(x-a),abs(y-b)) > self.gap:
                    self.free.add(key)
                    self.store()
            changed = True
        if changed or (now and not down):
            self.layout()


if __name__ == "__main__":
    kernel.CreateMutexW.restype = W.HANDLE
    lock = kernel.CreateMutexW(None,False,"Local\\SchoolWidgetDock")
    if kernel.GetLastError() != 183:
        u.SetThreadDpiAwarenessContext(C.c_void_p(-2))
        Dock().root.mainloop()
