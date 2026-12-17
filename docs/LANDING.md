# Landing page (Phase 7)

The entry point of the portfolio: `https://www.fpa-portfolio.com/` (until step 13 of `docs/RELEASE.md`: the default Azure host).
Design source: `docs/mockups/landing-v3.html` (dark only, no colour toggle, no footer, no contact line: owner decisions of 2026-12-16).
Code: `apps/landing/` (a small Vite project, vanilla TypeScript). It is built by `deploy-site.yml` and served at `/`; Forecast Studio
is assembled next to it at `/forecast/`.

## Stages (one pull request each)
| Stage | Content | Status |
|---|---|---|
| 7.1 | Scaffold, self-hosted fonts, bundled Lenis, hero with the fan of four drawn previews, real figures, the figures script | built |
| 7.2 | "How it fits" diagram, the pinned tour frame with a real `<video>` slot | built |
| 7.3 | The four tool tiles, hover zoom, the closing "All data is synthetic" line; the "Tools" nav link and the "Skip to the tools" button | built |
| 7.4 | Phone, upright and sideways, with the same "phone" rule as Forecast Studio; the tool "Invoice review" is now called "AI Invoice Studio" everywhere | built |
| 7.5 | `/powerbi/`: the embedded report on laptops, four phone-sized images on phones; the Power BI tile moves there | built |
| 7.6 | The tour video: the 90 s film and its poster in the tour frame | built |

## Rules the page lives by
- **Content-Security-Policy is `default-src 'self'`** (`apps/landing/public/staticwebapp.config.json`): no CDN, no Google Fonts, no inline
  `<style>`, no `style="..."` attribute, no inline script. Fonts (Inter 300 to 700, JetBrains Mono 400 and 500, `@fontsource`) and Lenis are
  bundled by Vite into `/assets/`; font files are never inlined as `data:` (`assetsInlineLimit: 0`). Values that depend on data are
  CSS variables set from JavaScript (`element.style.setProperty`), which the policy allows. `src/site.test.ts` fails the build if any of this breaks.
- **Kept as they were:** all headers except the removed `X-Robots-Tag` (search engines are let in since release; each page has a canonical link to `https://www.fpa-portfolio.com/`), an allow-all `robots.txt`, `prewarm.js` (the deploy workflow
  still puts the API address into it and into the policy), the `/forecast/` navigation fallback. They live in `apps/landing/public/`.
- **`prefers-reduced-motion`:** no smooth scrolling (Lenis is not started), no reveal animation, the hero text fades but does not move or scale,
  the fan stays where it rests, the diagram's dashes stand still.
- **Links to Forecast Studio are relative (`/forecast/`)**, so they work on the default host and on the custom domain.

## The phone layout (7.4)
- **The rule is Forecast Studio's, word for word:** `(max-width:767px), (max-height:500px) and (pointer:coarse)`: a narrow screen, or a touch screen that is short
  (a phone held sideways). A laptop and a tablet are not phones. The CSS (`src/styles/phone.css`) has this one media query and nothing outside it; the code
  (`src/phone.ts`, `PHONE_QUERY`) has the same text; `src/phone.test.ts` fails if either differs from Forecast Studio's `useIsMobile.ts` and `mobile.css`, or if any
  other stylesheet gains a size or touch query. `html{text-size-adjust:100%}` stops iOS from enlarging text when the phone is turned.
- **No scroll-jacking:** on any touch screen (phone or tablet) Lenis is not started, so the native scrolling is kept; the in-page links use the browser's own smooth
  scroll. On a phone the page is plain blocks: nothing is pinned (hero, "How it fits", tour all scroll normally), the "dwell" gap is gone, the hero fan does not
  rise and the tour frame does not grow with the scroll. The layers still lap over each other (rounded top and a shadow), but without sticking.
- **Hero:** tag, name, headline, intro and the two buttons fit at 360 px; below them two large previews (Management report, Forecast Studio) with the key numbers in
  2 x 2 boxes at a readable size (the other two previews are hidden on a phone); the "Scroll" cue sits in the flow under them, so it cannot collide. Sideways, the two previews stand side by side.
- **Diagram:** a second drawing for a phone held upright (`#dia-phone`, 360 x 440): Forecast Studio and AI Invoice Studio (they write) above Azure SQL, Power BI and
  Bank reconciliation (they read) below, lines in the same directions. Both drawings carry the same `data-tool` names, so the status switch dims either. Sideways, the
  laptop drawing is used.
- **Tour:** a full-width 16:9 frame in the flow, with a 62 px play button in the centre (72 px in 7.4; it hid the end of the poster's "Bank reconciliation" label).
- **Tools:** one column (two when sideways); the whole-width buttons are 48 px high; a tap on a preview opens it, a second tap closes it.
- **Touch targets:** every navigation link and button is at least 44 px high. The notch and the home bar are cleared (`env(safe-area-inset-*)`).
- **Also in 7.4:** the CSS guards in `site.test.ts` had been checking empty files since 7.1 (the test setting did not match `?raw` imports); `vite.config.ts` is fixed, so they now read the real stylesheets.

## The /powerbi/ page (7.5)
- **Same script and stylesheet as the landing page** (`powerbi/index.html` loads `/src/main.ts`; `data-page="powerbi"` selects the report code in `src/report.ts`; the
  Vite build has two HTML pages and one stylesheet, `cssCodeSplit: false`). Reason: with a separate script per page, Vite puts the styles the pages share (phone.css among
  them) into a file that loads *before* the page's own, and the laptop rules would then win over the phone rules.
- **Laptop:** same navigation (its links go to `/#data`, `/#tour`, `/#tools`; the landing page then lands exactly where its own in-page links do), a short heading, "Open in a new
  tab ↗", and the public Publish-to-web report in a dark frame, as large as the screen allows without scrolling. The frame's address is set in code, only where the frame is shown.
- **Phone (the same rule as everywhere):** no frame, no request to Power BI. Four pictures (Executive Overview, P&L Analysis, Forecast & Scenarios, Full-Year Outlook), each with
  its name; a tap opens the larger picture; then the big button "Open the interactive report — best on a laptop or turned sideways". Resizing a window from phone to laptop width loads the frame.
- **Headers:** `staticwebapp.config.json` has ONE route rule, `/powerbi*`, that replaces the Content-Security-Policy of that route only: `frame-src https://app.powerbi.com`, no
  Turnstile, `connect-src 'self'`, everything else as before. The global policy, `X-Frame-Options: DENY` and `frame-ancestors 'none'` (nobody can frame our pages) are unchanged.
  **No redirect rule, and never two rules for one route:** Azure ignores a trailing slash and the closing `*` when it compares routes, so `/powerbi` and `/powerbi/` are one route (7.5 shipped with both and the deploy was refused:
  "a rule was already processed with a duplicate route"). `/powerbi*` is documented to match `/powerbi`, `/powerbi/` and the files under it. Without a `trailingSlash` setting Azure serves a folder's
  `index.html` at both `/powerbi` and `/powerbi/` (200, no redirect, so nothing can loop); every link on the site points at `/powerbi/`, and the page uses absolute paths, so both addresses work. The site-wide
  `trailingSlash: auto` would add the redirect but would also change `/forecast`, so it is not used. `src/site.test.ts` fails if two routes are the same after removing the trailing slash and `*`, if a redirect rule
  appears, or if any route other than `/powerbi*` can frame Power BI.
- **The report link** lives in one place, `src/content/report.ts` (with `&language=en-US`; the embed and the new-tab link add `&pageName=` of the Executive Overview, because the
  service otherwise opens the report on the page it was last saved on, today Full-Year Outlook). The Management report tile goes to `/powerbi/` (new tab, like the other live tile).
- **The pictures** (`public/media/powerbi/*.webp` and `.jpg`, 1000 px wide) are made by `tools/capture_powerbi.py`, run by hand when the published report changes: it opens the public link in
  a browser with `&language=en-US` (decimal points, "M" and "k"), and cuts key visuals out of each page. Each picture is unchanged slices of the page stacked under each other; nothing is redrawn.
  What they show: captured **16 Dec 2026**; data to **Nov 2026** (YTD Oct-Nov 2026), latest official forecast FC Dec-26; the `powerbi/` folder's last commit then was `1dfaeae`. The capture details
  are in `src/content/powerbi.json` (written by the script; the page prints the date and the data month under the pictures). The README picture (the whole Executive Overview page, same
  capture, English formats) is `powerbi/docs/screenshots/management-report-executive-overview-en-us.png`.

## Which tools are live
`apps/landing/src/content/tools.ts` is the one place. Each tool has a `status`, `'live'` or `'soon'`. **To switch a tool to live, change that one word** (for
AI Invoice Studio it is `status: 'soon'` on the invoice entry, line 42 of the file). That alone gives its tile the Live pill and the primary button that opens
its address in a new tab, removes the dimming and the "In progress" overlay of the tile, of its preview in the hero fan (and that preview's "In progress" tag),
and of its node and its two lines in the "How it fits" diagram. Title, copy, address and button text are values in the same entry if they need to change
(AI Invoice Studio's address is already set to `/invoices/`; a tool without an address never becomes clickable, even if marked live). A tool that is not live has no link in the page at all.
`src/tools.test.ts` checks this one-line switch, and it was also run in a browser against a scratch copy of the build.

## The tour video
`apps/landing/src/content/video.ts` is the one place to set it. **Since 7.6 it is on:** `/media/tour.mp4` (90 s, 1920 x 1080, H.264 + AAC, voice and music, "fast start": the
index is at the front of the file, so playback starts at once; 27 MB, copied as it came from the film folder, not re-encoded) and `/media/tour-poster.jpg` (the closing frame with the four
tools). `preload="metadata"`, starts on a click, no autoplay, sound on, the browser's own controls once it plays, and at the end it returns to the poster. If `src` is emptied the frame shows the
mockup's placeholder again (play icon and "Video placeholder · the tour will be added later"; the text is in `src/tour.ts` now, not in the HTML). To use another video: put the file in `apps/landing/public/media/` (for example `tour.mp4`,
H.264, 16:9) with a poster image next to it, then set `src`, `type`, `poster` and `title` in that file. The frame then holds a real `<video>`
with the poster, a play button on it, and the browser's own controls once it plays; when it ends it returns to the poster. The policy needs no
change (`media-src` falls back to `default-src 'self'`), and `/media/*` files are excluded from the `/forecast/` navigation fallback.
Subtitles (a `<track>` with a `.vtt` file) are not wired yet: the film has a voice-over and no subtitle file was supplied. Azure serves the file with byte ranges (iPhone Safari needs them); the 4K
versions and the rest of the film folder are not in the repository.

## Where the numbers come from
Every number in the drawn previews is in one committed file, `apps/landing/src/content/figures.json`. It is written by
`apps/landing/tools/refresh_figures.py`, which only runs SELECT statements against the local FinanceHub (same data as Azure) and is run **by hand,
after the monthly roll** (the 1st of the month); nothing at build or deploy time reads a database. The script's docstring lists the source of each figure.

| Preview | Figures | Source |
|---|---|---|
| Management report | Revenue and EBITDA of the last 12 months (LTM) with the change on the 12 months before; cash and headcount at the as-of month end with the change on a year earlier; 12 bars (9 actual months, then 3 months of the forecast Base case) against the Budget line | `rpt.Financials`, `rpt.CashFlow`, `rpt.Headcount`, scenarios Actual, Budget and Forecast - Base. Period label "LTM Nov-26" is the as-of month |
| Forecast Studio | 12 actual months of revenue, the Base forecast for the next 12 months, the Upside to Downside band; New ARR per month (the default of that driver), headcount, EUR/USD | The system cases Base, Upside and Downside, which since milestone 5.0 are the Forecast Studio engine's results with the default drivers (`case_sync.py`); `rpt.RecurringRevenue`, `rpt.Headcount`, `demo.FxRate` |
| AI Invoice Studio | One posted seed invoice: vendor, gross amount, account, coding confidence | `rpt.ApInvoice`, `rpt.ApVendor`, `rpt.ApInvoiceLine`, `rpt.Account`: the first seed invoice in EUR coded with confidence of 90% or more |
| Bank reconciliation | Four open seed invoices; the bank side repeats their amounts (a match means equal amounts) and the fourth has no bank line | `rpt.OpenInvoices` (seed invoices only; visitor uploads are never used) |

Not drawn from data: slider positions, the document lines and the sidebar icons (decoration, as in the mockup). The deltas on the report tiles
are against the same period a year earlier. The Forecast Studio drawing uses the system Base case, not the official version FC Dec-26, so the
three cases come from one source; the two differ by under 2% in revenue.

## Deviations from the mockup (and why)
| Deviation | Reason |
|---|---|
| /powerbi/ (7.5) is not in the mockup; it follows the landing style (nav, tokens, dark frame) | New page, owner's brief |
| The report opens on the Executive Overview (`&pageName=...` added to the public link) | Without it the service opens the page the report was last saved on |
| The page is built with the landing page's script (`data-page`), and the build has one stylesheet | See above (style order) |
| Phone layout (7.4): the mockup's single `max-width:760px` block (two previews, links hidden) is replaced by the full phone layout above, and the nav links stay visible on a phone | The mockup had no phone design beyond the fan; the owner asked for the Forecast Studio rule and a readable page |
| The tool "Invoice review" is "AI Invoice Studio" on the tile, the hero preview bar and the diagram | Owner's decision |
| Google Fonts and the Lenis CDN script replaced by bundled `@fontsource` fonts and the `lenis` package (same version, same settings) | The policy allows `'self'` only |
| `style="..."` attributes became classes or CSS variables set from JavaScript | Same |
| The "Mockup v3 · placeholder visuals" badge and the `claude:search` meta tag are gone | Mockup helpers |
| Dead CSS removed: `.ctrl`, `.chapters`, `.cap` (video controls the new `<video>` slot replaces), `.mock`, `--vh`, `.stage-item`, `.step .body`, `nav .btn` | Unused |
| Hero text block 1080 px wide instead of 900 | At 1440 px the headline wrapped and left "tools." alone on a second line |
| The Forecast Studio forecast line starts at the last actual point | In the mockup the solid and dashed lines had a gap of one month |
| Hero opacity cannot go below 0; the scroll handler runs once per animation frame | Cleaner; same look |
| With reduced motion the hero text no longer moves or scales | The mockup only switched off the fan |
| The reconciliation drawing shows an open invoice with no bank line instead of a bank line with no invoice | The second is not data we have; the first is |
| Navigation and hero buttons list only the sections that exist so far | Each stage adds its own: "Tour" arrived in 7.2; "Tools" and "Skip to the tools" come with 7.3 |
| Diagram: the four flows now run in the direction the data moves (Forecast Studio and AI Invoice Studio into Azure SQL, Azure SQL out to Power BI and the Excel workbook) | In the mockup the two left flows were the wrong way round |
| In-page links scroll to the element's own slot (worked out from the heights of what comes before it), with no extra half screen for the tour | The mockup read the element's current position, which is always 0 for a layer that is pinned, so "How it fits" did nothing from further down; its half-screen hack for the tour is not needed |
| Dead rule `.tour-head{transition:opacity .2s}` and the unused `thead` variable removed | The header was never faded |
| With reduced motion the tour frame stays at full size | The mockup scaled it regardless |
| Tiles: a tap on a preview toggles its open (zoomed) state **only on devices without hover**; the mockup toggled it on every click, so a mouse click left the tile zoomed | Desktop behaviour |
| Tile transitions: entrance and lift keep the mockup's slow ease explicitly | Splitting the stylesheet changed which rule won |
| With reduced motion the tiles do not lift and the previews do not zoom (border and glow still show where you are) | Reduced motion |
| The tools layer has `min-height: 100vh` | On a very tall screen it could be shorter than a screen and the "Tools" link could not scroll it to the top |
| The tiles and the status of the hero fan and diagram are built from `tools.ts` (the mockup had them written three times) | One config value per status |
| The Power BI address ends with `&language=en-US` (the mockup's did not) | The rest of the project uses that form so a Polish browser still shows English formats |
| Forecast Studio links to `/forecast/` instead of the default Azure host | Works on every address of the site |
| Empty wrapper `<div>` in the tools heading removed; the button of a tool that is not live is a `<span>` (was `<a href="#">`) | Nothing to follow, not focusable |
| The video slot: a `<button>` (focusable, named) instead of a decorative `div` once a video is set | Keyboard and screen reader access |
| The page title is "FP&A Portfolio · Tomasz Walczak, Finance Manager" (was "... (mockup)") | The deploy smoke test looks for "FP&A Portfolio" |
