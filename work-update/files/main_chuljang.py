#!/usr/bin/env python3
"""나이스 개인출장관리 — 국내출장(관내·관외) 출장신청을 채우고 상신한다.

복무(main_bokmu.py)에서 실측·검증한 부품(콤보 고르기, 가림막 기다리기, 결재선 확인, 상신 확인창 처리)을
그대로 가져다 쓴다. 출장 화면 칸 이름은 2026-11-08 sen 나이스에서 실측했다.

  사용법 (처음엔 꼭 --dry-run — 채우기만 하고 승인요청을 누르지 않는다):
    python main_chuljang.py --date 2026-11-16 --start 15:30 --end 18:30 \
        --place "○○중학교" --purpose "○○ 강의" --no-pay --dry-run

  - 출장종류는 «국내출장(관내)» 이 기본, 관외면 --kind 관외
  - 연락처는 설정의 contact, 결재선은 설정의 trip_approval_line (없으면 --approval-line)
  - --no-pay : «여비지급하지않음» 에 체크. 여비지급기관은 화면 기본값 그대로 둔다
  - 같은 날 몇 시간짜리면 나이스가 «1일 3시간» 으로 넣는 경우가 있어 «0일 3시간» 으로 고친다
"""
import argparse
import asyncio
import os
import sys
from datetime import date, datetime

from playwright.async_api import async_playwright, Page

import teacher_config
import main as neis
import main_bokmu as B

TRIP_KINDS = {"관내": "국내출장(관내)", "관외": "국내출장(관외)"}
FULL_DAY_MIN = 8 * 60          # 이보다 짧은 당일 출장은 «0일 N시간» 이 맞다

# 출장신청 창(eXBuilder 앱 srv_mymmm03_p00)의 안쪽 값 — 화면 글자가 아니라 나이스가 실제로 가진 값
JS_TRIP_MODEL = r"""() => {
  try {
    for (const app of cpr.core.Platform.INSTANCE.getAllRunningAppInstances()) {
      const all = app.getContainer().getAllRecursiveChildren();
      const g = id => all.find(x => x.id === id);
      if (!g('cmbBsrpScCd') || !g('dti1')) continue;          // 출장신청 창에만 있는 칸
      const v = id => { const c = g(id); try { return c ? String(c.value ?? '') : ''; } catch (e) { return ''; } };
      return {from: v('dti1'), to: v('dti2'), sh: v('cmb10'), sm: v('cmb2'), eh: v('cmb3'), em: v('cmb4'),
              dd: v('nbe1'), hh: v('nbe2'), mm: v('nbe3'), kind: v('cmbBsrpScCd'), nopay: v('cbxTvctPyrfYn'),
              contact: v('mse1'), place: v('ipbDobtNm'), purpose: v('ipbBsrpCn')};
    }
  } catch (e) {}
  return null;
}"""


async def model(page: Page):
    try:
        return await page.evaluate(JS_TRIP_MODEL)
    except Exception:
        return None


async def open_trip_modal(page: Page):
    """복무 > 개인출장관리 → [신청] → «출장신청» 창. 사이드바는 가림막이 클릭을 가로채 요소에 직접 click 한다."""
    await page.evaluate("() => document.querySelector('a[data-itemid][title=\"개인출장관리\"]').click()")
    await page.wait_for_timeout(4000)
    await B.wait_loading(page, 30)
    btns = page.get_by_text("신청", exact=True)
    for i in range(await btns.count()):
        if await btns.nth(i).is_visible():
            await B.click(page, btns.nth(i), timeout=5000)
            break
    else:
        raise RuntimeError("개인출장관리에서 보이는 '신청' 버튼을 찾지 못함")
    dialog = page.locator('[role="dialog"][aria-label="출장신청"]').first
    await dialog.wait_for(state="visible", timeout=15_000)
    await page.wait_for_timeout(1500)
    return dialog


async def set_date(page: Page, loc, key: str, value: str, tries: int = 3):
    want = value.replace("-", "")
    got = None
    for _ in range(tries):
        await B.fill_text_input(page, loc, value)
        await loc.press("Tab")
        await page.wait_for_timeout(700)
        got = await model(page)
        if got is None or got[key] == want:
            return
    raise RuntimeError(f"{'시작' if key == 'from' else '종료'}일자가 {value} 로 안 들어갑니다 (나이스 값 {got and got[key]})")


async def fill_trip_form(page: Page, dialog, d: date, end_d: date, start_hm: str, end_hm: str,
                         place: str, purpose: str, contact: str, no_pay: bool, kind: str, dry_run: bool = False):
    start_hm, end_hm = B.round_to_step(start_hm), B.round_to_step(end_hm)
    sh, sm = start_hm.split(":")
    eh, em = end_hm.split(":")

    # 1) 날짜 — 둘 다 오늘로 시작. 미래면 종료부터 넣어야 «시작 > 종료» 로 되돌려지지 않는다 (복무에서 겪음)
    s_in = dialog.locator('input[aria-label*="시작일자"]').first
    e_in = dialog.locator('input[aria-label*="종료일자"]').first
    steps = [("to", e_in, end_d.isoformat()), ("from", s_in, d.isoformat())] if d > date.today() \
        else [("from", s_in, d.isoformat()), ("to", e_in, end_d.isoformat())]
    for key, loc, val in steps:
        await set_date(page, loc, key, val)

    # 2) 시각
    for label, val in (("시작시간", sh), ("시작분", sm), ("종료시간", eh), ("종료분", em)):
        combo = dialog.locator(f'[role="combobox"][aria-label*="{label}"]').first
        await B.select_combo_option(page, combo, val)
    await page.wait_for_timeout(800)

    # 3) 신청시간 — 당일 몇 시간짜리인데 «1일» 이 붙으면 0 으로 고친다 (나이스출장 스킬 4번)
    span = (int(eh) * 60 + int(em)) - (int(sh) * 60 + int(sm))
    m = await model(page)
    if d == end_d and 0 < span < FULL_DAY_MIN and m and m["dd"] not in ("", "0"):
        dd = dialog.locator('[role="spinbutton"][aria-label*="신청시간  일"]').first
        await B.fill_text_input(page, dd, "0")
        await dd.press("Tab")
        await page.wait_for_timeout(600)
        print(f"🔧  당일 {span // 60}시간 {span % 60}분 출장인데 «{m['dd']}일» 로 잡혀 0일로 고침")

    # 4) 출장종류
    kind_box = dialog.locator('[role="combobox"][aria-label^="출장종류"]').first
    await B.select_combo_option(page, kind_box, kind)
    await page.wait_for_timeout(800)

    # 5) 여비지급하지않음
    #    체크하면 «여비부지급의 경우 에듀파인으로 연계되지 않습니다» 알림이 떠 아래 칸을 가린다 → [확인] (2026-11-08 실측)
    if no_pay:
        box = dialog.locator('[role="checkbox"][aria-label="여비지급하지않음 여부"]').first
        if await box.get_attribute("aria-checked") != "true":
            await box.scroll_into_view_if_needed()
            await B.click(page, box, timeout=5000)
            await page.wait_for_timeout(500)
            await neis.dismiss_alert_popup(page, timeout=3000)
            if await box.get_attribute("aria-checked") != "true":
                raise RuntimeError("«여비지급하지않음» 체크가 켜지지 않았습니다")

    # 6) 연락처 — 마스크 칸(___-____-____). 숫자만 천천히
    phone = dialog.locator('input[aria-label="연락처"]').first
    await B.click(page, phone, timeout=5000)
    await phone.press("Control+a")
    await phone.press("Delete")
    await phone.type("".join(ch for ch in contact if ch.isdigit()), delay=90)
    await phone.press("Tab")

    # 7) 출장지 · 출장목적
    #    글자만 치고 커서가 칸에 남아 있으면 나이스 안쪽 값이 안 바뀐다 → Tab 으로 확정 (2026-11-08 실측)
    for label, val in (("출장지", place), ("출장목적", purpose)):
        box = dialog.locator(f'input[aria-label="{label}"]').first
        await B.fill_text_input(page, box, val)
        await box.press("Tab")
        await page.wait_for_timeout(400)
    await page.wait_for_timeout(600)

    # 8) 마지막 확인 — 안쪽 값으로. 하나라도 다르면 승인요청 전에 멈춘다
    m = await model(page)
    if m is None:
        if dry_run:
            print("⚠️  나이스 안쪽 값을 읽지 못했습니다. 채운 화면 그림을 눈으로 확인하세요.")
            return None
        raise RuntimeError("나이스 안쪽 값을 읽지 못해 제대로 들어갔는지 확인할 수 없습니다 — 승인요청을 누르지 않고 멈춥니다")
    bad = []
    if kind not in (await kind_box.get_attribute("aria-label") or ""):
        bad.append("출장종류")
    if (m["from"], m["to"]) != (d.strftime("%Y%m%d"), end_d.strftime("%Y%m%d")):
        bad.append(f"기간 {m['from']}~{m['to']}")
    if (m["sh"], m["sm"], m["eh"], m["em"]) != (sh, sm, eh, em):
        bad.append(f"시각 {m['sh']}:{m['sm']}~{m['eh']}:{m['em']}")
    if (m["nopay"] == "Y") != no_pay:
        bad.append(f"여비지급하지않음 {m['nopay']}")
    if m["place"] != place:
        bad.append(f"출장지 '{m['place']}'")
    if m["purpose"] != purpose:
        bad.append(f"출장목적 '{m['purpose']}'")
    if "".join(ch for ch in m["contact"] if ch.isdigit()) != "".join(ch for ch in contact if ch.isdigit()):
        bad.append("연락처")
    if d == end_d and 0 < span < FULL_DAY_MIN and m["dd"] not in ("", "0"):
        bad.append(f"신청시간 {m['dd']}일 (당일 출장인데 0일이 아님)")
    if bad:
        raise RuntimeError("출장신청 값이 의도와 다릅니다: " + ", ".join(bad) + " — 승인요청을 누르지 않고 멈춥니다")
    return m


async def run(args):
    neis.load_teacher_settings()
    cfg = teacher_config.load_config()
    contact = args.contact or cfg.get("contact")
    line = args.approval_line or cfg.get("trip_approval_line")
    if not contact:
        sys.exit("❌  연락처가 없습니다. 설정 마법사를 다시 돌리거나 --contact 를 주세요.")
    if not line and not args.dry_run:
        sys.exit("❌  출장 결재선이 없습니다. 설정의 trip_approval_line 을 채우거나 --approval-line 을 주세요.")
    d = date.fromisoformat(args.date)
    end_d = date.fromisoformat(args.end_date) if args.end_date else d
    if end_d < d:
        sys.exit(f"❌  끝 날짜({end_d})가 시작 날짜({d})보다 앞입니다.")
    if d == end_d and args.end <= args.start:
        sys.exit(f"❌  끝 시각({args.end})이 시작 시각({args.start})보다 앞입니다.")

    port = int(os.environ.get("NEIS_CDP_PORT", "9222"))
    async with async_playwright() as p:
        browser = None
        if B._cdp_alive(port):
            browser = await p.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
            print(f"🔗  이미 떠 있는 나이스 크롬(포트 {port})에 붙습니다")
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

        # 0 = 상신까지 확신, 1 = 사람이 확인해야 함. 1 을 받았다고 다시 돌리지 않는다 (두 번 상신될 수 있다)
        code = 0
        try:
            await page.goto(neis.NEIS_URL)
            await neis.auto_login(page)
            await page.wait_for_selector("text=로그아웃", timeout=120_000)
            print("✅  로그인 완료")
            await neis.dismiss_notice_popup(page, timeout=2000)
            dialog = await open_trip_modal(page)
            print("✅  출장신청 창 진입")
            m = await fill_trip_form(page, dialog, d, end_d, args.start, args.end,
                                     args.place, args.purpose, contact, args.no_pay, TRIP_KINDS[args.kind],
                                     dry_run=args.dry_run)
            span = f"{d}" if d == end_d else f"{d}~{end_d}"
            print(f"✅  입력 완료: {TRIP_KINDS[args.kind]} {span} {args.start}~{args.end} 출장지='{args.place}' "
                  f"목적='{args.purpose}' 여비지급하지않음={'예' if args.no_pay else '아니오'}")
            if m:
                print(f"    신청시간(나이스 계산): {m['dd'] or 0}일 {m['hh'] or 0}시간 {m['mm'] or 0}분")
            await page.screenshot(path="chuljang_form_filled.png")
            print("📸  스크린샷 저장: chuljang_form_filled.png")
            if args.dry_run:
                print("🧪  --dry-run: 승인요청을 누르지 않고 끝냅니다. 창은 곧 닫히고, 채운 화면은 그림으로 남습니다.")
            else:
                ok = await B.submit(page, dialog, approval_line=line)
                if ok:
                    print("🎉  결재선 지정 + 상신 완료!")
                else:
                    code = 1
                    print("⚠️  자동 상신을 끝내지 못해 사람에게 넘겼습니다. 나이스에서 꼭 확인하세요.")
            await page.wait_for_timeout(5_000)
        except Exception as e:
            code = 1
            print(f"\n❌  멈춤: {str(e)[:400]}")
            print("⚠️  멈춘 화면은 chuljang_error.png 에 남깁니다.")
            if not args.dry_run:
                print("⚠️  다시 돌리기 전에 나이스 출장 목록에 올라갔는지 꼭 확인하세요 (두 번 올라갈 수 있습니다).")
            try:
                await page.screenshot(path="chuljang_error.png")
            except Exception:
                pass
        finally:
            if not browser:
                await context.close()
        return code


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="나이스 국내출장(관내·관외) 출장신청")
    ap.add_argument("--kind", default="관내", choices=list(TRIP_KINDS), help="관내(기본) 또는 관외")
    ap.add_argument("--date", required=True, help="시작 날짜 YYYY-MM-DD")
    ap.add_argument("--end-date", default=None, help="끝 날짜 (하루면 생략)")
    ap.add_argument("--start", required=True, help="시작 시각 HH:MM")
    ap.add_argument("--end", required=True, help="끝 시각 HH:MM")
    ap.add_argument("--place", required=True, help="출장지")
    ap.add_argument("--purpose", required=True, help="출장목적")
    ap.add_argument("--no-pay", action="store_true", help="«여비지급하지않음» 에 체크")
    ap.add_argument("--contact", default=None, help="연락처 (안 주면 설정값)")
    ap.add_argument("--approval-line", default=None, help="개인결재선 (안 주면 설정의 trip_approval_line)")
    ap.add_argument("--dry-run", action="store_true", help="채우기만 하고 승인요청을 누르지 않음")
    a = ap.parse_args()
    a.start, a.end = B.round_to_step(a.start), B.round_to_step(a.end)
    sys.exit(asyncio.run(run(a)) or 0)


if __name__ == "__main__":
    main()
