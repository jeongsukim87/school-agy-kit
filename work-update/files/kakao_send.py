# -*- coding: utf-8 -*-
"""PC 카카오톡 대화방에 선생님이 확인한 글을 한 번 보낸다.

  python kakao_send.py 방등록 --방 "0-0반 단톡방"
  python kakao_send.py 준비   --방 "0-0반 단톡방" --파일 글.txt     ← 보내지 않는다. 확인코드가 나온다
  python kakao_send.py 보내기 --방 "0-0반 단톡방" --파일 글.txt --확인코드 1a2b3c4d

지키는 것
- 등록한 방에만, 이름이 완전히 같을 때만 보낸다. 같은 이름이 둘이거나 확실하지 않으면 멈춘다.
- 확인코드는 방 · 참여자 수 · 글로 만든다. 확인 뒤에 하나라도 바뀌면 보내지 않는다.
- [전송]은 한 번만 누른다. 결과를 모르면 다시 누르지 않고 알린다.
- 대화 내용과 다른 방 이름은 화면에 찍지 않는다.
카카오톡 운영정책에 따라 계정 이용이 제한될 수 있다. 본인 계정으로, 한 건씩만 쓴다.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

STATE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "neis-automation" / "kakao_send.json"
SELF = "나와의 채팅"
MAX_LEN = 2000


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
        open_from_list(room)
        for _ in range(10):
            time.sleep(0.4)
            got = open_rooms(room)
            if got:
                break
    if not got:
        raise Stop("그 방을 확인하지 못했습니다. 카카오톡에서 방을 직접 열어 두고 다시 해 주세요.")
    if len(got) > 1:
        raise Stop("같은 이름의 방이 두 개 이상 열려 있어 멈췄습니다.")
    return got[0]


def open_from_list(room):
    main = [h for h, t in kakao_windows() if t == "카카오톡"]
    if len(main) != 1:
        raise Stop("PC 카카오톡 창을 찾지 못했습니다. 카카오톡을 열고 로그인해 주세요.")
    if room == SELF:
        raise Stop("«나와의 채팅» 방을 먼저 열어 주세요.")
    w = wrap(main[0])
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
    hit[0].iface_invoke.Invoke()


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


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    p = argparse.ArgumentParser(description="PC 카카오톡에 확인한 글 한 번 보내기")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in (("방등록", cmd_room), ("준비", cmd_ready), ("보내기", cmd_send)):
        q = sub.add_parser(name)
        q.add_argument("--방", dest="room", required=True)
        if fn is not cmd_room:
            q.add_argument("--파일", dest="file", required=True)
        if fn is cmd_send:
            q.add_argument("--확인코드", dest="code", required=True)
        q.set_defaults(fn=fn)
    a = p.parse_args(argv)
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
