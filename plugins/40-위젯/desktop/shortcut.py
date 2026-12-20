"""Updatable presentation controls. Host data and account code stay local."""
from types import FunctionType

class Controls:
    def readable(self, color):
        # Preserve the shortcut hue, with extra contrast for small text.
        def luminance(rgb):
            values = [v/255 for v in rgb]
            return sum(k*(v/12.92 if v<=0.04045 else ((v+0.055)/1.055)**2.4)
                       for v,k in zip(values,(0.2126,0.7152,0.0722)))
        bg = luminance([v//257 for v in self.root.winfo_rgb(self.bar_bg)])
        rgb = [v//257 for v in self.root.winfo_rgb(color)]
        target = (22,18,40) if bg>0.18 else (255,255,255)
        for step in range(21):
            sample = [round(v+(end-v)*step/20) for v,end in zip(rgb,target)]
            fg = luminance(sample)
            if (max(bg,fg)+0.05)/(min(bg,fg)+0.05)>=6:
                break
        return "#%02x%02x%02x" % tuple(sample)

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

def extend(host):
    env = host.__init__.__globals__
    controls = {key: FunctionType(fn.__code__, env, key, fn.__defaults__)
                for key, fn in vars(Controls).items() if not key.startswith("_")}
    return type("DesktopWidget", (host,), controls)
