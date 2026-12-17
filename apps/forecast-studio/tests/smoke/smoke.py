"""Smoke test after a deploy (docs/DEPLOYMENT.md section 7, acceptance item FS-00). Standard library only, so a CI runner needs no install.

    python smoke.py --api https://<api host> [--site https://<static web app host> | --origin https://<site host>] [--max-seconds 240]

API checks (always):   /health answers 200 (a cold start may take a while); /bootstrap holds a real as-of month and non-zero revenue;
                       a foreign origin gets no CORS header.
Session checks (always): /calculate without a token, or with a made-up one, answers 401; /session without a Turnstile token answers 422.
Pages (4.1b, with the test secret): /context, the draft (save and read back), /pl and the Excel export answer correctly.
Turnstile (--turnstile test|real, 4.1a): "test" = the Key Vault secret is Cloudflare's test secret, so its dummy token must open a
                       session, and the run then measures /calculate (20 calls: p50 and p95, target p95 under 300 ms);
                       "real" = the real secret is in place, so the dummy token must be refused with 403. Without the flag the
                       Turnstile checks are skipped (a session start counts against 5 per hour per address).
CORS check (--origin, or --site): the origin of the site may call the API (simple request and preflight).
Site checks (--site):  /forecast/ serves the app root
                       with assets under /forecast/assets/; /forecast/pl (a deep link) serves it too; the Content-Security-Policy header
                       has every directive and this API's address; the bundle holds the address of this API; / still shows the landing page
                       and its pre-warm script calls this API;
                       robots.txt allows indexing, the pages carry no noindex meta tag, no X-Robots-Tag header is sent,
                       and / and /forecast/ name their canonical link.
The whole run is limited to --max-seconds (owner rule: no waiting step longer than 5 minutes). Exit code 0 = all passed.
"""

from __future__ import annotations

import argparse
import calendar
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

PREFIX = "/api/forecast"
START = time.monotonic()
FAILED: list[str] = []


def left(max_seconds: float) -> float:
    return max_seconds - (time.monotonic() - START)


def request(
    url: str, method: str = "GET", headers: dict | None = None, timeout: float = 30, body: dict | None = None
) -> tuple[int, dict, bytes]:
    headers = dict(headers or {})
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, method=method, headers=headers, data=data)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:  # noqa: S310 (https only, checked in main)
            return response.status, {k.lower(): v for k, v in response.headers.items()}, response.read()
    except urllib.error.HTTPError as error:
        return error.code, {k.lower(): v for k, v in error.headers.items()}, error.read()


def retry(label: str, probe, max_seconds: float, wait: float = 5.0):
    """Call probe() until it returns without raising, or the time is up. The last error is reported."""
    error: Exception | None = None
    while True:
        try:
            return probe()
        except Exception as exc:  # noqa: BLE001 (a failed probe is the normal reason to retry)
            error = exc
        if left(max_seconds) <= wait:
            raise AssertionError(f"{label}: {error}")
        time.sleep(wait)


def check(name: str, fn) -> None:
    try:
        detail = fn()
        print(f"PASS  {name}" + (f"  ({detail})" if detail else ""))
    except Exception as exc:  # noqa: BLE001
        FAILED.append(name)
        print(f"FAIL  {name}: {exc}")


def json_of(body: bytes) -> dict:
    return json.loads(body.decode("utf-8"))


def origin_of(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def api_checks(api: str, origin: str | None, max_seconds: float) -> None:
    def health():
        def probe():
            status, _, body = request(f"{api}{PREFIX}/health", timeout=min(60, max(5, left(max_seconds))))
            assert status == 200, f"HTTP {status}"
            assert json_of(body).get("status") == "ok", "status is not ok"
            return json_of(body)

        data = retry("health", probe, max_seconds)
        return f"engine {data.get('engineVersion')}, {time.monotonic() - START:.0f} s after the start"

    check("API /health answers 200", health)

    def bootstrap():
        def probe():
            status, _, body = request(f"{api}{PREFIX}/bootstrap", timeout=min(60, max(5, left(max_seconds))))
            assert status == 200, f"HTTP {status}: {body[:200]!r}"
            return json_of(body)

        data = retry("bootstrap", probe, max_seconds, wait=10)
        assert re.fullmatch(r"\d{4}-\d{2}", data["asOfMonth"]), f"asOfMonth {data['asOfMonth']!r}"
        year, month = int(data["asOfMonth"][:4]), int(data["asOfMonth"][5:])
        last_day = date(year, month, calendar.monthrange(year, month)[1]).isoformat()
        assert data["asOfDate"] == last_day, "asOfDate is not that month's last day"
        assert data["lastActualRevenue"] > 0, "revenue is not above zero"
        assert data["syntheticData"] is True, "the synthetic-data flag is missing"
        return f"as-of {data['asOfMonth']}, last actual revenue {data['lastActualRevenue']:,.0f} EUR"

    check("API /bootstrap: as-of month and revenue from the database", bootstrap)

    def foreign_origin():
        _, headers, _ = request(f"{api}{PREFIX}/health", headers={"Origin": "https://evil.example"})
        assert "access-control-allow-origin" not in headers, "a foreign origin got a CORS header"

    check("CORS: a foreign origin is not allowed", foreign_origin)

    if origin:

        def own_origin():
            _, headers, _ = request(f"{api}{PREFIX}/bootstrap", headers={"Origin": origin})
            assert headers.get("access-control-allow-origin") == origin, f"got {headers.get('access-control-allow-origin')!r}"
            status, pre, _ = request(
                f"{api}{PREFIX}/bootstrap",
                method="OPTIONS",
                headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
            )
            assert status == 200 and pre.get("access-control-allow-origin") == origin, f"preflight HTTP {status}"
            return origin

        check("CORS: the site's own origin is allowed (request and preflight)", own_origin)


DUMMY_TURNSTILE_TOKEN = "XXXX.DUMMY.TOKEN.XXXX"  # Cloudflare's documented dummy token: only the test secret accepts it


def session_checks(api: str, turnstile: str | None, max_seconds: float) -> None:
    def no_token():
        status, _, body = request(f"{api}{PREFIX}/calculate", method="POST", body={})
        assert status == 401, f"HTTP {status}"
        assert json_of(body).get("code") == "session_required", f"code {json_of(body).get('code')!r}"
        status, _, _ = request(f"{api}{PREFIX}/calculate", method="POST", body={}, headers={"Authorization": "Bearer not-a-session"})
        assert status == 401, f"made-up token: HTTP {status}"

    check("/calculate needs a session (no token or a made-up token: 401)", no_token)

    def no_turnstile_token():
        status, _, _ = request(f"{api}{PREFIX}/session", method="POST", body={})
        assert status == 422, f"HTTP {status}"

    check("/session without a Turnstile token is refused (422)", no_turnstile_token)

    if turnstile is None:
        return

    def start() -> tuple[int, bytes]:
        status, _, body = request(f"{api}{PREFIX}/session", method="POST", body={"turnstileToken": DUMMY_TURNSTILE_TOKEN}, timeout=60)
        return status, body

    if turnstile == "real":

        def refused():
            status, body = start()
            assert status == 403, f"HTTP {status}: the dummy token must be refused when the real secret is in place"
            return "the dummy token is refused"

        check("Turnstile (real secret): the dummy token is refused (403)", refused)
        return

    token: list[str] = []

    def open_session():
        status, body = start()
        assert status == 200, f"HTTP {status}: {body[:200]!r} (is the Key Vault secret Cloudflare's test secret?)"
        token.append(json_of(body)["sessionToken"])

    check("Turnstile (test secret): the dummy token opens a session", open_session)
    if not token:
        return
    auth = {"Authorization": f"Bearer {token[0]}"}

    def defaults():
        status, _, body = request(f"{api}{PREFIX}/drivers/default", headers=auth, timeout=60)
        assert status == 200, f"HTTP {status}: {body[:200]!r}"
        data = json_of(body)
        assert len(data["regions"]) >= 2 and data["deals"] == [], "the default drivers look wrong"

    check("/drivers/default returns the drivers derived from the database", defaults)

    timings: list[float] = []
    server: list[float] = []

    def calculate():
        for _ in range(20):
            began = time.monotonic()
            status, headers, body = request(f"{api}{PREFIX}/calculate", method="POST", body={}, headers=auth, timeout=60)
            timings.append((time.monotonic() - began) * 1000)
            match = re.search(r"dur=([0-9.]+)", headers.get("server-timing", ""))
            assert match, "the API sent no Server-Timing header"
            server.append(float(match.group(1)))
            assert status == 200, f"HTTP {status}: {body[:200]!r}"
        data = json_of(body)
        assert len(data["months"]) == 12 and [s["id"] for s in data["scenarios"]][:3] == ["base", "up", "down"]
        k = {s["id"]: s["kpis"] for s in data["scenarios"]}
        assert k["base"]["revenue"] > 0 and k["up"]["revenue"] > k["base"]["revenue"] > k["down"]["revenue"], "scenario order is wrong"
        trip, own = sorted(timings), sorted(server)
        # the target (FORECAST_STUDIO.md section 9) is for the API's own time; the round trip also holds the network, which depends on
        # where the test runs (a GitHub runner is far from Sweden Central), so it is reported, not judged
        assert own[18] < 300, f"the API's own p95 is {own[18]:.0f} ms (target 300 ms)"  # 18 = index of the 19th of 20
        return (
            f"as-of {data['asOf']}, base revenue {k['base']['revenue']:,.0f} EUR; 20 calls: the API's own time p50 {own[10]:.0f} ms, "
            f"p95 {own[18]:.0f} ms; round trip p50 {trip[10]:.0f} ms, p95 {trip[18]:.0f} ms (includes the network and a new TLS connection)"
        )

    check("/calculate returns three scenarios and is fast (20 calls)", calculate)

    def context():
        status, _, body = request(f"{api}{PREFIX}/context", headers=auth, timeout=60)
        assert status == 200, f"HTTP {status}: {body[:200]!r}"
        data = json_of(body)
        assert len(data["months"]) == 12 and len(data["histMonths"]) == 12, "the context does not hold 12 + 12 months"
        assert len(data["budget"]["series"]["revenue"]) == 24 and data["actual"]["series"]["revenue"][-1] > 0, "the series look wrong"
        published = (data["lastPublished"] or {}).get("name")
        return f"as-of {data['asOf']}, draft {data['draftLabel']} (stored as {data['draftName']}), last published {published}"

    check("/context returns the actual, budget and last published series", context)

    def draft():
        body = {"adjustments": [], "ui": {"selected": "base", "stepsDone": ["pl"], "bannerDismissed": True}}
        status, _, raw = request(f"{api}{PREFIX}/drafts/current", method="PUT", body=body, headers=auth, timeout=60)
        assert status == 200, f"PUT HTTP {status}: {raw[:200]!r}"
        status, _, raw = request(f"{api}{PREFIX}/drafts/current", headers=auth, timeout=60)
        back = json_of(raw)
        assert status == 200 and back["exists"] is True, f"GET HTTP {status}: {raw[:200]!r}"
        assert back["ui"]["stepsDone"] == ["pl"] and back["ui"]["bannerDismissed"] is True, "the draft did not come back as saved"

    check("the draft saves and reads back", draft)

    def pl():
        status, _, raw = request(f"{api}{PREFIX}/pl", method="POST", body={}, headers=auth, timeout=60)
        assert status == 200, f"HTTP {status}: {raw[:200]!r}"
        data = json_of(raw)
        ids = [r["id"] for r in data["rows"]]
        assert {"rev", "gp", "opex", "eb"} <= set(ids) and len(data["months"]) == 12, "the P&L rows look wrong"
        return f"{len(ids)} rows, compared with {data['compareName']} over {len(data['compareMonths'])} of 12 months"

    check("/pl returns the P&L with the budget comparison", pl)

    def export():
        status, headers, raw = request(f"{api}{PREFIX}/export/pl.xlsx?fold=A&open=rev", headers=auth, timeout=60)
        assert status == 200, f"HTTP {status}: {raw[:200]!r}"
        assert raw[:2] == b"PK", "the Excel export is not a workbook"
        assert "spreadsheetml" in headers.get("content-type", ""), f"content type {headers.get('content-type')!r}"
        return f"{len(raw):,} bytes"

    check("the Excel export returns a workbook", export)


def site_checks(api: str, site: str, max_seconds: float) -> None:
    def app_page():
        def probe():
            status, headers, body = request(f"{site}/forecast/")
            assert status == 200, f"HTTP {status}"
            html = body.decode("utf-8")
            assert 'id="root"' in html, "no app root element"
            scripts = re.findall(r'src="(/forecast/assets/[^"]+\.js)"', html)
            assert scripts, "no script under /forecast/assets/"
            assert 'name="robots"' not in html, "a robots meta tag is still on /forecast/"
            canonical = '<link rel="canonical" href="https://www.fpa-portfolio.com/forecast/"'
            assert canonical in html, "the canonical link is missing on /forecast/"
            return scripts[0], headers

        return retry("/forecast/", probe, max_seconds, wait=10)

    script_path: list[str] = []
    page_headers: list[dict] = []

    def page():
        path, headers = app_page()
        script_path.append(path)
        page_headers.append(headers)
        return path

    check("/forecast/ serves the app (root element, assets under /forecast/)", page)

    def security_headers():
        assert page_headers, "the page check failed"
        assert page_headers[0].get("x-content-type-options") == "nosniff", "X-Content-Type-Options is missing"
        assert page_headers[0].get("x-frame-options") == "DENY", "X-Frame-Options is missing"
        assert "noindex" not in page_headers[0].get("x-robots-tag", ""), "X-Robots-Tag: noindex is still sent"

    check("the site sends its security headers", security_headers)

    def csp():
        assert page_headers, "the page check failed"
        policy = page_headers[0].get("content-security-policy", "")
        assert policy, "the Content-Security-Policy header is missing"
        assert "__API_ORIGIN__" not in policy, "the API address was not put into the policy"
        wanted = [
            "script-src 'self' https://challenges.cloudflare.com",
            "frame-src https://challenges.cloudflare.com",
            f"connect-src 'self' {api}",
            "img-src 'self' data:",
            "font-src 'self'",
            "style-src 'self'",
            "object-src 'none'",
            "base-uri 'self'",
            "frame-ancestors 'none'",
        ]
        missing = [w for w in wanted if w not in policy]
        assert not missing, f"the policy lacks: {missing}"
        assert "unsafe-inline" not in policy and "unsafe-eval" not in policy, "the policy allows inline or eval code"

    check("the Content-Security-Policy has every directive and this API's address", csp)

    def deep_link():
        def probe():
            status, _, body = request(f"{site}/forecast/pl")
            assert status == 200, f"HTTP {status}"
            assert b'id="root"' in body, "a deep link does not serve the app"

        retry("/forecast/pl", probe, max_seconds, wait=10)

    check("a deep link (/forecast/pl) serves the app (navigation fallback)", deep_link)

    def bundle():
        assert script_path, "the page check failed"
        status, _, body = request(f"{site}{script_path[0]}")
        assert status == 200, f"HTTP {status}"
        assert api.encode() in body, "the bundle does not contain the address of this API"
        return "the bundle calls this API"

    check("the web bundle points at this API", bundle)

    def landing():
        def probe():
            status, _, body = request(f"{site}/")
            assert status == 200, f"HTTP {status}"
            assert b"FP&amp;A Portfolio" in body, "the landing page is not at /"
            assert b'name="robots"' not in body, "a robots meta tag is still on /"
            assert b'<link rel="canonical" href="https://www.fpa-portfolio.com/">' in body, "the canonical link is missing on /"
            # the built page (Phase 7) loads its script, styles and fonts from /assets/ on this site: each must be a real file, not the app
            page = body.decode("utf-8", "replace")
            assets = re.findall(r'(?:src|href)="(/assets/[^"]+\.(?:js|css))"', page)
            kinds = {asset.rsplit(".", 1)[1] for asset in assets}
            assert kinds == {"js", "css"}, "the landing page lists no script or no stylesheet"
            for asset in assets:
                status, _, content = request(f"{site}{asset}")
                assert status == 200 and not content.lstrip().startswith(b"<"), f"{asset}: HTTP {status}, not a script or stylesheet"

        retry("/", probe, max_seconds, wait=10)

    check("/ serves the landing page (indexable, with its canonical link) and its script and styles", landing)

    def prewarm():
        def probe():
            status, _, body = request(f"{site}/prewarm.js")
            assert status == 200, f"HTTP {status}"
            assert api.encode() in body and b"__API_ORIGIN__" not in body, "the pre-warm script does not call this API"

        retry("/prewarm.js", probe, max_seconds, wait=10)

    check("the landing page's pre-warm script calls this API", prewarm)

    def robots():
        def probe():
            status, _, body = request(f"{site}/robots.txt")
            assert status == 200, f"HTTP {status}"
            assert not re.search(rb"(?im)^\s*disallow:\s*/\s*$", body), "robots.txt still disallows everything"

        retry("/robots.txt", probe, max_seconds, wait=10)

    check("/robots.txt returns 200 and does not disallow the site", robots)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", required=True, help="address of the API, no trailing slash")
    parser.add_argument("--site", help="address of the Static Web App, no trailing slash")
    parser.add_argument("--origin", help="the site's origin, for the CORS check only (implied by --site)")
    parser.add_argument("--turnstile", choices=("test", "real"), help="which Turnstile secret is in Key Vault (see the top of this file)")
    parser.add_argument("--max-seconds", type=float, default=240)
    args = parser.parse_args()
    api, site = args.api.rstrip("/"), (args.site.rstrip("/") if args.site else None)
    origin = origin_of(site) if site else (origin_of(args.origin) if args.origin else None)
    for url in filter(None, (api, site, origin)):
        host = urllib.parse.urlsplit(url).hostname
        if not url.startswith("https://") and host not in ("localhost", "127.0.0.1"):
            print(f"Refusing {url}: only https addresses (or localhost) are tested.")
            return 2
    api_checks(api, origin, args.max_seconds)
    session_checks(api, args.turnstile, args.max_seconds)
    if site:
        site_checks(api, site, args.max_seconds)
    print(f"{'FAILED: ' + ', '.join(FAILED) if FAILED else 'All checks passed'} in {time.monotonic() - START:.0f} s")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
