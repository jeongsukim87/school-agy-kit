"""Next-lesson presentation layer. The host owns the timetable and settings."""
import ctypes
import ctypes.wintypes as wt
import tkinter as tk
from datetime import datetime, timedelta

SCALE_MIN, SCALE_MAX = 0.7, 2.5

class LessonUI:
    def __init__(self):
        self.folded = self.chip_layer = self.dragging = self.previewing = False
        self.press = self.want_pos = None
        super().__init__()
        r = self.root
        self.unit = round(r.winfo_fpixels("1i")) / 96
        r.attributes("-alpha", 1.0)
        for event in ("<ButtonPress-1>", "<B1-Motion>", "<ButtonRelease-1>", "<Double-Button-1>", "<Button-3>", "<Control-MouseWheel>"):
            r.unbind(event)
        self.title.grid_configure(columnspan=3)
        self.arrow = tk.Label(r, text="▶", cursor="hand2", padx=4)
        self.arrow.grid(row=0, column=3, rowspan=2, sticky="nsew")
        self.expanded = r.grid_slaves()
        for item in self.expanded:
            if item is self.grip:
                item.bind("<Button-3>", self.popup_menu)
                continue
            item.unbind("<Control-MouseWheel>")
            if item is self.arrow:
                self.draggable(item, lambda e: self.toggle_fold())
            else:
                self.draggable(item)
                item.bind("<Double-Button-1>", lambda e: self.drag_start(e, lambda ev: self.open_window(0)))
        # Empty root padding also moves the window. Child bindings already handle their own events.
        r.bind("<ButtonPress-1>", lambda e: self.drag_start(e) if e.widget is r else None)
        r.bind("<B1-Motion>", lambda e: self.drag_move(e) if e.widget is r else None)
        r.bind("<ButtonRelease-1>", lambda e: self.drag_end(e) if e.widget is r else None)
        r.bind("<Button-3>", lambda e: self.popup_menu(e) if e.widget is r or e.widget is self.grip else None)
        r.bind("<Control-MouseWheel>", self.wheel_size)
        self.menu.delete(3, "end")
        self.menu.add_command(label="접기", command=self.toggle_fold)
        self.fold_index = self.menu.index("end")
        self.menu.add_command(label="위젯 크기", command=self.size_dialog)
        self.size_index = self.menu.index("end")
        self.build_chip()
        self.menu.add_command(label="교사용 학교코드 확인 방법…",command=self.school_code_help)
        self.menu.add_separator()
        self.menu.add_command(label="끄기", command=r.destroy)
        self.set_scale(self.state.get("scale", 1))
        self.apply_theme(self.conf.get("theme") or "기본")
        r.update_idletasks()
        if self.state.get("folded"):
            self.toggle_fold()

    def find_school(self):
        # Some older settings screens passed timeout= to a one-argument UI adapter.
        if self._search_adapter is None:
            return super().find_school()
        query = self.v_find.get().strip()
        if not query:
            self.set_msg.configure(text="학교 찾기 칸에 이름을 입력해 주세요.")
            return
        import queue, threading, time
        win = self.win
        self.found = []
        self.find_list.delete(0, "end")
        self.set_msg.configure(text="찾는 중…")
        result = self._search_result = queue.Queue()
        deadline = time.monotonic()+60
        def worker():
            try:
                result.put(self._search_adapter(["--search",query]))
            except Exception:
                result.put(None)
        def finish():
            if win is not self.win or not win.winfo_exists() or result is not self._search_result:
                return
            if time.monotonic() > deadline:
                self.set_msg.configure(text="응답이 늦습니다. 잠시 뒤 다시 찾아주세요.")
                return
            if result.empty():
                self.root.after(120,finish)
                return
            response = result.get()
            if not isinstance(response,dict) or not response.get("ok"):
                self.set_msg.configure(text="검색하지 못했습니다. 연결을 확인하고 다시 시도하세요.")
                return
            self.show_found(response)
        threading.Thread(target=worker,daemon=True).start()
        self.root.after(100,finish)

    def apply_theme(self, name=None):
        if name and name in getattr(self,"palette",{}):
            bg = self.palette[name]
            dark = int(bg[1:3],16) <= 160
            self.col = dict(bg=bg, ink="#ffffff" if dark else "#19182B",
                            gray="#DADCEB" if dark else "#38364B",
                            accent="#FFDF83" if dark else "#A21542")
            super().apply_theme(None)
            self.draw()
        else:
            super().apply_theme(name)
        if not hasattr(self, "chip"):
            return
        self.bar_bg = self.col["bg"]
        self.hover_bg = self.col["bg"]
        self.arrow_fg = self.col["gray"]
        self.arrow.configure(bg=self.bar_bg, fg=self.arrow_fg)
        self.chip.itemconfigure(self.chip_dot, fill="#D2ACFF" if self.col["ink"]=="#ffffff" else "#6236AC")
        self.chip.itemconfigure(self.chip_title, fill=self.col["ink"])
        self.chip.itemconfigure(self.chip_arrow, fill=self.arrow_fg)
        if name:
            self.theme.set(name)
        self.paint_chip()

    def change_background(self, persist=True):
        if persist:
            self.pick_theme(self.theme.get())

    def mark_swatch(self):
        if getattr(self, "swatches", None) and self.win and self.win.winfo_exists():
            super().mark_swatch()

    def set_scale(self, s, save=False):
        if not hasattr(self, "arrow"):
            return super().set_scale(s, save)
        self.scale = round(min(SCALE_MAX, max(SCALE_MIN, float(s))), 2)
        px = self.scale*self.unit
        for f in (self.f, self.fb):
            f.configure(size=-round(12*px))
        self.arrow.configure(font=("Malgun Gothic", -round(11*px)))
        self.grip.configure(font=("Malgun Gothic", -round(10*px)))
        self.title.grid_configure(padx=round(10*px), pady=(round(5*px), 2))
        if self.folded:
            self.title.grid_remove()
        self.size_label()
        if not self.folded:
            r = self.root
            r.update_idletasks()
            self.move_to(*keep_on_monitor(r.winfo_x(), r.winfo_y(), r.winfo_reqwidth(), r.winfo_reqheight()))
        if save:
            self.resize_end()

    def resize_to(self, s, side, save=False):
        self.set_scale(s, save)

    def grip_end(self, e):
        self.resize_end()

    def got(self, res, conf):
        # Keep the last successful timestamp separate from the retry timer.
        if self._legacy_ui and not res.get("ok") and all(
                self.conf.get(k) == conf.get(k) for k in ("school", "teacher")):
            self.fetching = False
            self._failed_at = datetime.now()
            same = self.data.get("_key") == [conf.get("school"), conf.get("teacher")]
            if same and self.data.get("weeks"):
                self.note = "갱신 실패 · 저장본"
            else:
                self.note = "갱신 실패 · 학교코드 확인"
                if not same:
                    self.data = {}
            self.draw()
            if self.win and self.win.winfo_exists():
                self.fill_week()
            return
        self._failed_at = None
        return super().got(res, conf)

    @staticmethod
    def school_code_help():
        from tkinter import messagebox
        messagebox.showinfo("교사용 학교코드",
                            "교내 컴시간알리미 또는 일과진행에서 [학교코드]를 눌러 확인하세요.\n"
                            "학생용 학교명 검색 결과만으로 교사용 코드를 확인할 수는 없습니다.")

    def tick(self):
        if self._failed_at and datetime.now()-self._failed_at < timedelta(minutes=2):
            try:
                self.draw()
            finally:
                self.root.after(30000, self.tick)
            return
        # The original tick also restores the expanded position. Keep the chip independent.
        if not (self.folded or self.press or self.previewing):
            return super().tick()
        try:
            last = self.data.get("_at")
            minutes = 2 if self.note.startswith("갱신 실패") else max(5, int(self.conf.get("refresh_min") or 30))
            if not last or datetime.now()-datetime.fromisoformat(last) > timedelta(minutes=minutes):
                self.refresh()
            self.draw()
        finally:
            self.root.after(30000, self.tick)

    def round_corners(self):
        if not self.chip_layer:
            super().round_corners()

    def resize_end(self):
        if not self.folded:
            self.root.update_idletasks()
            self.state.update(x=self.root.winfo_x(), y=self.root.winfo_y())
        self.state["scale"] = self.scale
        write_json(STATE, self.state)

    def save_corner(self):
        self.root.update_idletasks()
# Common controls
    def size_dialog(self):
        from tkinter import ttk
        original = round(self.scale*100)
        pos = self.root.winfo_x(), self.root.winfo_y()
        self.previewing = True
        dialog = tk.Toplevel(self.root)
        dialog.title("다음 수업 · 위젯 크기")
        dialog.attributes("-topmost", True)
        dialog.resizable(False, False)
        panel = ttk.Frame(dialog, padding=18)
        panel.pack()
        ttk.Label(panel, text="펼친 위젯 크기", font=("Malgun Gothic", 11, "bold")).pack(anchor="w")
        row = ttk.Frame(panel)
        row.pack(fill="x", pady=10)
        text = tk.StringVar(dialog, str(original))
        slider = ttk.Scale(row, from_=70, to=250, length=round(250*self.unit), value=original)
        slider.pack(side="left")
        entry = ttk.Entry(row, width=5, justify="center", textvariable=text)
        entry.pack(side="left", padx=6)
        ttk.Label(row, text="%").pack(side="left")
        hint = ttk.Label(panel, text="70~250% · 1% 단위")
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
            valid = len(raw) in (2, 3) and raw.isascii() and raw.isdigit() and not raw.startswith("0") and 70 <= int(raw) <= 250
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
            "기본": "#202024", "남색": "#182D49", "청록": "#103C3A",
            "자두색": "#412540", "갈색": "#402C24", "로즈": "#762D50",
            "하늘": "#D3E9FF", "민트": "#C5F2E3", "라벤더": "#E5DAFF",
            "크림": "#FFF1C6", "살구": "#FFDCC6", "핑크": "#FFD3E5",
        }
        self.palette.update({name: color for name, color in THEMES if name in self.palette})
        name = self.conf.get("theme", "기본")
        self.theme = tk.StringVar(value=name if name in self.palette else "기본")
        colors = tk.Menu(self.menu, tearoff=0)
        self.menu_swatches = []
        u = self.root.winfo_fpixels("1i") / 96
        w, h = round(82*u), round(17*u)
        for label, color in self.palette.items():
            swatch = tk.PhotoImage(master=self.root, width=w, height=h)
            swatch.put(color, to=(0, 0, w, h))
            self.menu_swatches.append(swatch)
            colors.add_radiobutton(image=swatch, variable=self.theme, value=label, command=self.change_background)
        self.menu.add_cascade(label="배경색", menu=colors)
        u = self.unit
        c = self.chip = tk.Canvas(self.root, width=round(96*u), height=round(28*u),
                                  borderwidth=0, highlightthickness=0, cursor="hand2")
        self.chip_dot = c.create_oval(10*u, 10.5*u, 17*u, 17.5*u, fill="#74B9FF", outline="")
        self.chip_title = c.create_text(48*u, 14*u, text="다음 수업", fill="#F4F4F5", font=("Malgun Gothic", -round(12*u), "bold"))
        self.chip_arrow = c.create_line(86*u, 10*u, 82*u, 14*u, 86*u, 18*u, fill="#BDC3CE",
                      width=round(1.5*u), joinstyle="round", capstyle="round")
        self.draggable(c, lambda e: self.toggle_fold())
        c.bind("<Enter>", lambda e: self.paint_chip(True))
        c.bind("<Leave>", lambda e: self.paint_chip(False))
        self.change_background(False)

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
            for item in self.expanded:
                item.grid_remove()
            self.chip.grid(row=0, column=0)
            x = self.state.get("chip_x", x+w-round(96*self.unit))
            y = self.state.get("chip_y", y+(h-round(28*self.unit))//2)
        else:
            self.clear_chip_layer()
            self.chip.grid_remove()
            for item in self.expanded:
                item.grid()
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
            text = "다음 수업"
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

    def move_to(self, x, y):
        self.want_pos = (x, y)
        self.root.geometry("+%d+%d" % (x, y))

    def draggable(self, w, action=None):
        w.bind("<ButtonPress-1>", lambda e: self.drag_start(e, action))
        w.bind("<B1-Motion>", self.drag_move)
        w.bind("<ButtonRelease-1>", self.drag_end)
        w.bind("<Button-3>", self.popup_menu)

    def popup_menu(self, e):
        self.menu.tk_popup(e.x_root, e.y_root)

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
        pass
    return x, y



def extend(host):
    global STATE, write_json, THEMES
    env = host.__init__.__globals__
    STATE, write_json = env["STATE"], env["write_json"]
    colors = dict(env["THEMES"])
    colors["기본"] = "#202024"
    colors.update({"남색":"#182D49", "청록":"#103C3A", "자두색":"#412540",
                   "갈색":"#402C24", "로즈":"#762D50", "핑크":"#FFD3E5"})
    THEMES = env["THEMES"] = list(colors.items())
    class Lesson(LessonUI, host):
        _failed_at = None
        _legacy_ui = env.get("VERSION")=="1.4"
        _search_adapter = staticmethod(env["run_engine"]) if env.get("VERSION")=="1.4" and "run_engine" in env else None
    return Lesson
