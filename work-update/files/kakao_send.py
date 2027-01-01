# -*- coding: utf-8 -*-
"""PC 카카오톡 대화방에 선생님이 확인한 글 또는 파일 한 개를 한 번 보낸다.

  python kakao_send.py 방등록 --방 "0-0반 단톡방"
  python kakao_send.py 준비   --방 "0-0반 단톡방" --파일 글.txt     ← 보내지 않는다. 확인코드가 나온다
  python kakao_send.py 보내기 --방 "0-0반 단톡방" --파일 글.txt --확인코드 1a2b3c4d
  python kakao_send.py 준비   --방 "0-0반 단톡방" --첨부 "가정 통신문.pdf"
  python kakao_send.py 보내기 --방 "0-0반 단톡방" --첨부 "가정 통신문.pdf" --확인코드 1a2b3c4d

지키는 것
- 등록한 방에만, 이름이 완전히 같을 때만 보낸다. 같은 이름이 둘이거나 확실하지 않으면 멈춘다.
- 확인코드는 방 · 참여자 수 · 글(첨부는 파일 이름과 내용)로 만든다. 바뀌면 보내지 않는다.
- [전송], [열기], [1개 전송]은 각각 한 번만 누른다. 결과를 모르면 다시 누르지 않고 알린다.
- 대화 내용과 다른 방 이름은 화면에 찍지 않는다.
카카오톡 운영정책에 따라 계정 이용이 제한될 수 있다. 본인 계정으로, 한 건씩만 쓴다.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

STATE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "neis-automation" / "kakao_send.json"
SELF = "나와의 채팅"
MAX_LEN = 2000
MAX_FILE = 300 * 1024 * 1024
# 2026-12-30 PC 카카오톡 «나와의 채팅» 에서 확인한 이름. 메뉴가 먼저 뜨면 menu를 "파일"로 바꾼다.
ATTACH = {"name": "파일 전송", "automation_id": "", "menu": ""}


class Stop(Exception):
    """보내지 않고 멈춘 이유."""


def load():
    try:
        d = json.loads(STATE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        d = {}
    except ValueError:
        raise Stop("보낸 기록 파일이 깨져 있어 멈췄습니다: kakao_send.json")
    d.setdefault("rooms", [])
    d.setdefault("sent", {})
    return d


def save(d):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, STATE)


def read_text(path):
    t = Path(path).read_text(encoding="utf-8-sig").replace("\r\n", "\n").strip()
    if not t:
        raise Stop("보낼 글이 비어 있습니다.")
    if len(t) > MAX_LEN:
        raise Stop(f"글이 {len(t)}자입니다. {MAX_LEN}자 안으로 줄여 주세요.")
    return t


def code_of(room, text, n=0):
    return hashlib.sha256((room + "\0" + text + "\0" + str(n)).encode("utf-8")).hexdigest()[:8]


def attachment(path):
    """입력한 이름과 실제 파일 이름을 모두 검사한다."""
    try:
        p = Path(path).resolve(strict=True)
        for name in (Path(path).name.lower(), p.name.lower()):
            if (":" in name or name in ("teacher_config.json", "oauth_client.json")
                    or name.endswith((".env", ".pfx", ".p12", ".key", ".pem"))
                    or name.startswith(("signcert", "signpri"))
                    or any(s in name for s in ("token", "credential", "secret"))):
                raise Stop("민감한 정보가 있을 수 있는 파일이라 멈췄습니다.")
        if not p.is_file():
            raise Stop("첨부할 보통 파일을 찾지 못했습니다.")
        size = p.stat().st_size
        if not 0 < size <= MAX_FILE:
            raise Stop("첨부 파일은 0바이트보다 크고 300MB 이하여야 합니다.")
        sha = hashlib.sha256()
        with p.open("rb") as f:
            for block in iter(lambda: f.read(1024 * 1024), b""):
                sha.update(block)
            if f.tell() != size:
                raise Stop("읽는 동안 파일 크기가 바뀌었습니다.")
        return p, size, sha.hexdigest()
    except (OSError, RuntimeError):
        raise Stop("첨부 파일을 찾거나 읽을 수 없습니다.")


def file_code(room, p, digest, n=0):
    return code_of("\0첨부\0" + room, p.name + "\0" + digest, n)


# ---- 카카오톡 창 ----------------------------------------------------------
def kakao_windows():
    import win32api
    import win32con
    import win32gui
    import win32process
    out = []

    def visit(h, _):
        if not win32gui.IsWindowVisible(h) or not win32gui.GetClassName(h).startswith("Qt"):
            return
        try:
            p = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION, False,
                                     win32process.GetWindowThreadProcessId(h)[1])
            exe = os.path.basename(win32process.GetModuleFileNameEx(p, 0)).lower()
        except Exception:
            return
        if exe.startswith("kakaotalk"):
            out.append((h, win32gui.GetWindowText(h)))
    win32gui.EnumWindows(visit, None)
    return out


def wrap(h):
    from pywinauto import Desktop
    return Desktop(backend="uia").window(handle=h).wrapper_object()


def found(win, kind, test):
    out = []
    for e in win.descendants(control_type=kind):
        i = e.element_info
        if test(i.name or "", i.automation_id or ""):
            out.append(e)
    return out


def is_room(win, title, room):
    """창 제목 · 방 위쪽 이름 · 방 프로필 단추가 모두 맞아야 한다."""
    mine = len(found(win, "Button", lambda n, a: n == f"{SELF}, 채팅방 프로필")) == 1
    if room == SELF:
        return mine
    return (not mine and title == room
            and len(found(win, "Button", lambda n, a: n == "채팅방 프로필" or n == f"{room}, 채팅방 프로필")) == 1
            and len(found(win, "Text", lambda n, a: n == room and "CommonChatItemDelegate" not in a)) >= 1)


def people(win, room):
    """참여자 수. 읽지 못하면 멈춘다."""
    if room == SELF:
        return 1
    got = [re.fullmatch(r"참여자 ([\d,]+)명 정보", e.element_info.name or "") for e in found(win, "Button", lambda n, a: n.startswith("참여자 "))]
    got = [m for m in got if m]
    if len(got) != 1:
        raise Stop("참여자 수를 읽지 못해 멈췄습니다. 카카오톡 화면이 바뀌었을 수 있습니다.")
    return int(got[0].group(1).replace(",", ""))


def open_rooms(room):
    out = []
    for h, title in kakao_windows():
        if title == "카카오톡" or (room != SELF and title != room):
            continue
        w = wrap(h)
        if is_room(w, title, room):
            out.append((h, w))
    return out


def find_room(room):
    got = open_rooms(room)
    if not got:
        for _ in range(3):                         # 첫 두 번 누르기를 카카오톡이 놓칠 때가 있다
            open_from_list(room)
            for _ in range(8):
                time.sleep(0.4)
                got = open_rooms(room)
                if got:
                    break
            if got:
                break
    if not got:
        raise Stop("그 방을 확인하지 못했습니다. 카카오톡에서 방을 직접 열어 두고 다시 해 주세요.")
    if len(got) > 1:
        raise Stop("같은 이름의 방이 두 개 이상 열려 있어 멈췄습니다.")
    return got[0]


def double_click(row, mark):
    """줄을 두 번 눌러 방을 연다. 한 번 누르기(Invoke)는 고르기만 한다(2026-12-31 확인).
    누를 자리에 정말 그 줄(자동화 이름에 mark)이 있을 때만 누른다."""
    import win32api
    import win32con
    from pywinauto import Desktop
    row.iface_invoke.Invoke()                      # 먼저 고른다
    time.sleep(0.5)
    r = row.rectangle()
    p = r.mid_point()
    win32api.SetCursorPos((p.x - 6, p.y))          # 먼저 옮겨 두고, 누르기 바로 앞에서 그 자리를 확인한다
    time.sleep(0.15)
    win32api.SetCursorPos((p.x, p.y))
    time.sleep(0.2)
    e = Desktop(backend="uia").from_point(p.x, p.y)
    while e is not None:
        if mark in (e.element_info.automation_id or ""):
            if e.rectangle() == r and e.element_info.name == row.element_info.name:
                # pywinauto double_click 은 너무 빨라 카카오톡이 절반쯤 놓쳤다. 천천히 누른다.
                for _ in range(2):
                    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0)
                    time.sleep(0.04)
                    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0)
                    time.sleep(0.09)
                return
            break
        e = e.parent()
    raise Stop("컴퓨터가 잠겨 있거나 다른 창이 방을 가려 누르지 않았습니다. 잠금을 풀고 카카오톡 앞의 창을 치운 뒤 다시 해 주세요.")


def open_self(w):
    """친구 탭 맨 위의 «나» 줄을 두 번 눌러 «나와의 채팅» 을 연다."""
    tab = found(w, "TabItem", lambda n, a: "TabMenuButton" in a and n.startswith("친구"))
    if len(tab) != 1:
        raise Stop("카카오톡 화면 모양이 달라 친구 목록을 찾지 못했습니다.")
    tab[0].iface_selection_item.Select()
    time.sleep(1)
    me = found(w, "ListItem", lambda n, a: "ContactMeDelegate" in a)
    if len(me) != 1:
        raise Stop("친구 목록에서 내 이름 줄을 찾지 못했습니다. 친구 목록을 맨 위로 올리고 다시 해 주세요.")
    double_click(me[0], "ContactMeDelegate")


def open_from_list(room):
    main = [h for h, t in kakao_windows() if t == "카카오톡"]
    if len(main) != 1:
        raise Stop("PC 카카오톡 창을 찾지 못했습니다. 카카오톡을 열고 로그인해 주세요.")
    w = wrap(main[0])
    w.set_focus()
    time.sleep(0.4)
    if room == SELF:
        open_self(w)
        return
    tab = found(w, "TabItem", lambda n, a: "TabMenuButton" in a and n.startswith("채팅"))
    if len(tab) != 1:
        raise Stop("카카오톡 화면 모양이 달라 채팅 목록을 찾지 못했습니다.")
    tab[0].iface_selection_item.Select()
    time.sleep(0.8)
    hit = found(w, "ListItem", lambda n, a: "ChatRoomItemDelegate" in a and (n == room or n.startswith(room + ",")))
    if not hit:
        raise Stop("채팅 목록에 보이는 방 중에 그 이름이 없습니다. 방을 직접 열어 두고 다시 해 주세요.")
    if len(hit) > 1:
        raise Stop("이름이 같거나 비슷한 방이 둘 이상이라 멈췄습니다. 보낼 방을 직접 열어 주세요.")
    double_click(hit[0], "ChatRoomItemDelegate")


def input_box(w):
    b = found(w, "Edit", lambda n, a: "TextObjectTextArea" in a)
    if len(b) != 1:
        raise Stop("입력칸을 찾지 못했습니다. 카카오톡 화면이 바뀌었을 수 있습니다.")
    return b[0]


def value(w):
    return (input_box(w).iface_value.CurrentValue or "").replace("\r\n", "\n").replace("\r", "\n").replace("\u2029", "\n")


def flat(s):
    return "".join(s.split())


def count(w, text):
    k = flat(text)[:60]
    return len(found(w, "Text", lambda n, a: "CommonChatItemDelegate" in a and k in flat(n)))


def fill(w, text):
    if value(w).strip():
        raise Stop("입력칸에 쓰던 글이 있어 멈췄습니다. 비운 뒤 다시 해 주세요.")
    input_box(w).iface_value.SetValue(text)
    time.sleep(0.5)
    if value(w) != text:
        input_box(w).iface_value.SetValue("")
        raise Stop("입력칸의 글이 확인한 글과 달라 지우고 멈췄습니다.")


# ---- 첨부와 윈도우 파일 창 --------------------------------------------------
def attach_button(w):
    name, aid = ATTACH["name"], ATTACH["automation_id"]
    hit = found(w, "Button", lambda n, a: (name or aid)
                and (not name or n == name) and (not aid or a == aid))
    if len(hit) != 1 or not hit[0].is_enabled() or not hit[0].is_visible():
        raise Stop("사용할 수 있는 첨부 단추를 하나로 확인하지 못했습니다.")
    return hit[0], ATTACH["menu"]


def invoke_async(button, errors):
    """파일 창이 닫힐 때까지 Invoke가 기다릴 수 있다."""
    def run():
        try:
            import pythoncom
            pythoncom.CoInitializeEx(pythoncom.COINIT_MULTITHREADED)
            try:
                button.iface_invoke.Invoke()
            finally:
                pythoncom.CoUninitialize()
        except Exception as e:
            errors.append(e)
    threading.Thread(target=run, daemon=True).start()


def dialogs(pid):
    import win32gui
    import win32process
    out = set()

    def visit(h, _):
        if (win32gui.GetClassName(h) == "#32770"
                and win32process.GetWindowThreadProcessId(h)[1] == pid):
            out.add(h)
    win32gui.EnumWindows(visit, None)
    return out


def wait_dialog(h, w, button, menu, pid, old, errors):
    import win32con
    import win32gui
    until = time.monotonic() + 8
    invoke_async(button, errors)
    while time.monotonic() < until:
        new = dialogs(pid) - old
        if len(new) > 1:
            raise Stop("새 파일 창이 둘 이상입니다. 직접 확인해 주세요.")
        if new:
            dlg = next(iter(new))
            if win32gui.IsWindowVisible(dlg):
                if menu or win32gui.GetWindow(dlg, win32con.GW_OWNER) not in (0, h):
                    raise Stop("이 방에서 연 파일 창인지 불분명합니다. 직접 확인해 주세요.")
                return dlg
        elif errors:
            raise errors[0]
        elif menu:
            hit = found(w, "MenuItem", lambda n, a: n == menu)
            if hit:
                if len(hit) != 1 or not hit[0].is_visible() or not hit[0].is_enabled():
                    raise Stop("파일 메뉴를 하나로 확인하지 못했습니다.")
                invoke_async(hit[0], errors)
                menu = ""
        time.sleep(min(0.1, max(0, until - time.monotonic())))
    raise Stop("8초 안에 새 파일 창을 확인하지 못했습니다. 직접 확인해 주세요.")


def child_windows(parent, test):
    import win32gui
    out = []

    def visit(h, _):
        if test(h, win32gui.GetClassName(h)):
            out.append(h)
    win32gui.EnumChildWindows(parent, visit, None)
    return out


def filename_combo(dlg, timeout=0):
    import win32gui
    until = time.monotonic() + timeout
    while True:
        combos = child_windows(dlg, lambda h, cls: cls in ("ComboBox", "ComboBoxEx32")
                               and win32gui.GetDlgCtrlID(h) == 1148)
        outer = [h for h in combos if win32gui.GetParent(h) not in combos]
        if len(outer) == 1:
            return outer[0]
        left = until - time.monotonic()
        if combos or left <= 0:
            raise Stop("파일 창인지 확인하지 못했습니다. 직접 확인해 주세요.")
        time.sleep(min(0.1, left))


def filename_edit(combo):
    import win32gui
    edits = child_windows(combo, lambda h, cls: cls == "Edit")
    if len(edits) != 1 or not win32gui.IsWindowVisible(edits[0]) or not win32gui.IsWindowEnabled(edits[0]):
        raise Stop("파일 이름 칸을 확인하지 못했습니다.")
    return edits[0]


def check_path(edit, path):
    # 다른 프로세스의 Edit는 GetWindowText 대신 WM_GETTEXT로 읽는다.
    import ctypes
    import win32con
    import win32gui
    buf = ctypes.create_unicode_buffer(len(path.encode("utf-16-le")) // 2 + 2)
    win32gui.SendMessage(edit, win32con.WM_GETTEXT, len(buf), ctypes.addressof(buf))
    if buf.value != path:
        raise Stop("파일 창에서 다시 읽은 경로가 달라 멈췄습니다.")


def dialog_button(dlg, number):
    import win32gui
    b = win32gui.GetDlgItem(dlg, number)
    if (not b or win32gui.GetClassName(b) != "Button"
            or not win32gui.IsWindowVisible(b) or not win32gui.IsWindowEnabled(b)):
        raise Stop("파일 창의 단추를 확인하지 못했습니다.")
    return b


def cancel_dialog(dlg, pid):
    import win32con
    import win32gui
    if dlg not in dialogs(pid):
        return
    win32gui.PostMessage(dialog_button(dlg, 2), win32con.BM_CLICK, 0, 0)
    for _ in range(20):
        time.sleep(0.1)
        if dlg not in dialogs(pid):
            return
    raise Stop("[취소] 후 파일 창이 닫혔는지 확인하지 못했습니다. 직접 확인해 주세요.")


# ---- 명령 ------------------------------------------------------------------
def check(args):
    room, text, d = args.room.strip(), read_text(args.file), load()
    if room != SELF and room not in d["rooms"]:
        raise Stop("등록하지 않은 방입니다. 선생님께 방 이름을 확인받고 먼저 방등록을 하세요.")
    code = code_of(room, text)
    if code in d["sent"]:
        raise Stop(f"같은 방에 같은 글을 이미 보냈습니다({d['sent'][code]}). 카카오톡에서 직접 확인해 주세요.")
    return room, text, d, code


def cmd_room(args):
    room = args.room.strip()
    if not room:
        raise Stop("방 이름이 비어 있습니다.")
    d = load()
    if room not in d["rooms"]:
        d["rooms"].append(room)
        save(d)
    print("방을 등록했습니다.")


def cmd_ready(args):
    room, text, _, _ = check(args)
    _, w = find_room(room)
    n = people(w, room)
    fill(w, text)
    input_box(w).iface_value.SetValue("")
    print("방 확인됨 · 입력칸 시험 통과 · 아직 보내지 않았습니다.")
    print(f"참여자 {n}명 · 글자 수 {len(text)} · 확인코드 {code_of(room, text, n)}")


def cmd_send(args):
    room, text, d, code = check(args)
    h, w = find_room(room)
    if args.code != code_of(room, text, people(w, room)):
        raise Stop("확인받은 글이나 방과 다릅니다. 준비부터 다시 하고 선생님께 보여 드리세요.")
    before = count(w, text)
    fill(w, text)
    import win32gui
    btn = found(w, "Button", lambda n, a: n == "전송")
    if len(btn) != 1 or not btn[0].is_enabled() or not is_room(w, win32gui.GetWindowText(h), room):
        input_box(w).iface_value.SetValue("")
        raise Stop("보내기 직전에 방이나 [전송] 단추를 확인하지 못해 지우고 멈췄습니다.")
    d["sent"][code] = time.strftime("%Y-%m-%d %H:%M")   # 누르기 전에 적는다 — 결과를 몰라도 두 번 보내지 않게
    save(d)
    btn[0].iface_invoke.Invoke()
    for _ in range(12):
        time.sleep(0.5)
        if count(w, text) > before and not value(w).strip():
            print("보냈습니다. 대화방에 올라온 것을 확인했습니다.")
            return
    raise Stop("[전송]을 눌렀지만 올라온 것을 확인하지 못했습니다. 다시 보내지 말고 카카오톡에서 직접 확인해 주세요.")


def file_state(room, key):
    d = load()
    if room != SELF and room not in d["rooms"]:
        raise Stop("등록하지 않은 방입니다. 선생님께 방 이름을 확인받고 먼저 방등록을 하세요.")
    if key in d["sent"]:
        raise Stop(f"같은 방에 같은 파일을 이미 보냈습니다({d['sent'][key]}). 카카오톡에서 직접 확인해 주세요.")
    return d


def file_count(w, name):
    return len(found(w, "Text", lambda n, a: "CommonChatItemDelegate" in a and name in n))


def modal_room(h, pid, title):
    import win32gui
    import win32process
    return (win32gui.IsWindow(h) and win32process.GetWindowThreadProcessId(h)[1] == pid
            and win32gui.GetWindowText(h) == title and not win32gui.IsWindowEnabled(h))


def qt_handles():
    return {h for h, _ in kakao_windows()}


def own_windows(h, old_qt):
    """이 방이 새로 띄운 창만. 다른 방 알림처럼 상관없는 카카오톡 창은 빼고 본다"""
    import win32con
    import win32gui
    return {c for c in qt_handles() - old_qt
            if win32gui.IsWindow(c) and win32gui.GetWindow(c, win32con.GW_OWNER) == h}


def wait_confirmation(h, pid, old_qt):
    import win32con
    import win32gui
    import win32process
    until = time.monotonic() + 15
    while time.monotonic() < until:
        hit = [c for c, t in kakao_windows() if c not in old_qt and t == "파일 전송"
               and win32gui.GetWindow(c, win32con.GW_OWNER) == h
               and win32process.GetWindowThreadProcessId(c)[1] == pid]
        if len(hit) == 1:
            return hit[0]
        if hit:
            raise Stop("새 파일 전송 창이 둘 이상입니다.")
        time.sleep(min(0.1, max(0, until - time.monotonic())))
    raise Stop("15초 안에 이 방의 파일 전송 창을 확인하지 못했습니다.")


def close_confirmation(c):
    try:
        close = found(wrap(c), "Button", lambda n, a: n == "닫기")
        if len(close) == 1:
            invoke_async(close[0], [])
            for _ in range(20):
                time.sleep(0.1)
                if c not in qt_handles():
                    return "파일 전송 창을 닫았습니다."
    except Exception:
        pass
    return "파일 전송 창이 닫혔는지 확인하지 못했습니다. 직접 봐 주세요."


def wait_file(h, w, room, name, before, pid, old, old_qt, confirm):
    import win32gui
    until = time.monotonic() + 60
    while time.monotonic() < until:
        time.sleep(min(0.5, max(0, until - time.monotonic())))
        new = own_windows(h, old_qt)
        if dialogs(pid) - old or new - {confirm}:
            return False
        if not new and is_room(w, win32gui.GetWindowText(h), room) and file_count(w, name) > before:
            return True
    return False


def fill_path(dlg, combo, path):
    import win32con
    import win32gui
    dialog_button(dlg, 2)
    edit = filename_edit(combo)
    if not win32gui.SendMessage(edit, win32con.WM_SETTEXT, 0, path):
        raise Stop("파일 경로를 넣지 못했습니다.")
    check_path(edit, path)
    return edit


def cmd_attach(args):
    room = args.room.strip()
    info = attachment(args.attach)
    p, size, digest = info
    key = file_code(room, p, digest)
    file_state(room, key)
    h, w = find_room(room)
    n = people(w, room)
    button, menu = attach_button(w)
    if value(w).strip():
        raise Stop("입력칸에 쓰던 글이 있어 멈췄습니다. 비운 뒤 다시 해 주세요.")
    code = file_code(room, p, digest, n)
    if args.cmd == "준비":
        print("방 확인됨 · 첨부 단추와 입력칸 확인 통과 · 아직 보내지 않았습니다.")
        print(f"참여자 {n}명 · 파일 이름 {p.name} · 크기 {size}바이트 · 확인코드 {code}")
        return
    if args.code != code:
        raise Stop("확인받은 파일이나 방, 참여자 수와 다릅니다. 준비부터 다시 해 주세요.")

    import win32con
    import win32gui
    import win32process
    pid = win32process.GetWindowThreadProcessId(h)[1]
    old = dialogs(pid)
    errors = []
    title = win32gui.GetWindowText(h)
    if not is_room(w, title, room) or people(w, room) != n or value(w).strip():
        raise Stop("첨부 직전에 방이나 참여자 수, 입력칸을 확인하지 못했습니다.")
    before = file_count(w, p.name)
    dlg = wait_dialog(h, w, button, menu, pid, old, errors)
    combo = filename_combo(dlg, 3)  # 다른 종류의 창에서는 [취소]도 누르지 않는다.
    try:
        if errors:
            raise errors[0]
        if not modal_room(h, pid, title):
            raise Stop("파일 창을 연 방을 확인하지 못했습니다.")
        edit = fill_path(dlg, combo, str(p))
        if attachment(args.attach) != info:
            raise Stop("첨부 파일이 바뀌었습니다. 준비부터 다시 해 주세요.")
        file_state(room, key)
        if dialogs(pid) - old != {dlg} or filename_combo(dlg) != combo or filename_edit(combo) != edit:
            raise Stop("파일 창이 바뀌었습니다. 직접 확인해 주세요.")
        check_path(edit, str(p))
        ok = dialog_button(dlg, 1)
        if not modal_room(h, pid, title):
            raise Stop("[열기] 직전에 방을 확인하지 못했습니다.")
        if errors:
            raise errors[0]
        old_qt = qt_handles()
    except Exception:
        cancel_dialog(dlg, pid)
        raise

    confirm = None
    try:
        win32gui.PostMessage(ok, win32con.BM_CLICK, 0, 0)
        confirm = wait_confirmation(h, pid, old_qt)
        cw = wrap(confirm)
        items = cw.descendants(control_type="ListItem")
        if len(items) != 1 or not (items[0].element_info.name or "").startswith(p.name + ", "):
            raise Stop("보낼 파일 개수나 이름이 다릅니다.")
        send = found(cw, "Button", lambda n, a: n == "1개 전송")
        if len(send) != 1 or not send[0].is_enabled():
            raise Stop("[1개 전송] 단추를 확인하지 못했습니다.")
        d = file_state(room, key)
        if (errors or dialogs(pid) - old or own_windows(h, old_qt) != {confirm}
                or not modal_room(h, pid, title)):
            raise Stop("전송 직전에 방이나 파일 전송 창을 확인하지 못했습니다.")
        d["sent"][key] = time.strftime("%Y-%m-%d %H:%M")
        save(d)
    except Exception as e:
        detail = str(e) if isinstance(e, Stop) else type(e).__name__
        action = "직접 봐 주세요."
        if confirm is not None:
            action = close_confirmation(confirm)
        elif dlg in dialogs(pid):   # [열기]가 먹지 않아 파일 창이 그대로 남았다
            try:
                cancel_dialog(dlg, pid)
                action = "파일 창을 닫았습니다."
            except Exception:
                action = "파일 창이 닫혔는지 확인하지 못했습니다. 직접 봐 주세요."
        raise Stop(f"보내지 않았습니다. {detail} {action}")

    # 이 시점부터는 결과가 불분명해도 기록을 남기고 더 누르지 않는다.
    reason = "[1개 전송] 후 결과를 확인하지 못했습니다."
    try:
        invoke_async(send[0], errors)
        if wait_file(h, w, room, p.name, before, pid, old, old_qt, confirm):
            print("보냈습니다. 대화방에 파일이 올라온 것을 확인했습니다.")
            return
    except Exception as e:
        reason += " " + type(e).__name__
    raise Stop(reason + " 다시 보내지 말고 직접 봐 주세요.")


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    p = argparse.ArgumentParser(description="PC 카카오톡에 확인한 글 또는 파일 한 개 보내기")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in (("방등록", cmd_room), ("준비", cmd_ready), ("보내기", cmd_send)):
        q = sub.add_parser(name)
        q.add_argument("--방", dest="room", required=True)
        if fn is not cmd_room:
            choice = q.add_mutually_exclusive_group(required=True)
            choice.add_argument("--파일", dest="file")
            choice.add_argument("--첨부", dest="attach", action="append")
        if fn is cmd_send:
            q.add_argument("--확인코드", dest="code", required=True)
        q.set_defaults(fn=fn)
    a = p.parse_args(argv)
    if getattr(a, "attach", None):
        if len(a.attach) != 1:
            p.error("첨부 파일은 한 개만 지정해 주세요.")
        a.attach = a.attach[0]
        a.fn = cmd_attach
    try:
        a.fn(a)
        return 0
    except Stop as e:
        print("멈춤:", e)
        return 2
    except Exception as e:
        print("멈춤: 예상하지 못한 문제입니다.", type(e).__name__, "— 다시 보내지 말고 카카오톡을 먼저 확인해 주세요.")
        return 3


if __name__ == "__main__":
    sys.exit(main())
