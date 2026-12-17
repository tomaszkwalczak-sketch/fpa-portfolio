"""Compare two regression result files written by run_regression.ps1.

    python scripts/compare_regression.py tests/baseline_legacy.json tests/baseline_new_nosamples.json [--report tests/report.md]

Optional: --allow expected_changes.json  (a JSON file with "may_change": [measure names]). Differences in those measures are reported
as INTENDED changes (value or text) and do not fail the run; any other difference still fails. --changes writes the before/after of every
intended change to a markdown file.

Rules:
  * Numbers must be equal (relative tolerance 1e-9, absolute 1e-6). Any difference fails.
  * Text values (labels, colours) may differ only by culture formatting (decimal and thousands separators,
    pl-PL vs en-US). Every text difference is listed; a difference that is more than separators fails.
  * Scenario rows of type "Version" may be added once the sample versions are loaded (query 19 only).
Exit code 0 = no failing difference, 1 = at least one.
"""
import argparse
import json
import math
import re
import sys

SEPARATORS = re.compile(r"(?<=\d)[   ,.](?=\d)")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def same_number(a, b):
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-6)
    return a == b


def is_text(v):
    return isinstance(v, str)


def culture_only(a, b):
    return SEPARATORS.sub("", a) == SEPARATORS.sub("", b)


def measure_of(column):
    """Curated column '[Revenue (ytd)]' -> 'Revenue (ytd)'."""
    return column[1:-1] if column.startswith("[") and column.endswith("]") else column


def compare(a, b, allowed=frozenset()):
    fails, text_sep, text_other, expected = [], [], [], []
    intended = {}      # measure -> list of "where: before -> after"
    checked = 0

    def note(measure, where, x, y):
        intended.setdefault(measure, []).append(f"{where}: {x!r} -> {y!r}")

    for name, qa in a["curated"].items():
        qb = b["curated"].get(name)
        if qb is None:
            fails.append(f"curated {name}: missing in the second file")
            continue
        if qa["columns"] != qb["columns"]:
            fails.append(f"curated {name}: columns differ {qa['columns']} vs {qb['columns']}")
            continue
        k = qa["keys"]
        ra = {tuple(r[:k]): r for r in qa["rows"]}
        rb = {tuple(r[:k]): r for r in qb["rows"]}
        def only_allowed(row, cols=qa["columns"][k:], k=k):
            """A row that exists on one side only is an intended change when every value in it belongs to an allowed measure."""
            return all(v is None or measure_of(c) in allowed for c, v in zip(cols, row[k:]))

        for key in sorted(set(ra) - set(rb), key=str):
            if allowed and only_allowed(ra[key]):
                for c, v in zip(qa["columns"][k:], ra[key][k:]):
                    if v is not None:
                        note(measure_of(c), f"{name} {key}", v, None)
            else:
                fails.append(f"curated {name}: row {key} only in the first file")
        for key in sorted(set(rb) - set(ra), key=str):
            if name == "19_scenario_rows" and rb[key][1] == "Version":
                expected.append(f"curated {name}: new version row {key}")
            elif allowed and only_allowed(rb[key]):
                for c, v in zip(qa["columns"][k:], rb[key][k:]):
                    if v is not None:
                        note(measure_of(c), f"{name} {key}", None, v)
            else:
                fails.append(f"curated {name}: row {key} only in the second file")
        for key in sorted(set(ra) & set(rb), key=str):
            for col, x, y in zip(qa["columns"][k:], ra[key][k:], rb[key][k:]):
                checked += 1
                if is_text(x) or is_text(y):
                    if x != y:
                        if measure_of(col) in allowed:
                            note(measure_of(col), f"{name} {key}", x, y)
                        else:
                            (text_sep if is_text(x) and is_text(y) and culture_only(x, y) else text_other).append(
                                f"curated {name} {key} {col}: {x!r} -> {y!r}")
                elif not same_number(x, y):
                    if measure_of(col) in allowed:
                        note(measure_of(col), f"{name} {key}", x, y)
                    else:
                        fails.append(f"curated {name} {key} {col}: {x!r} -> {y!r}")

    for ctx, ma in a["sweep"].items():
        mb = b["sweep"].get(ctx)
        if mb is None:
            fails.append(f"sweep {ctx}: missing in the second file")
            continue
        for m, x in ma.items():
            if m not in mb:
                fails.append(f"sweep {ctx} / {m}: missing in the second file")
                continue
            y = mb[m]
            checked += 1
            if is_text(x) or is_text(y):
                if x != y:
                    if m in allowed and not (is_text(x) and is_text(y) and culture_only(x, y)):
                        note(m, f"sweep {ctx}", x, y)
                    else:
                        (text_sep if is_text(x) and is_text(y) and culture_only(x, y) else text_other).append(
                            f"sweep {ctx} / {m}: {x!r} -> {y!r}")
            elif not same_number(x, y):
                if m in allowed:
                    note(m, f"sweep {ctx}", x, y)
                else:
                    fails.append(f"sweep {ctx} / {m}: {x!r} -> {y!r}")
    return checked, fails, text_sep, text_other, expected, intended


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("first")
    ap.add_argument("second")
    ap.add_argument("--report", help="write the full list of differences to this markdown file")
    ap.add_argument("--allow", help="JSON file with the measures that may change (key may_change)")
    ap.add_argument("--changes", help="write the before/after of every intended change to this markdown file")
    args = ap.parse_args()
    a, b = load(args.first), load(args.second)
    allowed = frozenset()
    if args.allow:
        with open(args.allow, encoding="utf-8") as f:
            allowed = frozenset(json.load(f)["may_change"])
    checked, fails, text_sep, text_other, expected, intended = compare(a, b, allowed)

    lines = [
        f"# Regression comparison: {args.first} vs {args.second}", "",
        f"- first: partitions `{a['meta'].get('partition_schemas')}`, culture `{a['meta'].get('culture')}`",
        f"- second: partitions `{b['meta'].get('partition_schemas')}`, culture `{b['meta'].get('culture')}`",
        f"- values compared: {checked}",
        f"- errors while running (first / second): {len(a['errors'])} / {len(b['errors'])}",
        f"- **number differences (fail): {len(fails)}**",
        f"- text differences, separators only (pl-PL vs en-US): {len(text_sep)}",
        f"- text differences, other (fail): {len(text_other)}",
        f"- expected additions (sample versions): {len(expected)}",
        f"- **intended changes: {len(intended)} measures changed** (of {len(allowed)} allowed to change)", ""]
    for title, items in (("Number differences", fails), ("Text differences: other", text_other),
                         ("Text differences: culture separators only", text_sep), ("Expected additions", expected)):
        if items:
            lines += [f"## {title}", ""] + [f"- {i}" for i in items] + [""]
    if intended:
        lines += ["## Intended changes (measure: number of changed values, first example)", ""]
        for m in sorted(intended):
            lines.append(f"- `{m}`: {len(intended[m])} values, e.g. {intended[m][0]}")
        lines.append("")
    report = "\n".join(lines)
    if args.changes:
        with open(args.changes, "w", encoding="utf-8", newline="\n") as f:
            f.write("# Intended changes\n\n")
            for m in sorted(intended):
                f.write(f"## {m} ({len(intended[m])} values)\n\n")
                f.writelines(f"- {x}\n" for x in intended[m])
                f.write("\n")
    if args.report:
        with open(args.report, "w", encoding="utf-8", newline="\n") as f:
            f.write(report)
    head = report.split("## ")[0]
    print(head)
    for title, items in (("FAIL number", fails), ("FAIL text", text_other)):
        for i in items[:25]:
            print(f"  {title}: {i}")
        if len(items) > 25:
            print(f"  ... and {len(items) - 25} more ({title})")
    sys.exit(1 if (fails or text_other or a["errors"] or b["errors"]) else 0)


if __name__ == "__main__":
    main()
