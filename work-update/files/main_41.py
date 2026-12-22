#!/usr/bin/env python3
"""나이스 개인근무상황관리 — 방학 «교육공무원법제41조연수» 를 구간마다 한 건씩 채우고 상신한다.

기간과 빼는 날을 주면 구간을 나눠, 로그인 한 번으로 차례차례 넣는다. 주말로는 끊지 않는다 (일반복이 알아서 뺀다).
부품(콤보·날짜 확인·결재선·상신 확인창)은 main_bokmu.py 의 실측·검증된 것을 그대로 쓴다.

  1) 구간만 보기 (나이스 안 들어감):
     python main_41.py --date 2027-01-08 --end-date 2027-02-26 --except "2/15~16, 2/25" --list
  2) 채우기만 (승인요청 안 누름):   위에 --reason "수업연구 및 자율연수" --place "자택 등" --dry-run
  3) 상신:                         --dry-run 을 빼고 --approval-line "41조 결재선 이름"
  --only 2      그 구간만 (표의 번호. 여러 개는 2,3)
  --start/--end 안 주면 나이스가 채워 둔 근무시간 그대로
  --holiday     평일 공휴일 (예: "2/8~9"). 구간은 안 끊고 일수에서만 뺀다. 나이스가 센 일수와 다르면 멈춘다
"""
import argparse
import asyncio
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

from playwright.async_api import async_playwright, Page

import bokmu_split as S
import main as neis
import main_bokmu as B
import teacher_config

BIG, SMALL = "연수", "교육공무원법제41조연수"
SHOTS = Path(__file__).resolve().parent / "캡처"

# 근무상황신청 창의 안쪽 값 (목록 화면에도 비슷한 칸이 있어 신청창에만 있는 cbxDdRpatYn 으로 고른다)
JS_FORM = r"""() => {
  try {
    for (const app of cpr.core.Platform.INSTANCE.getAllRunningAppInstances()) {
      const all = app.getContainer().getAllRecursiveChildren();
      if (!all.find(x => x.id === 'cbxDdRpatYn')) continue;
      const o = {};
      for (const c of all) if (c.id && 'value' in c) { try { o[c.id] = String(c.value ?? ''); } catch (e) {} }
      return o;
    }
  } catch (e) {}
  return null;
}"""


def segments(start: date, end: date, skip: set, holiday: set = frozenset()):
    """빼는 날에서만 끊는다. 구간 앞뒤에 붙은 주말·공휴일은 잘라 낸다. [(시작, 끝, 근무일수)]"""
    off = lambda d: d.weekday() >= 5 or d in holiday
    out, cur = [], []
    d = start
    while d <= end + timedelta(days=1):
        if d > end or d in skip:
            while cur and off(cur[0]):
                cur.pop(0)
            while cur and off(cur[-1]):
                cur.pop()
            if cur:
                out.append((cur[0], cur[-1], sum(not off(x) for x in cur)))
            cur = []
        else:
            cur.append(d)
        d += timedelta(days=1)
    return out


async def fill(page: Page, dialog, s: date, e: date, n: int, a, contact: str):
    combo = lambda label: dialog.locator(f'[role="combobox"][aria-label^="{label}"]').first
    await B.select_combo_option(page, combo("근무상황대분류"), BIG)
    await page.wait_for_timeout(1200)
    if SMALL not in (await combo("근무상황소분류").get_attribute("aria-label") or ""):
        await B.select_combo_option(page, combo("근무상황소분류"), SMALL)

    s_in = dialog.locator('input[aria-label="신청기간 시작일자"]').first
    e_in = dialog.locator('input[aria-label="신청기간 종료일자"]').first
    order = [("to", e_in, e), ("from", s_in, s)] if s > date.today() else [("from", s_in, s), ("to", e_in, e)]
    for which, loc, val in order:
        await B.set_date_checked(page, loc, which, val.isoformat())

    for hm, who in ((a.start, "시작"), (a.end, "종료")):
        if hm:
            h, m = hm.split(":")
            await B.select_combo_option(page, combo(who + " 시"), h)
            await B.select_combo_option(page, combo(who + " 분"), m)
    if s != e:
        await B.check_box(page, dialog, "일 반복")
        await page.wait_for_timeout(800)

    await B.fill_text_input(page, dialog.locator('input[aria-label="연락처"]').first, contact)
    for label, val in (("사유 또는 용무", a.reason), ("목적지", a.place)):
        box = dialog.locator(f'input[aria-label="{label}"]').first
        await B.fill_text_input(page, box, val)
        await box.press("Tab")                       # Tab 을 눌러야 나이스 안쪽 값이 바뀐다 (출장 화면 실측)
        await page.wait_for_timeout(300)

    # 승인요청 전에 안쪽 값으로 확인한다. 하나라도 다르면 멈춘다
    got = await page.evaluate(JS_FORM)
    if not got:
        raise RuntimeError("나이스 안쪽 값을 읽지 못했습니다")
    bad = []
    if (got.get("dtiWorkYmdFrom"), got.get("dtiWorkYmdTo")) != (s.strftime("%Y%m%d"), e.strftime("%Y%m%d")):
        bad.append("기간")
    if SMALL not in (await combo("근무상황소분류").get_attribute("aria-label") or ""):
        bad.append("근무상황 종류")
    values = list(got.values())
    bad += [k for k, v in (("사유", a.reason), ("목적지", a.place)) if v not in values]
    digits = lambda x: "".join(c for c in x if c.isdigit())
    if digits(contact) not in [digits(v) for v in values]:
        bad.append("연락처")
    days = await dialog.locator('input[role="spinbutton"][aria-label="일"]').first.input_value()
    if str(n) != days.strip():
        bad.append(f"일수 (나이스 {days}일, 계산 {n}일)")
    if bad:
        raise RuntimeError("신청 값이 의도와 다릅니다: " + ", ".join(bad) + " — 승인요청을 누르지 않고 멈춥니다")
    return days


async def run(a, segs):
    neis.load_teacher_settings()
    cfg = teacher_config.load_config()
    contact, line = a.contact or cfg.get("contact"), a.approval_line or cfg.get("yeonsu_approval_line")
    if not contact:
        sys.exit("❌  연락처가 없습니다. 설정 마법사를 다시 돌려 주세요.")
    if not line and not a.dry_run:
        sys.exit("❌  41조용 결재선 이름이 없습니다. --approval-line 으로 알려 주세요 (복무용과 다른 경우가 많습니다).")
    SHOTS.mkdir(exist_ok=True)
    port = int(os.environ.get("NEIS_CDP_PORT", "9222"))
    done, code = [], 0
    async with async_playwright() as p:
        browser = None
        if B._cdp_alive(port):
            browser = await p.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
            context = browser.contexts[0]
            page = await context.new_page()
        else:
            context = await p.chromium.launch_persistent_context(
                user_data_dir=str(teacher_config.CONFIG_DIR / "chrome_profile"), channel="chrome",
                headless=False, slow_mo=50,
                args=["--profile-directory=Default", "--disable-blink-features=AutomationControlled",
                      "--disable-features=PrivateNetworkAccessForNavigations,PrivateNetworkAccessPermissionPrompt,PermissionChip",
                      "--disable-web-security", "--allow-running-insecure-content", "--test-type", "--noerrdialogs",
                      *teacher_config.window_args()],
                ignore_default_args=["--enable-automation", "--no-sandbox"], viewport=None)
            page = context.pages[0] if context.pages else await context.new_page()
        await page.add_init_script("Object.defineProperty(navigator,'webdriver',{get:()=>undefined})")
        await context.grant_permissions(["notifications"], origin=neis._origin_of(neis.NEIS_URL))
        try:
            await page.goto(neis.NEIS_URL)
            await neis.auto_login(page)
            for i, (no, s, e, n) in enumerate(segs):
                if i:                                 # 앞 구간의 창을 비우고 새로 시작한다
                    await page.goto(neis.NEIS_URL)
                await page.wait_for_selector("text=로그아웃", timeout=120_000)
                await page.wait_for_timeout(1200)
                await neis.dismiss_notice_popup(page, timeout=2000)
                dialog = await B.open_gwn_apply_modal(page)
                days = await fill(page, dialog, s, e, n, a, contact)
                await page.screenshot(path=str(SHOTS / f"41조_{no}.png"))
                print(f"✅  {no}번 채움: {S.label(s)}~{S.label(e)} 나이스 계산 {days}일", flush=True)
                if a.dry_run:
                    done.append(no)
                    continue
                if not await B.submit(page, dialog, approval_line=line):
                    raise RuntimeError(f"{no}번 상신을 끝까지 확인하지 못했습니다")
                done.append(no)
                print(f"🎉  {no}번 상신 완료", flush=True)
        except Exception as ex:
            code = 1
            print(f"❌  멈춤: {str(ex)[:400]}")
            if not a.dry_run:
                print("⚠️  다시 돌리기 전에 나이스 목록에서 어디까지 올라갔는지 꼭 확인하세요 (두 번 올라갈 수 있습니다).")
            try:
                await page.screenshot(path=str(SHOTS / "41조_멈춤.png"))
            except Exception:
                pass
        finally:
            await (page.close() if browser else context.close())
    if a.dry_run:
        print("🧪  채우기만 했습니다. 승인요청은 누르지 않았습니다.")
    print("RESULT_JSON=" + json.dumps({"dry_run": a.dry_run, "done": done, "all": [x[0] for x in segs], "ok": code == 0}))
    return code


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="나이스 41조 연수 — 구간마다 신청")
    ap.add_argument("--date", required=True, help="전체 기간 시작 YYYY-MM-DD")
    ap.add_argument("--end-date", required=True, help="전체 기간 끝 YYYY-MM-DD")
    ap.add_argument("--except", dest="skip", default="", help="출근·출장 등 빼는 날 (예: 2/15~16, 2/25)")
    ap.add_argument("--holiday", default="", help="평일 공휴일 (예: 2/8~9)")
    ap.add_argument("--start", default=None, help="시작 시각 HH:MM (안 주면 나이스 기본값)")
    ap.add_argument("--end", default=None, help="끝 시각 HH:MM (안 주면 나이스 기본값)")
    ap.add_argument("--reason", default=None, help="사유")
    ap.add_argument("--place", default=None, help="목적지")
    ap.add_argument("--contact", default=None)
    ap.add_argument("--approval-line", default=None, help="41조용 개인결재선 이름 (안 주면 설정의 yeonsu_approval_line)")
    ap.add_argument("--only", default="", help="이 번호의 구간만 (예: 2,3)")
    ap.add_argument("--list", action="store_true", help="구간만 보여 주고 끝")
    ap.add_argument("--dry-run", action="store_true", help="채우기만 하고 승인요청을 누르지 않음")
    a = ap.parse_args()
    try:
        start, end = date.fromisoformat(a.date), date.fromisoformat(a.end_date)
        segs = segments(start, end, S.parse_skip(a.skip, start), S.parse_skip(a.holiday, start))
        only = {int(x) for x in a.only.split(",") if x.strip()}
    except ValueError as ex:
        sys.exit(f"❌  {ex}")
    a.start, a.end = (B.round_to_step(x) if x else None for x in (a.start, a.end))
    rows = [(i, *x) for i, x in enumerate(segs, 1)]
    if not rows or only - {r[0] for r in rows}:
        sys.exit("❌  올릴 구간이 없거나 없는 번호입니다.")
    print(f"📋  {len(rows)}구간, 모두 {sum(r[3] for r in rows)}일")
    for no, s, e, n in rows:
        print(f"   {no}. {S.label(s)} ~ {S.label(e)}  {n}일")
    if a.list:
        return
    if not a.reason or not a.place:
        sys.exit("❌  사유(--reason)와 목적지(--place)를 주세요. 학교 공지에 적힌 그대로 씁니다.")
    sys.exit(asyncio.run(run(a, [r for r in rows if not only or r[0] in only])))


if __name__ == "__main__":
    main()
