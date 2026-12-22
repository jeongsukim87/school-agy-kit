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


def load_config() -> dict:
    if not CONFIG_FILE.exists():
        sys.exit(f"설정 파일이 없습니다: {CONFIG_FILE}")
    return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))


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
    return build("drive", "v3", credentials=creds)


def list_children(svc, folder_id):
    q = f"'{folder_id}' in parents and trashed=false"
    res = svc.files().list(q=q, fields="files(id,name,mimeType,webViewLink)",
                           supportsAllDrives=True, includeItemsFromAllDrives=True).execute()
    return res["files"]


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
    ap.add_argument("--제목", required=True)
    ap.add_argument("--마감", help="공문에 못 박힌 마감일 YYYY-MM-DD (없으면 만든 날+1개월)")
    ap.add_argument("--만든날", help="기본은 오늘 YYYY-MM-DD")
    ap.add_argument("--층", nargs="+", help="예: 1 3  (또는 1층 3층)")
    ap.add_argument("--올리기", action="store_true", help="실제로 올린다. 없으면 미리보기만")
    ap.add_argument("--이름만", action="store_true", help="파일 이름만 만들어 보여 준다")
    a = ap.parse_args()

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
    main()
