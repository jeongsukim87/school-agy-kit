"""Updatable presentation controls. Host data and account code stay local."""
from types import FunctionType

class Controls:
    def draw(self):
        global DIM, GRAY, BLUE, RED
        if hasattr(self,"bar_bg"):
            light = int(self.bar_bg[1:3],16)>160
            DIM, GRAY = ("#504859","#38364B") if light else ("#D0CDDE","#E0E0EF")
            BLUE, RED = ("#164589","#961638") if light else ("#9DD9FF","#FFA5B4")
        return self._draw_calendar()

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

def extend(host):
    env = host.__init__.__globals__
    controls = {key: FunctionType(fn.__code__, env, key, fn.__defaults__)
                for key, fn in vars(Controls).items() if not key.startswith("_")}
    controls["_draw_calendar"] = host.draw
    return type("DesktopWidget", (host,), controls)
