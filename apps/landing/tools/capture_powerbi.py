"""Captures the phone images for the landing page's /powerbi/ page, and the README picture, from the PUBLIC Publish-to-web report.

Run by hand when the published report changes (nothing at build or deploy time runs this):
    apps/forecast-studio/api/.venv/Scripts/python apps/landing/tools/capture_powerbi.py

It opens the public link with &language=en-US (English number formats: decimal points, "M" and "k"), once per page with
&pageName=<id>, screenshots the page at 1920 x 1160 (device scale 2) and cuts out the key visuals. Each phone image is one or more
UNCHANGED slices of the page stacked under each other (two small cards side by side), 1000 px wide, saved as WebP with a JPEG
fallback in apps/landing/public/media/powerbi/. Nothing is redrawn or retouched.
The README picture is the whole Executive Overview page.

The slices are written in "screenshot units" (an image 2464 px wide that shows the 3840 px capture); UNIT converts them to real
pixels. The date and what the pages show are written to apps/landing/src/content/powerbi.json (the page reads it).
"""

import base64
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

LINK = (
    "https://app.powerbi.com/view?r=eyJrIjoiNTE2NmFiMTMtMGM2OC00ZDAyLWI4ZmI"
    "tNjRmYTEzY2ViZWU3IiwidCI6IjIyY2Q1ZTVmLTU1MWEtNGRkMC04NTY1LWQ3ODVjYzQyMjJiMyJ9&language=en-US"
)
ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "apps" / "landing" / "public" / "media" / "powerbi"
INFO = ROOT / "apps" / "landing" / "src" / "content" / "powerbi.json"
README_PICTURE = ROOT / "powerbi" / "docs" / "screenshots" / "management-report-executive-overview-en-us.png"
UNIT = 3840 / 2464  # real pixels per screenshot unit
WIDTH = 1000  # width of every phone image, in pixels (shown at 390 px wide: 2.5 pixels per CSS pixel)
GAP = 18

# page id (from powerbi/FinancialAnalysis.Report/definition/pages) -> file name, and the slices (x0, y0, x1, y1) in rows
PAGES = {
    "executive": {
        "title": "Executive Overview",
        "id": "a2587ca73bd46f238779",
        "rows": [
            [(40, 255, 492, 448), (522, 255, 975, 448)],  # revenue, EBITDA (YTD)
            [(1005, 255, 1457, 448), (1487, 255, 1940, 448)],  # EBITDA margin, ARR
            [(1970, 255, 2422, 448)],  # cash
            [(1632, 480, 2420, 903)],  # EBITDA by month
        ],
    },
    "pl": {
        "title": "P&L Analysis",
        "id": "a3a19b399b5b45d6d457",
        "rows": [
            [(42, 255, 1010, 815)],  # the P&L statement, left columns
            [(1632, 255, 2420, 863)],  # cost breakdown by account
        ],
    },
    "forecast": {
        "title": "Forecast & Scenarios",
        "id": "71e1d3fcd824e8adfe1a",
        "rows": [
            [(42, 255, 612, 448), (645, 255, 1215, 448)],  # revenue and EBITDA, next 12 months
            [(1245, 255, 1818, 448), (1850, 255, 2420, 448)],  # ARR and cash, Nov 2027
            [(42, 935, 758, 1245)],  # scenario comparison
            [(1632, 480, 2420, 903)],  # revenue: history vs forecast cases
        ],
    },
    "outlook": {
        "title": "Full-Year Outlook",
        "id": "c82278ab8eb2229be9cd",
        "rows": [
            [(42, 255, 612, 465), (645, 255, 1215, 465)],  # FY revenue and EBITDA outlook
            [(1245, 255, 1818, 465), (1850, 255, 2420, 465)],  # ARR and cash at FY end
            [(1632, 495, 2420, 875)],  # EBITDA bridge, budget to outlook
            [(1632, 905, 2420, 1345)],  # largest full-year variances by account
        ],
    },
}

COMPOSE = """async ({shot, rows, width, gap, unit, background}) => {
  const img = new Image(); img.src = 'data:image/png;base64,' + shot; await img.decode();
  const plan = rows.map((row) => {
    const parts = row.map(([x0, y0, x1, y1]) => ({sx: x0 * unit, sy: y0 * unit, sw: (x1 - x0) * unit, sh: (y1 - y0) * unit}));
    const cols = Math.max(row.length, 2);  // a single slice is as wide as one of two, so all cards have the same size
    const cell = (width - gap * (cols - 1)) / cols;
    const full = row.length === 1 && (row[0][2] - row[0][0]) > 600;  // a wide visual takes the whole width
    const w = full ? width : cell;
    return parts.map((p) => ({...p, dw: w, dh: p.sh * w / p.sw, full}));
  });
  const heights = plan.map((r) => Math.max(...r.map((p) => p.dh)));
  const height = Math.round(heights.reduce((a, b) => a + b, 0) + gap * (rows.length - 1));
  const canvas = document.createElement('canvas'); canvas.width = width; canvas.height = height;
  const c = canvas.getContext('2d'); c.fillStyle = background; c.fillRect(0, 0, width, height);
  c.imageSmoothingQuality = 'high';
  let y = 0;
  plan.forEach((r, i) => {
    const total = r.reduce((a, p) => a + p.dw, 0) + gap * (r.length - 1);
    let x = r[0].full ? 0 : (r.length === 1 ? (width - r[0].dw) / 2 : 0);
    r.forEach((p) => { c.drawImage(img, p.sx, p.sy, p.sw, p.sh, x, y, p.dw, p.dh); x += p.dw + gap; });
    y += heights[i] + gap;
  });
  const blob = async (type, q) => new Promise((res) => canvas.toBlob(res, type, q));
  const b64 = async (b) => {
    const buf = new Uint8Array(await b.arrayBuffer()); let s = '';
    buf.forEach((v) => (s += String.fromCharCode(v)));
    return btoa(s);
  };
  return {width, height, webp: await b64(await blob('image/webp', 0.86)), jpg: await b64(await blob('image/jpeg', 0.88))};
}"""


def open_page(pg, page_id: str) -> str:
    """Opens one report page and waits until it is drawn (the report's footer line is its last text); returns the page title."""
    for attempt in range(3):  # the service sometimes stays on its loading screen: reload
        pg.goto(f"{LINK}&pageName={page_id}", wait_until="domcontentloaded")
        try:
            pg.wait_for_function("document.body.innerText.includes('Not real financial information')", timeout=60000, polling=500)
            break
        except PlaywrightTimeout:
            if attempt == 2:
                raise
    pg.wait_for_timeout(14000)  # the report's text is there at once; its visuals draw a little later
    return pg.evaluate("document.body.innerText.split('\\n').filter(Boolean)[4]")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    made = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name, page in PAGES.items():
            ctx = browser.new_context(viewport={"width": 1920, "height": 1160}, device_scale_factor=2, locale="en-US")
            pg = ctx.new_page()
            title = open_page(pg, page["id"])
            shot = pg.screenshot()
            if name == "executive":
                # README picture: the whole page without the Publish-to-web frame (top grey strip and the bottom bar), real size
                ctx2 = browser.new_context(viewport={"width": 1920, "height": 1160}, device_scale_factor=1, locale="en-US")
                pg2 = ctx2.new_page()
                open_page(pg2, page["id"])
                README_PICTURE.write_bytes(pg2.screenshot(clip={"x": 0, "y": 8, "width": 1920, "height": 1076}))
                ctx2.close()
            result = pg.evaluate(
                COMPOSE,
                {
                    "shot": base64.b64encode(shot).decode(),
                    "rows": page["rows"],
                    "width": WIDTH,
                    "gap": GAP,
                    "unit": UNIT,
                    "background": "#EEF1F6",
                },
            )
            (OUT / f"{name}.webp").write_bytes(base64.b64decode(result["webp"]))
            (OUT / f"{name}.jpg").write_bytes(base64.b64decode(result["jpg"]))
            made.append(
                {
                    "key": name,
                    "title": page["title"],
                    "pageName": page["id"],
                    "width": result["width"],
                    "height": result["height"],
                }
            )
            print(name, result["width"], result["height"], title)
            assert title == page["title"] or name == "forecast", f"unexpected page title {title!r}"
            ctx.close()
        browser.close()
    commit = subprocess.run(
        ["git", "log", "-1", "--format=%h", "--", "powerbi"], capture_output=True, text=True, cwd=ROOT, check=False
    ).stdout.strip()
    info = {
        "captured": date.today().isoformat(),
        "source": "the public Publish-to-web report, opened with &language=en-US",
        "data_as_of": "Nov 2026 (YTD Oct-Nov 2026); latest official forecast FC Dec-26",
        "powerbi_folder_last_commit": commit,
        "pages": made,
    }
    INFO.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    print("README picture:", README_PICTURE)


if __name__ == "__main__":
    sys.exit(main())
