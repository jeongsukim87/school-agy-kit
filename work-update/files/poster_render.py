"""포스터 HTML 을 A4 세로 PNG + PDF 로 저장한다 (저장 위치는 poster_drive.json 의 output_dir).

  python poster_render.py 포스터.html 파일이름(확장자 없이)

HTML 은 가로 794px × 세로 1123px(A4, 96dpi) 한 장으로 만든다.
"""
import json
import os
import sys
from pathlib import Path

CONFIG_FILE = Path(os.environ.get("LOCALAPPDATA", ".")) / "neis-automation" / "poster_drive.json"


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    html = Path(sys.argv[1]).resolve()
    out_dir = Path(json.loads(CONFIG_FILE.read_text(encoding="utf-8-sig"))["output_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    name = sys.argv[2]                       # with_suffix 는 «10.23종료» 의 점 뒤를 잘라 낸다 → 끝에 붙인다
    png, pdf = out_dir / (name + ".png"), out_dir / (name + ".pdf")

    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        try:
            b = p.chromium.launch(channel="chrome")
        except Exception:
            b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 794, "height": 1123}, device_scale_factor=2)
        pg.goto(html.as_uri())
        pg.wait_for_timeout(500)
        pg.screenshot(path=str(png), full_page=False)
        pg.pdf(path=str(pdf), width="210mm", height="297mm",
               print_background=True, margin={"top": "0", "right": "0", "bottom": "0", "left": "0"})
        b.close()
    print(png)
    print(pdf)


if __name__ == "__main__":
    main()
