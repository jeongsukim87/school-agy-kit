# -*- coding: utf-8 -*-
"""K-에듀파인 품의목록 — 올해(1/1~오늘) 품의를 «전부» 읽는다 (읽기만, 아무것도 안 누름).

  .\\.venv\\Scripts\\python.exe -X utf8 edufine_punui_all.py [--시작일 2026-01-01] [--최대 300]

edufine_punui.py 의 읽기(cmd_read)와 같은 방법인데, 목록 줄 글자(품의금액·원인행위금액 포함)를
건마다 같이 저장한다. 결과: 캡처/품의_올해전체.json (캡처/ 는 gitignore)
"""
import argparse
import json
import sys
from datetime import date

import edufine_common as E
import edufine_punui as P
from playwright.sync_api import sync_playwright


def read_all(page, frm, limit, to=None, outname="품의_올해전체.json"):
    E.open_klef_menu(page, P.MENU)
    for _ in range(6):                      # 공지 팝업이 시차를 두고 뜬다 — 날짜 칸을 누르기 전에 다 닫는다
        E.close_modals(page)
        page.wait_for_timeout(1500)
    E.close_modals(page)
    E.set_date(page, "calCnsulBeginDte.calendaredit:input", frm)
    E.set_date(page, "calCnsulEndDte.calendaredit:input", to or date.today().strftime("%Y%m%d"))
    P.click_safe(page, "조회")
    page.wait_for_timeout(3000)
    gid = P.grid(page, "grdMain")
    if not gid:
        raise SystemExit("품의 목록 표를 못 찾았습니다.")
    out, prev, done, tries = [], None, set(), {}
    while len(out) < limit:
        E.close_modals(page)
        r = P.find_next_row(page, gid, done)
        if not r:
            E.log("\n  (목록 끝)")
            break
        done.add(r["no"])
        if not P.open_title(page, gid, r["idx"]):
            E.log("  ⛔ %s 제목을 못 열었습니다" % r["no"])
            if P.on_detail(page):
                P.back_to_list(page, gid)
            continue
        d = page.evaluate(P.JS_DETAIL)
        sig = (d["품의번호"], d["개요"][:40])
        if d["품의번호"] != r["no"]:
            tries[r["no"]] = tries.get(r["no"], 0) + 1
            E.log("  ⛔ %s 를 열었는데 %s 가 열림" % (r["no"], d["품의번호"]))
            if tries[r["no"]] < 2:
                done.discard(r["no"])
        elif sig == prev:
            E.log("  ⛔ 앞 건과 같은 내용 — 건너뜀")
        else:
            d["목록줄"] = r["text"]            # 일자·세부사업·품의금액·원인행위금액이 여기 있다
            out.append(d)
            E.log("  · [%d] %s | %s | %s원 | %s" % (len(out), d["품의번호"], d["제목"][:40], d["요구금액"], d["상태"]))
            E.OUT_DIR.mkdir(parents=True, exist_ok=True)           # 건마다 저장 — 중간에 멈춰도 읽은 만큼은 남는다
            (E.OUT_DIR / outname).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        prev = sig
        if not P.back_to_list(page, gid):
            E.log("  ⛔ 목록으로 못 돌아와 멈춥니다")
            break
    E.OUT_DIR.mkdir(parents=True, exist_ok=True)
    f = E.OUT_DIR / outname
    f.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    E.log("\n저장: %s (%d건)" % (f.name, len(out)))
    return {"읽은건수": len(out), "파일": f.name}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--시작일", default="%d-01-01" % date.today().year)
    ap.add_argument("--최대", type=int, default=300)
    ap.add_argument("--종료일", help="조회 끝날짜 YYYY-MM-DD (기본: 오늘)")
    ap.add_argument("--출력", default="품의_올해전체.json", help="캡처/ 안에 저장할 파일 이름")
    a = ap.parse_args()
    name, pw = E.creds()
    result, code = {}, 0
    with sync_playwright() as p:
        ctx, page = E.launch(p)
        try:
            E.login(page, name, pw)
            result.update(read_all(page, a.시작일.replace("-", ""), a.최대,
                                   (a.종료일 or "").replace("-", "") or None, a.출력))
        except (Exception, SystemExit) as e:
            result["오류"] = str(e)[:300]
            E.log("❌ %s" % result["오류"])
            E.shot(page, "오류.png")
            code = 1
        finally:
            try:
                ctx.close()
            except Exception:
                pass
    print("RESULT_JSON=" + json.dumps(result, ensure_ascii=False))
    sys.exit(code)


if __name__ == "__main__":
    main()
