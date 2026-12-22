"""Per-widget UI releases. Never access a host's accounts, schedule or settings."""
import hashlib
import json
import os
import queue
import shutil
import tempfile
import threading
import time
import tkinter as tk
from tkinter import messagebox
import urllib.request
from pathlib import Path

API = "https://api.github.com/repos/jeongsukim87/school-agy-kit/git/"
PREFIX = "plugins/40-위젯/desktop/"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("redirect")


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "SchoolDesktopWidgets", "Cache-Control": "no-cache"})
    with urllib.request.build_opener(NoRedirect).open(req, timeout=10) as response:
        raw = response.read(4_000_001)
        if len(raw) > 4_000_000:
            raise ValueError("size")
        return json.loads(raw)


def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def prepare(base, kind):
    import base64
    tree = get(API + "trees/main?recursive=1")
    if tree.get("truncated"):
        raise ValueError("tree")
    index = {item["path"]: item["sha"] for item in tree["tree"] if item["type"] == "blob"}
    files = {"client.py": index[PREFIX+"client.py"], "ui.py": index[PREFIX+kind+".py"]}
    def matches(folder):
        return all((folder/name).is_file() and blob((folder/name).read_bytes()) == sha for name, sha in files.items())
    if matches(base/"active"):
        if (base/"pending").exists():
            shutil.rmtree(base/"pending")
        return "최신 버전입니다."
    if not matches(base/"pending"):
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            stage = Path(tmp)/"release"
            stage.mkdir()
            for name, sha in files.items():
                if len(sha) != 40 or any(c not in "0123456789abcdef" for c in sha):
                    raise ValueError("id")
                obj = get(API+"blobs/"+sha)
                raw = base64.b64decode(obj["content"])
                if obj.get("encoding") != "base64" or blob(raw) != sha:
                    raise ValueError("integrity")
                compile(raw, name, "exec")
                (stage/name).write_bytes(raw)
            if (base/"pending").exists():
                shutil.rmtree(base/"pending")
            stage.rename(base/"pending")
    return "새 버전을 받았습니다. 다음 실행 때 적용됩니다."


PALETTE = {
    "검정":"#202024", "남색":"#192D47", "청록":"#123C3C",
    "자두색":"#39283F", "갈색":"#3C2D28", "로즈":"#692D49",
    "하늘":"#DEEEFF", "민트":"#D7F5EA", "라벤더":"#ECE4FF",
    "크림":"#FFF2CE", "살구":"#FFE4D4", "핑크":"#FFDFEC",
}


def palette_window(widget):
    """A keyboard-accessible, two-row paint palette at the pointer."""
    r = widget.root
    win = tk.Toplevel(r)
    win.withdraw()
    win.overrideredirect(True)
    win.attributes("-topmost", True)
    win.configure(bg="#CFD3DE", padx=1, pady=1)
    box = tk.Frame(win, bg="#FFFFFF", padx=9, pady=8)
    box.pack()
    colors = list(widget.palette.items())
    selected = widget.theme.get()
    scale = r.winfo_fpixels("1i")/96
    step = round(34*scale)
    images = []
    buttons = []
    def dismiss(event=None):
        if win.winfo_exists():
            win.destroy()
    def choose(name):
        dismiss()
        widget.theme.set(name)
        widget.change_background()
    def icon(color, checked):
        from PIL import Image, ImageDraw, ImageTk
        im = Image.new("RGBA", (136,136))
        draw = ImageDraw.Draw(im)
        if checked:
            draw.ellipse((4,4,131,131), outline="#475EEF", width=7)
        draw.ellipse((17,17,118,118), fill=color, outline="#00000020", width=2)
        if checked:
            ink = "#202436" if int(color[1:3],16)>160 else "white"
            draw.line([(44,68),(61,85),(92,51)], fill=ink, width=9, joint="curve")
        return ImageTk.PhotoImage(im.resize((step,step), Image.Resampling.LANCZOS), master=win)
    for i,(name,color) in enumerate(colors):
        b = tk.Button(box, command=lambda key=name: choose(key), bd=0, relief="flat",
                      bg="white", activebackground="#E8EBFF", cursor="hand2",
                      highlightthickness=0, padx=0, pady=0, takefocus=True)
        try:
            images.append(icon(color, name==selected))
            b.configure(image=images[-1])
        except (ImportError, AttributeError):
            b.configure(text="◉" if name==selected else "●", fg=color,
                        font=("Segoe UI Symbol",-round(step*0.8)))
        b.grid(row=i//6,column=i%6)
        b.bind("<Enter>", lambda e:e.widget.configure(bg="#EFF2FA"))
        b.bind("<Leave>", lambda e:e.widget.configure(bg="white"))
        b.bind("<FocusIn>", lambda e:e.widget.configure(bg="#FFFFFF" if e.widget==buttons[focus] else "#E9EDFB"))
        b.bind("<FocusOut>", lambda e:e.widget.configure(bg="white"))
        b.bind("<Return>", lambda e:e.widget.invoke())
        buttons.append(b)
    win.icons = images
    win.update_idletasks()
    x,y = r.winfo_pointerxy()
    width,height = win.winfo_reqwidth(),win.winfo_reqheight()
    import ctypes as ct
    from ctypes import wintypes as wt
    class Area(ct.Structure):
        _fields_=[("size",wt.DWORD),("monitor",wt.RECT),("work",wt.RECT),("flags",wt.DWORD)]
    user = ct.windll.user32
    info = Area()
    info.size = ct.sizeof(info)
    user.MonitorFromPoint.restype = wt.HMONITOR
    if user.GetMonitorInfoW(wt.HMONITOR(user.MonitorFromPoint(wt.POINT(x,y),2)),ct.byref(info)):
        a=info.work
        x=max(a.left,min(x-10,a.right-width))
        y=max(a.top,min(y-10,a.bottom-height))
    win.geometry("+%d+%d" % (x,y))
    win.bind("<Escape>",dismiss)
    def outside(e):
        if not (0<=e.x_root-win.winfo_rootx()<width and 0<=e.y_root-win.winfo_rooty()<height):
            dismiss()
            return "break"
    win.bind("<ButtonPress>",outside)
    win.deiconify()
    win.grab_set()
    focus = next((i for i,pair in enumerate(colors) if pair[0]==selected),0)
    buttons[focus].focus_force()
    for key, delta in (("Left",-1),("Right",1),("Up",-6),("Down",6)):
        win.bind("<"+key+">", lambda e,n=delta:buttons[(buttons.index(e.widget)+n)%len(buttons)].focus_set() if e.widget in buttons else None)
    return win


def attach(ui, base, kind):
    class Managed(ui):
        def __init__(self):
            self._alpha_path = base.parent.parent/"SchoolWidgetLauncher"/"transparency.txt"
            self._color_stamp = None
            self._alpha_stamp = None
            self._alpha_value = 0
            self._alpha_table = (0,None)
            self._size_stamp = None
            super().__init__()
            self.root.after(180, self.poll_transparency)
            self._checking = False
            menu = self.m if kind == "shortcut" else self.menu
            if hasattr(self, "palette"):
                self.palette = {("기본" if kind=="lesson" and k=="검정" else k): v
                                for k,v in PALETTE.items()}
                if kind == "lesson":
                    self.apply_theme(self.conf.get("theme") or "기본")
                else:
                    self.change_background(False)
                self.sync_color()
                for index in range(menu.index("end")+1):
                    if menu.type(index)=="cascade" and menu.entrycget(index,"label")=="배경색":
                        menu.delete(index)
                        menu.insert_command(index,label="배경색…",command=lambda:self.root.after_idle(lambda:palette_window(self)))
                        break
            pos = menu.index("end")
            menu.insert_command(pos, label="업데이트 확인", command=lambda: self.check_release(True))
            if hasattr(menu,"configure"):
                dock = Path(os.environ["LOCALAPPDATA"])/"SchoolWidgetLauncher"/"dock.pyw"
                def show_restore():
                    import ctypes
                    for i in range(menu.index("end")+1):
                        if menu.type(i)=="command" and menu.entrycget(i,"label")=="정렬판 켜기":
                            menu.delete(i)
                            break
                    if dock.is_file() and not ctypes.windll.user32.FindWindowW("TkTopLevel","위젯 정렬판"):
                        menu.insert_command(menu.index("end"),label="정렬판 켜기",command=lambda:self.restart_dock(dock))
                menu.configure(postcommand=show_restore)
            self.root.after(3500, self.periodic_release)

        def sync_color(self):
            # Each widget consumes a dock choice once. Later individual edits take priority.
            path = self._alpha_path.with_name("theme.txt")
            try:
                stamp = path.stat().st_mtime_ns
                if self._color_stamp == stamp:
                    return
                raw = path.read_text(encoding="utf8")
                token, name = raw.split(":", 1)
                if len(token)!=32 or name not in PALETTE:
                    return
                ack = base/"theme-applied"
                if not ack.exists() or ack.read_text(encoding="utf8") != token:
                    self.theme.set("기본" if kind=="lesson" and name=="검정" else name)
                    self.change_background()
                    ack.write_text(token, encoding="utf8")
                self._color_stamp = stamp
            except (OSError, ValueError):
                pass

        def sync_size(self):
            # Folded chips only. Read again at every start, so nothing else is saved.
            path = self._alpha_path.with_name("size.txt")
            try:
                stamp = path.stat().st_mtime_ns
                if self._size_stamp == stamp:
                    return
                token, percent = path.read_text(encoding="ascii").split(":", 1)
                if len(token)!=32 or not percent.isdigit() or not 70<=int(percent)<=200:
                    return
                self.size_chip(int(percent) / 100)
                self._size_stamp = stamp
            except (OSError, ValueError):
                pass

        def size_chip(self, ratio):
            chip = getattr(self, "chip", None)
            if chip is None:
                return
            chip.configure(width=round(96*self.unit*ratio), height=round(28*self.unit*ratio))
            if getattr(self, "folded", False):
                self.root.update_idletasks()
                self.paint_chip()

        def read_transparency(self):
            try:
                stamp = self._alpha_path.stat().st_mtime_ns
                if stamp != self._alpha_stamp:
                    raw = self._alpha_path.read_text(encoding="ascii")
                    self._alpha_value = int(raw) if raw.isdigit() and len(raw)<=2 and int(raw)<=80 else 0
                    self._alpha_stamp = stamp
            except FileNotFoundError:
                self._alpha_value = 0
                self._alpha_stamp = None
            except (OSError, ValueError):
                pass
            return self._alpha_value

        def present_chip(self, width, height, pixels):
            # Win32 layered windows use premultiplied BGRA, so attenuate all four channels.
            n = self.read_transparency()
            if n:
                if self._alpha_table[0] != n:
                    self._alpha_table = (n, bytes(round(v*(100-n)/100) for v in range(256)))
                pixels = pixels.translate(self._alpha_table[1])
            super().present_chip(width, height, pixels)

        def poll_transparency(self):
            try:
                self.sync_color()
                self.sync_size()
                if getattr(self,"folded",False):
                    old = self._alpha_value
                    if self.read_transparency() != old:
                        self.paint_chip()
            finally:
                self.root.after(180 if getattr(self,"folded",False) else 800, self.poll_transparency)

        def restart_dock(self, dock):
            import subprocess, sys
            try:
                python = Path(sys.executable).with_name("pythonw.exe")
                subprocess.Popen([str(python),str(dock)],cwd=str(dock.parent),creationflags=0x08000000)
            except OSError:
                messagebox.showerror("위젯 정렬판","정렬판 설치 경로를 확인해 주세요.",parent=self.root)

        def periodic_release(self):
            self.root.after(6*60*60*1000, self.periodic_release)
            self.check_release()

        def check_release(self, manual=False):
            if self._checking:
                self._report |= manual
                return
            stamp = base/"checked"
            if not manual and stamp.exists() and 0 <= time.time()-stamp.stat().st_mtime < 21600:
                return
            self._checking, self._report = True, manual
            results = queue.Queue()
            def worker():
                try:
                    message = prepare(base, kind)
                    stamp.touch()
                except Exception:
                    message = "업데이트를 확인하지 못했습니다. 현재 버전을 계속 사용합니다."
                results.put(message)
            def poll():
                if results.empty():
                    self.root.after(200, poll)
                    return
                self._checking = False
                if self._report:
                    messagebox.showinfo("위젯 업데이트", results.get(), parent=self.root)
            threading.Thread(target=worker, daemon=True).start()
            poll()
    return Managed
