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


def attach(ui, base, kind):
    class Managed(ui):
        def __init__(self):
            super().__init__()
            self._checking = False
            menu = self.m if kind == "shortcut" else self.menu
            pos = menu.index("end")
            menu.insert_command(pos, label="업데이트 확인", command=lambda: self.check_release(True))
            self.root.after(3500, self.periodic_release)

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
