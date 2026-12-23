"""구글 시트에 기록이 남는 수업용 웹앱을 만들고, 배포하고, 확인한다. (Node·clasp 없이 구글 API 로)

  webapp.py new      --dir <폴더> --title <제목>   기본 파일을 놓는다 (구글에는 아무것도 안 함)
  webapp.py publish  --dir <폴더> --go             시트·웹앱을 만들고 공개한 뒤 확인까지. 두 번째부터는 같은 주소에 다시 올린다
  webapp.py check    --dir <폴더>                  학생 화면·시트·교사 화면만 확인
  webapp.py password --dir <폴더> [--change]       교사 비밀번호를 새 창에 보여 준다 / 바꾼다

비밀번호는 Windows 자격 증명 관리자에만 두고, 웹앱에는 되돌릴 수 없는 값(해시)만 넣는다. 화면에 출력하지 않는다.
"""
import argparse
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATE = ".webapp.json"
SERVICE = "school-webapp"
FILES = {"Base": "SERVER_JS", "App": "SERVER_JS", "Index": "HTML", "Admin": "HTML"}
SCOPES = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive.file",
          "https://www.googleapis.com/auth/script.projects", "https://www.googleapis.com/auth/script.deployments"]
MANIFEST = {"timeZone": "Asia/Seoul", "runtimeVersion": "V8", "exceptionLogging": "STACKDRIVER",
            # 이 웹앱이 붙어 있는 시트 하나에만 닿는 가장 좁은 권한
            "oauthScopes": ["https://www.googleapis.com/auth/spreadsheets.currentonly"],
            "webapp": {"executeAs": "USER_DEPLOYING", "access": "ANYONE_ANONYMOUS"}}
PRIVATE = re.compile(r"01[016789][-. ]?\d{3,4}[-. ]?\d{4}|\d{6}-[1-4]\d{6}|[\w.%+-]+@[\w-]+\.[\w.]+|AIza[\w-]{30}")


class Stop(Exception):
    pass


def say(text):
    print(text, flush=True)


# ---------- 파일 ----------
def source(folder, name):
    path = folder / (name + (".html" if FILES[name] == "HTML" else ".gs"))
    if not path.is_file():
        raise Stop(f"{path.name} 파일이 없습니다. 먼저 new 로 기본 파일을 만드세요.")
    return path.read_text(encoding="utf-8-sig")


def load(folder):
    path = folder / STATE
    if not path.is_file():
        raise Stop("이 폴더에는 만든 웹앱이 없습니다. new 부터 하세요.")
    return json.loads(path.read_text(encoding="utf-8"))


def save(folder, state):
    tmp = folder / (STATE + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, folder / STATE)


def inspect(folder):
    """올리기 전 검사. 값은 보여 주지 않고 파일 이름만 말한다."""
    texts = {name: source(folder, name) for name in FILES}
    if texts["Base"].split() != (HERE / "base" / "Base.gs").read_text(encoding="utf-8").split():
        raise Stop("Base.gs 가 바뀌었습니다. 기능은 App.gs 에 쓰고 Base.gs 는 원래대로 두세요.")
    for name, text in texts.items():
        if PRIVATE.search(text):
            raise Stop(f"{name} 파일에 연락처·이메일·열쇠처럼 보이는 값이 있어 멈췄습니다.")
    for need in ('id="adminPassword"', 'id="adminLogin"', 'id="adminPanel"'):
        if need not in texts["Admin"]:
            raise Stop(f"Admin.html 에 {need} 가 없습니다.")
    if re.search(r"\bADMIN_(HASH|SALT)\b|\bopenById\b|\bopenByUrl\b", texts["App"]):
        raise Stop("App.gs 에서 비밀번호 값이나 다른 시트를 다루고 있어 멈췄습니다.")
    return texts


# ---------- 비밀번호 ----------
def account(state):
    return state["key"]


def new_password():
    letters = "abcdefghjkmnpqrstuvwxyz23456789"  # 헷갈리는 글자(0 o 1 l i) 제외
    return "-".join("".join(secrets.choice(letters) for _ in range(4)) for _ in range(3))


def config_source(state, password):
    salt = secrets.token_hex(16)
    digest = hashlib.sha256((salt + password).encode("utf-8")).hexdigest()
    return (f"var APP_TITLE = {json.dumps(state['title'], ensure_ascii=False)};\n"
            f"var ADMIN_SALT = '{salt}';\nvar ADMIN_HASH = '{digest}';\n")


def get_password(state):
    import keyring
    return keyring.get_password(SERVICE, account(state))


def show_password(folder):
    """대화에 남지 않게 따로 뜨는 창에만 보여 준다."""
    exe = Path(sys.executable).with_name("pythonw.exe")
    subprocess.Popen([str(exe if exe.exists() else sys.executable), "-X", "utf8", str(Path(__file__).resolve()),
                      "_window", "--dir", str(folder)], creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))


def window(folder):
    import tkinter as tk
    state = load(folder)
    root = tk.Tk()
    root.title("교사 비밀번호")
    root.attributes("-topmost", True)
    tk.Label(root, text=state["title"] + "\n교사 화면 비밀번호", font=("Malgun Gothic", 12)).pack(padx=30, pady=(18, 6))
    box = tk.Entry(root, font=("Consolas", 20), justify="center", width=18)
    box.insert(0, get_password(state) or "저장된 비밀번호 없음")
    box.config(state="readonly")
    box.pack(padx=30)

    def copy():
        root.clipboard_clear()
        root.clipboard_append(box.get())
        button.config(text="복사했습니다")
    button = tk.Button(root, text="복사", command=copy, font=("Malgun Gothic", 11), width=16)
    button.pack(pady=8)
    tk.Label(root, text="적어 두고 창을 닫으세요. «교사 비밀번호 다시 보여 줘»라고 하면 또 뜹니다.",
             font=("Malgun Gothic", 9)).pack(padx=20, pady=(0, 16))
    root.mainloop()


# ---------- 구글 ----------
def google_folder():
    """안티에 등록된 구글 MCP 가 있는 폴더(열쇠·로그인 파일이 있는 곳)를 찾는다."""
    found = [Path.home() / "agy-mcp" / "google-mcp"]
    config = Path.home() / ".gemini" / "config" / "mcp_config.json"
    try:
        for server in json.loads(config.read_text(encoding="utf-8-sig")).get("mcpServers", {}).values():
            found += [Path(a).parent for a in server.get("args", []) if str(a).lower().endswith("server.py")]
    except (OSError, ValueError, AttributeError):
        pass
    for folder in found:
        if (folder / "credentials.json").is_file():
            return folder
    raise Stop("구글 연결이 아직 없습니다. 2-3장의 구글 MCP 연결을 먼저 해 주세요.")


def credentials():
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    folder = google_folder()
    own = folder / "webapp_token.json"
    for path in (folder / "token.json", own):
        if not path.is_file():
            continue
        try:
            granted = set(json.loads(path.read_text(encoding="utf-8")).get("scopes") or [])
            full = granted | ({"https://www.googleapis.com/auth/drive.file"} if "https://www.googleapis.com/auth/drive" in granted else set())
            if not set(SCOPES) <= full:
                continue
            cred = Credentials.from_authorized_user_file(str(path))
            if not cred.valid:
                cred.refresh(Request())
            return cred
        except (ValueError, RefreshError):
            continue
    from google_auth_oauthlib.flow import InstalledAppFlow
    say("구글 로그인 창을 엽니다. 처음 한 번만 [모두 선택] → [계속] 을 눌러 주세요. 끝나면 저절로 이어집니다.")
    flow = InstalledAppFlow.from_client_secrets_file(str(folder / "credentials.json"), SCOPES)
    cred = flow.run_local_server(port=0, timeout_seconds=300, authorization_prompt_message="",
                                 success_message="연결했습니다. 이 창은 닫으셔도 됩니다.")
    if not cred or not set(SCOPES) <= set(cred.granted_scopes or cred.scopes or []):
        raise Stop("구글 권한이 일부 빠졌습니다. 다시 실행해서 [모두 선택] 을 눌러 주세요.")
    own.write_text(cred.to_json(), encoding="utf-8")
    return cred


def services():
    from googleapiclient.discovery import build
    cred = credentials()
    return build("script", "v1", credentials=cred, cache_discovery=False), build("sheets", "v4", credentials=cred, cache_discovery=False)


def owner_email():
    """계정 고르는 화면에서 내 계정을 찾는 데만 쓴다. 출력하지 않는다."""
    try:
        from googleapiclient.discovery import build
        about = build("drive", "v3", credentials=credentials(), cache_discovery=False).about()
        return about.get(fields="user(emailAddress)").execute()["user"]["emailAddress"]
    except Exception:
        return ""


def api(call):
    from googleapiclient.errors import HttpError
    try:
        return call.execute()
    except HttpError as error:
        if error.resp.status == 403 and "usersettings" in str(error):
            raise Stop("Apps Script API 가 꺼져 있습니다. https://script.google.com/home/usersettings 에서 켠 뒤 다시 실행하세요.")
        raise Stop(f"구글이 요청을 받지 않았습니다 (오류 {error.resp.status}).")


def upload(script, folder, state, texts, config):
    files = [{"name": "appsscript", "type": "JSON", "source": json.dumps(MANIFEST)},
             {"name": "Config", "type": "SERVER_JS", "source": config}]
    files += [{"name": n, "type": FILES[n], "source": t} for n, t in texts.items()]
    api(script.projects().updateContent(scriptId=state["script"], body={"files": files}))
    version = api(script.projects().versions().create(scriptId=state["script"], body={"description": "키트 배포"}))["versionNumber"]
    body = {"versionNumber": version, "manifestFileName": "appsscript", "description": "수업용 웹앱"}
    if state.get("deployment"):
        result = api(script.projects().deployments().update(scriptId=state["script"], deploymentId=state["deployment"],
                                                            body={"deploymentConfig": body}))
    else:
        result = api(script.projects().deployments().create(scriptId=state["script"], body=body))
        state["deployment"] = result["deploymentId"]
    state["url"] = next(e["webApp"]["url"] for e in result["entryPoints"] if e.get("webApp"))
    save(folder, state)


# ---------- 처음 한 번 권한 승인 ----------
def ready(url):
    """로그인 안 한 사람으로 열었을 때 시트까지 닿는지."""
    try:
        with urllib.request.urlopen(url + "?check=1", timeout=20) as answer:
            data = json.loads(answer.read(2000).decode("utf-8"))
        return data.get("kit") == SERVICE and data.get("sheet") is True
    except (OSError, ValueError):
        return False


HOSTS = ("accounts.google.com", "script.google.com")


def next_button(names, title, email="", skip=()):
    """지금 화면에서 누를 단추를 하나 고른다. (names: [(종류, 글자)], skip: 이미 누른 자리)"""
    def pick(kinds, test):
        return next((i for i, (kind, name) in enumerate(names) if i not in skip and kind in kinds and test(name.strip())), None)
    press = ("Button", "Hyperlink")
    go = pick(press, lambda n: title in n and ("이동" in n or n.lower().startswith("go to")))
    if go is not None:
        return go
    if email:
        mine = pick(press + ("ListItem",), lambda n: email.lower() in n.lower() and not n.lower().startswith(("google 계정", "google account")))
        if mine is not None and not any(n.strip().lower() in ("허용", "allow", "계속", "continue") for _, n in names):
            return mine
    for words in (("모두 선택", "select all"), ("허용", "allow"), ("계속", "continue"),
                  ("권한 검토", "review permissions"), ("고급", "advanced")):
        found = pick(press + (("CheckBox",) if words[0] == "모두 선택" else ()), lambda n: n.lower() in words)
        if found is not None:
            return found
    return None


def chrome_command(email):
    """크롬 프로필이 여럿이면 시트 주인 계정의 프로필로 여는 명령. 못 찾으면 None. 계정은 이 컴퓨터 안에서 비교만 한다."""
    if not email:
        return None
    try:
        import winreg
        state = Path(os.environ["LOCALAPPDATA"], "Google", "Chrome", "User Data", "Local State")
        profile = json.loads(state.read_text(encoding="utf-8"))["profile"]
        mine = [d for d, info in profile["info_cache"].items() if (info.get("user_name") or "").lower() == email.lower()]
        if not mine:
            return None
        folder = profile.get("last_used") if profile.get("last_used") in mine else mine[0]
        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                exe = winreg.QueryValue(root, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe").strip('"')
            except OSError:
                continue
            if exe and Path(exe).is_file():
                return [exe, f"--profile-directory={folder}"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def open_page(url, email=""):
    command = chrome_command(email)
    if command:
        try:
            subprocess.Popen(command + [url])
            return
        except OSError:
            pass
    webbrowser.open(url)


def approve(url, title, email="", hosts=HOSTS, opened=None, limit=90, done=None):
    """웹앱 권한 화면의 단추를 대신 누른다. 구글 비밀번호는 치지 않는다."""
    done = done or (lambda: ready(url))
    show = opened or (lambda page: open_page(page, email))
    show(url)
    seen, shown = time.time(), 1
    try:
        from pywinauto import Desktop
    except ImportError:
        return False
    pressed, end, checked = {}, time.time() + limit, 0
    while time.time() < end:
        time.sleep(1.5)
        for win in Desktop(backend="uia").windows(class_name="Chrome_WidgetWin_1", visible_only=True):
            try:
                bar = next((c for c in win.descendants(control_type="Edit")), None)
                address = re.sub(r"^https?://", "", bar.get_value() or "") if bar else ""
                if address.split("/")[0].split("?")[0] not in hosts:
                    continue
                items = [c for c in win.descendants() if c.element_info.control_type in ("Button", "Hyperlink", "CheckBox", "ListItem", "Text")]
                names = [(c.element_info.control_type, c.element_info.name or "") for c in items]
                if not any(title in name for _, name in names) and not any("권한 검토" in n or "review permissions" in n.lower() for _, n in names):
                    continue  # 우리 웹앱 화면이 아니다
                seen = time.time()
                place = address.split("?")[0]
                skip = {i for i, (kind, name) in enumerate(names) if pressed.get((place, name), 0) >= 2
                        or (kind == "CheckBox" and items[i].get_toggle_state() == 1)}
                index = next_button(names, title, email, skip)
                if index is None:
                    continue
                key = (place, names[index][1])
                pressed[key] = pressed.get(key, 0) + 1
                item = items[index]
                if names[index][0] == "CheckBox":
                    if item.get_toggle_state() == 0:
                        item.toggle()
                else:
                    item.invoke()
                break
            except Exception:  # 화면이 바뀌는 중이면 다음에 다시 본다
                continue
        if time.time() - seen > 20 and shown < 3:  # 창이 닫혔거나 다른 탭에 가렸다
            show(url)
            seen, shown = time.time(), shown + 1
        if time.time() - checked > 6:
            checked = time.time()
            if done():
                return True
    return done()


def wait_ready(url, title, email=""):
    for _ in range(3):
        if ready(url):
            return
        time.sleep(2)
    say("처음 한 번 필요한 권한 승인을 대신 누르고 있습니다. 잠깐 마우스를 쉬어 주세요.")
    if approve(url, title, email):
        return
    say("단추를 다 누르지 못했습니다. 아래 주소를 «구글 연결 때 로그인한 계정»의 크롬 창에 붙여 열고 [권한 검토] → 내 계정 → [고급] → 이동 → [허용] 을 눌러 주세요. 누르시면 저절로 이어집니다.")
    say("[권한 검토] 단추가 안 보이면 다른 계정의 창입니다. 크롬 오른쪽 위 동그라미에서 계정을 바꿔 여세요.")
    say(url)
    end = time.time() + 300
    while time.time() < end:
        if ready(url):
            return
        time.sleep(5)
    raise Stop("권한 승인을 확인하지 못했습니다. 같은 명령을 다시 실행하면 이어서 합니다.")


# ---------- 확인 ----------
def frame_with(page, selector, seconds=40):
    end = time.time() + seconds
    while time.time() < end:
        for frame in page.frames:
            try:
                if frame.locator(selector).count():
                    return frame
            except Exception:
                pass
        page.wait_for_timeout(400)
    return None


def try_password(page, url, password):
    page.goto(url + "?page=admin", wait_until="domcontentloaded")
    frame = frame_with(page, "#adminLogin")
    if not frame:
        return None
    frame.fill("#adminPassword", password)
    frame.click("#adminLogin")
    try:
        frame.locator("#adminPanel").wait_for(state="visible", timeout=15000)
        return True
    except Exception:
        return False


def check(folder, state):
    from playwright.sync_api import sync_playwright
    url, rows = state["url"], []
    rows.append(("로그인 없이 시트까지 연결", ready(url)))
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            context = browser.new_context(viewport={"width": 390, "height": 844})  # 기록 없는 새 창 · 휴대폰 크기
            page = context.new_page()
            page.goto(url, wait_until="domcontentloaded")
            frame = frame_with(page, "button, input")
            rows.append(("학생 화면이 로그인 없이 열림", bool(frame)))
            if frame:
                rows.append(("휴대폰에서 옆으로 잘리지 않음", frame.evaluate("document.documentElement.scrollWidth<=innerWidth+1")))
            for label, value, want in (("빈 비밀번호는 막힘", "", False), ("틀린 비밀번호는 막힘", "wrong-" + secrets.token_hex(3), False),
                                       ("교사 비밀번호로 열림", get_password(state) or "", True)):
                rows.append((label, try_password(page, url, value) is want))
        finally:
            browser.close()
    for label, ok in rows:
        say(f"  {'됨   ' if ok else '안 됨'} {label}")
    return all(ok for _, ok in rows)


# ---------- 명령 ----------
def cmd_new(folder, title):
    if not title or len(title) > 60 or re.search(r'[<>"\\\r\n]', title):
        raise Stop("제목은 60자 안에서 따옴표나 꺾쇠 없이 정해 주세요.")
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()):
        raise Stop("폴더가 비어 있지 않습니다. 새 폴더 이름을 쓰세요.")
    for path in (HERE / "base").iterdir():
        (folder / path.name).write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    save(folder, {"title": title, "key": secrets.token_hex(8)})
    say("기본 파일 4개를 만들었습니다: Base.gs(그대로 둠) · App.gs · Index.html · Admin.html")


def cmd_publish(folder, go):
    import keyring
    state, texts = load(folder), inspect(folder)
    first = not state.get("deployment")
    if not go:
        say(f"검사 통과. {'새 시트와 웹앱을 만들어 공개합니다' if first else '같은 주소에 다시 올립니다'}. 실제로 하려면 --go 를 붙이세요.")
        return True
    script, sheets = services()
    if not state.get("sheet"):
        state["sheet"] = api(sheets.spreadsheets().create(body={"properties": {"title": state["title"] + " 기록", "locale": "ko_KR", "timeZone": "Asia/Seoul"}}))["spreadsheetId"]
        save(folder, state)
    if not state.get("script"):
        state["script"] = api(script.projects().create(body={"title": state["title"], "parentId": state["sheet"]}))["scriptId"]
        save(folder, state)
    password = get_password(state)
    if not password:
        password = new_password()
        keyring.set_password(SERVICE, account(state), password)
    upload(script, folder, state, texts, config_source(state, password))
    say("올렸습니다. 이어서 확인합니다.")
    wait_ready(state["url"], state["title"], owner_email())
    ok = check(folder, state)
    say(f"학생용 주소: {state['url']}\n교사 화면: {state['url']}?page=admin\n기록 시트: https://docs.google.com/spreadsheets/d/{state['sheet']}/edit")
    if first:
        show_password(folder)
        say("교사 비밀번호는 따로 뜬 창에 있습니다.")
    return ok


def cmd_password(folder, change):
    import keyring
    state = load(folder)
    if change:
        keyring.set_password(SERVICE, account(state), new_password())
        say("새 비밀번호를 정했습니다. publish --go 로 다시 올려야 웹앱에 반영됩니다.")
    show_password(folder)
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["new", "publish", "check", "password", "_window"])
    ap.add_argument("--dir", required=True)
    ap.add_argument("--title", default="")
    ap.add_argument("--go", action="store_true")
    ap.add_argument("--change", action="store_true")
    a = ap.parse_args()
    folder = Path(a.dir).expanduser().resolve()
    try:
        if a.cmd == "new":
            cmd_new(folder, a.title.strip())
            return 0
        if a.cmd == "_window":
            window(folder)
            return 0
        if a.cmd == "publish":
            return 0 if cmd_publish(folder, a.go) else 1
        if a.cmd == "password":
            return 0 if cmd_password(folder, a.change) else 1
        state = load(folder)
        if not state.get("url"):
            raise Stop("아직 배포하지 않았습니다.")
        return 0 if check(folder, state) else 1
    except Stop as error:
        say(f"멈춤: {error}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
