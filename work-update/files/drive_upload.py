"""포스터를 구글 드라이브 층 폴더(1~4층)에 올린다.

설정: %LOCALAPPDATA%\\neis-automation\\poster_drive.json
  drive_parent_id : 1층·2층… 폴더가 들어 있는 상위 폴더 ID
  token_path      : 드라이브 권한이 있는 구글 토큰(token.json) 위치
  output_dir      : 포스터를 저장하는 곳 (저장소 밖)
  floors          : 올릴 수 있는 층 폴더 이름

파일 이름 규칙:  MMDD_제목_MM.DD종료
  종료일 = 공문에 못 박힌 마감일이 있으면 그 날, 없으면 만든 날 + 1개월
  (1/31 처럼 다음 달에 같은 날이 없으면 그 달 말일)

쓰는 법 (기본은 미리보기. 실제로 올리려면 --올리기):
  python drive_upload.py 포스터.png --제목 학교폭력예방캠페인 --층 1 3
  python drive_upload.py 포스터.png --제목 도서관행사 --마감 2026-12-22 --층 2 --올리기
  python drive_upload.py --이름만 --제목 도서관행사            # 이름 규칙만 확인
  python drive_upload.py --연결확인                          # 층 폴더가 보이는지만 확인 (올리지 않음)

폴더 연결은 바로가기 위젯 [포스터] 에서 선생님이 링크를 직접 붙여 넣는다 (--연결 은 위젯이 부른다).
폴더 링크는 «아는 사람은 누구나 편집» 이라 비밀번호처럼 다룬다 — 화면·기록·오류 글에 주소를 내보내지 않는다.
"""
import argparse
import calendar
import json
import os
import re
import sys
import time
from datetime import date
from pathlib import Path

CONFIG_FILE = Path(os.environ.get("LOCALAPPDATA", ".")) / "neis-automation" / "poster_drive.json"
MIME = {".png": "image/png", ".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


GOOGLE_TOKEN = Path.home() / "agy-mcp" / "google-mcp" / "token.json"     # 구글 MCP 를 연결할 때 만든 로그인


class LinkError(Exception):
    """선생님께 그대로 보여 줄 수 있는 안내 (주소·ID 를 넣지 않는다)."""


def parse_link(text: str) -> tuple[str, str]:
    """드라이브 폴더 링크 → (폴더 ID, 리소스 키). 폴더 링크가 아니면 LinkError."""
    text = (text or "").strip()
    m = re.match(r"https://drive\.google\.com/(?:drive/(?:u/\d+/)?(?:mobile/)?folders/|open\?(?:[^#\s]*&)?id=)([\w-]{10,})(?=[/?&#]|$)", text)
    if not m:
        raise LinkError("구글 드라이브 «폴더» 링크가 아니에요. 폴더에서 [공유 → 링크 복사]한 주소를 붙여 넣어 주세요.")
    key = re.search(r"[?&]resourcekey=([\w-]+)", text)
    return m.group(1), key.group(1) if key else ""


def safe_error(e: Exception) -> str:
    """구글 오류 글에는 폴더 주소가 들어 있어 그대로 보여 주지 않는다."""
    if isinstance(e, LinkError):
        return str(e)
    status = str(getattr(getattr(e, "resp", None), "status", ""))
    if status == "404":
        return "폴더를 찾지 못했어요. 링크가 맞는지, 공유가 «링크가 있는 모든 사용자»로 되어 있는지 확인해 주세요."
    if status == "403":
        why = str(getattr(e, "reason", ""))
        if "has not been used" in why or "disabled" in why:
            return "Google Drive API 가 꺼져 있어요. 구글 클라우드에서 Google Drive API 를 [사용]으로 켜 주세요."
        if "insufficient" in why.lower() and "scope" in why.lower():
            return "구글 로그인에 드라이브 권한이 없어요. 구글 연결을 다시 하면서 드라이브 권한을 체크해 주세요."
        return "이 폴더에 올릴 권한이 없어요. 공유가 «편집자»로 되어 있는지 확인해 주세요."
    name = type(e).__name__
    if name == "RefreshError":
        return "구글 로그인이 만료됐어요. 안티에게 «google-mcp 폴더의 google-login.cmd를 열어 줘»라고 한 뒤 다시 로그인해 주세요."
    if "CERTIFICATE_VERIFY_FAILED" in str(e):
        return "인터넷 보안 인증서 문제로 구글에 못 들어갔어요 (CERTIFICATE_VERIFY_FAILED)."
    if name in ("ServerNotFoundError", "TransportError", "TimeoutError", "ConnectionError"):
        return "구글에 연결하지 못했어요. 인터넷 연결을 확인해 주세요."
    return f"구글 드라이브 오류 ({name}{' ' + status if status else ''})"


def pick_token(cfg: dict) -> str:
    """이미 정해 둔 로그인이 있으면 그것, 없으면 구글 MCP 로그인. 드라이브 권한이 있어야 한다."""
    found = False
    for p in (cfg.get("token_path"), GOOGLE_TOKEN):
        if p and Path(p).is_file():
            found = True
            try:
                scopes = json.loads(Path(p).read_text(encoding="utf-8")).get("scopes") or []
            except (ValueError, OSError):
                continue
            if isinstance(scopes, str):
                scopes = scopes.split()
            if "https://www.googleapis.com/auth/drive" in scopes:
                return str(p)
    if found:
        raise LinkError("구글 로그인에 드라이브 권한이 없어요. 구글 연결을 다시 하면서 드라이브 권한을 체크해 주세요.")
    raise LinkError("구글 연결이 먼저 필요해요. 안티에게 «구글 연결해 줘»라고 한 뒤 다시 해 주세요 (연수자료 2-3).")


def check_folder(svc, folder_id: str) -> list[str]:
    """층 폴더 이름 목록. 아무것도 올리거나 바꾸지 않는다."""
    info = svc.files().get(fileId=folder_id, fields="mimeType,capabilities(canAddChildren)", supportsAllDrives=True).execute()
    if info["mimeType"] != "application/vnd.google-apps.folder":
        raise LinkError("폴더가 아니라 파일 링크예요. 1층·2층… 폴더가 들어 있는 폴더의 링크를 붙여 넣어 주세요.")
    kids = [f for f in list_children(svc, folder_id)
            if f["mimeType"].endswith("folder") and re.fullmatch(r"\d+층", f["name"])]
    if not kids:
        raise LinkError("이 폴더 안에 «1층», «2층» 같은 폴더가 없어요. 층 폴더들이 들어 있는 바깥 폴더의 링크를 붙여 넣어 주세요.")
    for f in kids:
        if not (f.get("capabilities") or {}).get("canAddChildren"):
            raise LinkError("폴더가 «보기 전용»이에요. 폴더 담당 선생님께 링크 공유를 «편집자»로 바꿔 달라고 해 주세요.")
    return sorted({f["name"] for f in kids}, key=lambda n: int(n[:-1]))


def connect(link: str, output_dir: str) -> list[str]:
    """링크를 확인하고, 될 때만 이 PC 의 설정에 저장한다. 실패하면 예전 설정이 그대로 남는다."""
    folder_id, key = parse_link(link)
    try:
        cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        cfg = {}
    except ValueError:
        raise LinkError("포스터 설정 파일이 깨져 있어요. 안티에게 «포스터 설정을 확인해 줘»라고 해 주세요.")
    new = dict(cfg, drive_parent_id=folder_id, drive_resource_key=key, token_path=pick_token(cfg),
               output_dir=output_dir or cfg.get("output_dir") or "")
    if not new["output_dir"]:
        raise LinkError("포스터를 저장할 폴더를 골라 주세요.")
    new["floors"] = check_folder(drive_service(new), folder_id)
    Path(new["output_dir"]).mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(new, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, CONFIG_FILE)
    return new["floors"]


def load_config() -> dict:
    if not CONFIG_FILE.exists():
        sys.exit(f"설정 파일이 없습니다: {CONFIG_FILE}")
    return json.loads(CONFIG_FILE.read_text(encoding="utf-8-sig"))


def one_month_later(d: date) -> date:
    y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def make_name(title: str, ext: str, created: date, deadline: date | None = None) -> str:
    end = deadline or one_month_later(created)
    safe = re.sub(r'[\\/:*?"<>|\s]+', "", title)
    return f"{created:%m%d}_{safe}_{end:%m.%d}종료{ext}"


def drive_service(cfg):
    # 학교·기관망이 인증서를 바꿔치기해 «self-signed certificate» 오류가 나는 것을 피한다.
    # 윈도우 인증서 저장소를 쓴다 (구글 도구 서버와 같은 방법).
    try:
        import truststore
        truststore.inject_into_ssl()
    except ImportError:
        pass
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    creds = Credentials.from_authorized_user_file(cfg["token_path"])
    if not creds.valid:
        creds.refresh(Request())
    svc = build("drive", "v3", credentials=creds)
    if cfg.get("drive_resource_key"):                # 예전에 만든 공유 폴더는 링크에 열쇠가 하나 더 붙는다
        svc._http.http = _KeyHttp(svc._http.http, f"{cfg['drive_parent_id']}/{cfg['drive_resource_key']}")
    return svc


class _KeyHttp:
    """모든 요청에 X-Goog-Drive-Resource-Keys 를 붙인다."""

    def __init__(self, http, value):
        self._inner, self._value = http, value

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def request(self, uri, method="GET", body=None, headers=None, **kw):
        return self._inner.request(uri, method, body=body,
                                   headers={**(headers or {}), "X-Goog-Drive-Resource-Keys": self._value}, **kw)


def list_children(svc, folder_id):
    q = f"'{folder_id}' in parents and trashed=false"
    out, page = [], None
    while True:                                      # 100개가 넘으면 나눠서 온다 — 끝까지 읽어야 같은 이름을 놓치지 않는다
        res = svc.files().list(q=q, fields="nextPageToken,files(id,name,mimeType,capabilities(canAddChildren))",
                               pageSize=1000, pageToken=page,
                               supportsAllDrives=True, includeItemsFromAllDrives=True).execute()
        out += res["files"]
        page = res.get("nextPageToken")
        if not page:
            return out


def floor_folders(svc, cfg, floors):
    """'1' → '1층' 폴더 ID. 이름으로 찾으므로 폴더 ID가 바뀌어도 된다."""
    by_name = {f["name"]: f["id"] for f in list_children(svc, cfg["drive_parent_id"])
               if f["mimeType"].endswith("folder")}
    out = {}
    for fl in floors:
        name = fl if fl.endswith("층") else f"{fl}층"
        if name not in cfg["floors"]:
            sys.exit(f"올릴 수 없는 폴더입니다: {name} (가능: {', '.join(cfg['floors'])})")
        if name not in by_name:
            sys.exit(f"드라이브에서 '{name}' 폴더를 못 찾았습니다.")
        out[name] = by_name[name]
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?", help="올릴 포스터 파일 (png/pdf)")
    ap.add_argument("--제목")
    ap.add_argument("--연결", action="store_true", help="위젯 전용 — 표준입력으로 받은 폴더 링크를 확인하고 저장")
    ap.add_argument("--연결확인", action="store_true", help="저장된 층 폴더가 보이는지만 확인")
    ap.add_argument("--마감", help="공문에 못 박힌 마감일 YYYY-MM-DD (없으면 만든 날+1개월)")
    ap.add_argument("--만든날", help="기본은 오늘 YYYY-MM-DD")
    ap.add_argument("--층", nargs="+", help="예: 1 3  (또는 1층 3층)")
    ap.add_argument("--올리기", action="store_true", help="실제로 올린다. 없으면 미리보기만")
    ap.add_argument("--이름만", action="store_true", help="파일 이름만 만들어 보여 준다")
    a = ap.parse_args()

    if a.연결 or a.연결확인:
        if a.연결:
            given = json.loads(sys.stdin.buffer.read().decode("utf-8"))
            floors = connect(given.get("link", ""), given.get("output_dir", ""))
        else:
            cfg = load_config()
            if not cfg.get("drive_parent_id"):
                raise LinkError("층 폴더가 아직 연결되지 않았어요. 바로가기 위젯 [포스터]에서 링크를 붙여 넣어 주세요.")
            floors = check_folder(drive_service(cfg), cfg["drive_parent_id"])
        print("RESULT_JSON", json.dumps({"connected": True, "floors": floors}, ensure_ascii=False))
        return
    if not a.제목:
        ap.error("--제목 을 주세요")

    created = date.fromisoformat(a.만든날) if a.만든날 else date.today()
    deadline = date.fromisoformat(a.마감) if a.마감 else None
    ext = Path(a.file).suffix.lower() if a.file else ".png"
    name = make_name(a.제목, ext, created, deadline)
    print(f"파일 이름: {name}  (종료일 {'공문 마감' if deadline else '만든 날+1개월'})")
    if a.이름만:
        return
    if not a.file or not a.층:
        sys.exit("파일과 --층 을 주세요.")
    src = Path(a.file)
    if not src.is_file():
        sys.exit(f"파일이 없습니다: {src}")
    if ext not in MIME:
        sys.exit(f"png/pdf/jpg 만 올립니다: {ext}")

    cfg = load_config()
    if not cfg.get("drive_parent_id") or not cfg.get("token_path"):
        raise LinkError("층 폴더가 아직 연결되지 않았어요. 바로가기 위젯 [포스터]에서 링크를 붙여 넣어 주세요.")
    svc = drive_service(cfg)
    targets = floor_folders(svc, cfg, a.층)

    from googleapiclient.http import MediaFileUpload
    results = []
    for fname, fid in targets.items():
        if any(f["name"] == name for f in list_children(svc, fid)):
            print(f"⏭  {fname}: 같은 이름 파일이 이미 있어 건너뜀 (덮어쓰지 않음)")
            results.append((fname, "건너뜀"))
            continue
        if not a.올리기:
            print(f"👀 {fname}: 올릴 예정 (미리보기 — 실제로는 올리지 않았습니다)")
            results.append((fname, "미리보기"))
            continue
        meta = {"name": name, "parents": [fid]}
        media = MediaFileUpload(str(src), mimetype=MIME[ext])
        svc.files().create(body=meta, media_body=media, fields="id",
                           supportsAllDrives=True).execute()
        # 올린 뒤 폴더 목록을 다시 읽어 확인한다
        # 올린 직후엔 목록 반영이 늦을 수 있어 몇 번 다시 읽는다
        ok = False
        for _ in range(4):
            if any(f["name"] == name for f in list_children(svc, fid)):
                ok = True
                break
            time.sleep(1.5)
        print(f"{'✅' if ok else '❌'} {fname}: {'올라간 것 확인' if ok else '올렸는데 목록에서 못 찾음'}")
        results.append((fname, "완료" if ok else "확인실패"))
    print("RESULT_JSON", json.dumps({"name": name, "results": results}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("RESULT_JSON", json.dumps({"error": safe_error(e)}, ensure_ascii=False))
        sys.exit(1)
