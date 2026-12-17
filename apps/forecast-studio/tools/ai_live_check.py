"""A few small real calls to Claude through the app's own client (milestone 4.8). It costs money: about one US cent per run.

    apps/forecast-studio/api/.venv/Scripts/python apps/forecast-studio/tools/ai_live_check.py [--all-models]
    apps/forecast-studio/api/.venv/Scripts/python apps/forecast-studio/tools/ai_live_check.py --scenario "EMEA churn up 2 points"

--commentary SELECTED:COMPARE and --bridge FROM:TO (repeatable) send the real P&L commentary and bridge summary requests on the
database in FINANCEHUB_CONN, and print the text, or why the checker refused it.

--scenario (repeatable) sends the real AI-scenario request with the drivers of the database in FINANCEHUB_CONN and prints what the
code made of the answer, the prompt-injection case of FS-52 included.

The key is read from Key Vault with your `az login` into this process's memory only: never printed, logged, put on a command line,
set as an environment variable or saved. The budget is replaced by a counter here (nothing is written to a database);
without --scenario the facts are made up.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))

from app import ai_budget, ai_client, db, settings  # noqa: E402
from app.ai_verify import Fact, check  # noqa: E402

VAULT, SECRET = "kv-fpa-e6054", "anthropic-api-key"
FACTS = {
    "eb_d": Fact("eb_d", "ebitda", ("€410K", "8.4%"), ("ebitda",), change=-1),
    "pay_d": Fact("pay_d", "payroll", ("€650K",), ("payroll",), change=1, effect=-1),
    "rev_d": Fact("rev_d", "revenue", ("€240K",), ("revenue",), change=1),
}
SYSTEM = (
    "You write one short sentence for a finance page about a made-up company. Use only the figures given, written exactly as given. "
    "Cite the ids of the facts you used. Say the direction in words, never with a plus or minus sign."
)
USER = (
    "Facts against Budget: eb_d: EBITDA is lower by €410K (8.4%). pay_d: payroll cost is higher by €650K. "
    "rev_d: revenue is higher by €240K. Why is EBITDA different from Budget?"
)


class Item(BaseModel):
    text: str
    facts: list[str]


class Reply(BaseModel):
    items: list[Item]


def read_key() -> str:
    az = shutil.which("az")
    if not az:
        raise SystemExit("The Azure CLI (az) was not found.")
    done = subprocess.run(
        [az, "keyvault", "secret", "show", "--vault-name", VAULT, "--name", SECRET, "--query", "value", "-o", "tsv"],
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0 or not done.stdout.strip():
        raise SystemExit(f"Could not read the secret (az exit code {done.returncode}). Are you signed in with `az login`?")
    return done.stdout.strip()


def scenarios(texts: list[str], costs: list[float], connection) -> int:
    from app import ai_scenario, context, textfilter  # noqa: PLC0415

    real = db.connection
    db.connection = connection
    context_now = context.get()
    db.connection = lambda: contextlib.nullcontext()
    failed = 0
    for text in texts:
        text = textfilter.clean(text, "description", 500)
        print()
        print(f"request: {text}")
        try:
            proposal = ai_client.ask(
                "scenario",
                session_id="live-check",
                network="live-check",
                system=ai_scenario.SYSTEM,
                user=ai_scenario.user_message(context_now.history, context_now.defaults, text),
                answer=ai_scenario.Proposal,
            )
        except ai_client.Unavailable as exc:
            failed += exc.reason == "error"
            print("  unavailable:", exc.reason)
            continue
        applied = ai_scenario.apply(context_now.history, context_now.defaults, proposal, text, "AI scenario 1")
        for line in applied.changes:
            print(f"  change : {line.label} | {line.before} -> {line.after} | {line.months or ''} | {line.reason or '(no reason shown)'}")
        for what, why in applied.ignored:
            print(f"  ignored: {what} | {why}")
        for note in applied.notes:
            print(f"  note   : {note}")
    db.connection = real
    print()
    print(f"calls priced: {len(costs)}, total ${sum(costs):.5f}")
    return 1 if failed else 0


def writings(commentaries: list[str], bridges: list[str], costs: list[float], connection) -> int:
    from app import commentary, context, scenarios_api  # noqa: PLC0415
    from app.pl_api import compute_pl  # noqa: PLC0415
    from app.schemas import ScenariosRequest  # noqa: PLC0415

    real = db.connection
    db.connection = connection
    now = context.get()
    asked = []
    for pair in commentaries:
        selected, compare = pair.split(":")
        table = compute_pl(
            now, selected=selected, drivers=None, overrides={}, custom=[], adjustments=[], view="fn", compare=compare
        ).table
        asked.append(("commentary", commentary.pl_writing(table, now.history.dims, compare), commentary.SYSTEM_COMMENTARY,
                      commentary.Commentary, commentary.check_commentary))  # fmt: skip
    for pair in bridges:
        start, to = pair.split(":")
        drawn = scenarios_api.build(now, ScenariosRequest(fromId=start, toId=to)).bridge
        asked.append(("bridge", commentary.bridge_writing(drawn, now.history.months), commentary.SYSTEM_BRIDGE, commentary.Summary,
                      commentary.check_summary))  # fmt: skip
    db.connection = lambda: contextlib.nullcontext()
    failed = 0
    for feature, writing, system, answer, rule in asked:
        print()
        print(f"{feature}: {writing.basis}")

        def judged(a, rule=rule, writing=writing):
            problems = rule(a, writing)
            for p in problems:
                print("  refused:", p.message, "| in:", a.model_dump_json())
            return problems

        try:
            reply = ai_client.ask(
                feature,
                session_id="live-check",
                network="live-check",
                system=system,
                user=commentary.user_message(writing),
                answer=answer,
                check=judged,
            )
        except ai_client.Unavailable as exc:
            failed += 1
            causes = [exc.__cause__, getattr(exc.__cause__, "__cause__", None)]  # the kinds only: a message could quote a header
            print("  unavailable:", exc.reason, [type(c).__name__ for c in causes if c])
            continue
        for line in [b.text for b in reply.bullets] if feature == "commentary" else [reply.sentence]:
            print("  *", line)
    db.connection = real
    print()
    print(f"calls priced: {len(costs)}, total ${sum(costs):.5f}")
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", action="append", help="a description to turn into driver changes (repeatable)")
    parser.add_argument("--commentary", action="append", help="SELECTED:COMPARE of the P&L, for example base:budget (repeatable)")
    parser.add_argument("--bridge", action="append", help="FROM:TO of the EBITDA bridge, for example base:down (repeatable)")
    parser.add_argument("--all-models", action="store_true", help="also try the bridge sentence on Opus 5.5 and Haiku 5.5")
    options = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)

    key = read_key()
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "ANTHROPIC_LOG"):
        os.environ.pop(name, None)  # only the key from the vault, only the real address
    settings.anthropic_api_key = lambda: key
    costs: list[float] = []
    ai_budget.reserve = lambda *args, **kwargs: len(costs)
    ai_budget.settle = lambda conn, usage_id, tokens_in, tokens_out, cost: costs.append(cost)
    if options.scenario:
        settings.load_env()
        return scenarios(options.scenario, costs, db.connection)
    if options.commentary or options.bridge:
        settings.load_env()
        return writings(options.commentary or [], options.bridge or [], costs, db.connection)
    db.connection = lambda: contextlib.nullcontext()

    calls = [("scenario", None), ("commentary", None), ("bridge", None)]
    if options.all_models:
        calls += [("bridge", "claude-opus-5-5"), ("bridge", "claude-haiku-5-5")]
    failed = 0
    for feature, model in calls:
        if model:
            os.environ[f"AI_MODEL_{feature.upper()}"] = model
        try:
            reply = ai_client.ask(
                feature,
                session_id="live-check",
                network="live-check",
                system=SYSTEM,
                user=USER,
                answer=Reply,
                check=lambda r: check([(i.text, i.facts) for i in r.items], FACTS),
            )
            print("  answer:", json.dumps([i.model_dump() for i in reply.items], ensure_ascii=False))
        except ai_client.Unavailable as exc:
            failed += exc.reason == "error"
            print("  unavailable:", exc.reason)
            body = getattr(exc.__cause__, "body", None)
            if body:
                print("  API said:", json.dumps(body, ensure_ascii=False).replace(key, "***")[:600])
        finally:
            if model:
                del os.environ[f"AI_MODEL_{feature.upper()}"]
    print(f"calls priced: {len(costs)}, total ${sum(costs):.5f}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
