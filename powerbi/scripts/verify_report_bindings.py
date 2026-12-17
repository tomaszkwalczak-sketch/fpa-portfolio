#!/usr/bin/env python
"""
Offline integrity check: every table / column / measure referenced by the report
(visual queries, filters, sort definitions) must exist in the semantic model TMDL.

Usage: python verify_report_bindings.py
"""
import glob
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TMDL = os.path.join(ROOT, "FinancialAnalysis.SemanticModel", "definition", "tables")
PAGES = os.path.join(ROOT, "FinancialAnalysis.Report", "definition", "pages")


def unq(name):
    name = name.strip()
    if name.startswith("'") and name.endswith("'"):
        name = name[1:-1].replace("''", "'")
    return name


def load_model():
    model = {}
    for path in glob.glob(os.path.join(TMDL, "*.tmdl")):
        text = open(path, encoding="utf-8").read()
        m = re.search(r"^table (.+)$", text, re.M)
        table = unq(m.group(1))
        cols = {unq(x) for x in re.findall(r"^\tcolumn (.+?)(?: =.*)?$", text, re.M)}
        meas = {unq(x) for x in re.findall(r"^\tmeasure (.+?) =", text, re.M)}
        model[table] = {"columns": cols, "measures": meas}
    return model


def walk(node, found):
    if isinstance(node, dict):
        for kind in ("Column", "Measure"):
            if kind in node and isinstance(node[kind], dict) and "Property" in node[kind]:
                expr = node[kind].get("Expression", {}).get("SourceRef", {})
                if "Entity" in expr:
                    found.add((kind, expr["Entity"], node[kind]["Property"]))
        for v in node.values():
            walk(v, found)
    elif isinstance(node, list):
        for v in node:
            walk(v, found)


def main():
    model = load_model()
    problems, refs_total, visuals = [], 0, 0
    for path in glob.glob(os.path.join(PAGES, "**", "*.json"), recursive=True):
        if os.path.basename(path) == "pages.json":
            continue
        doc = json.load(open(path, encoding="utf-8"))
        found = set()
        walk(doc, found)
        if os.path.basename(path) == "visual.json":
            visuals += 1
        for kind, ent, prop in found:
            refs_total += 1
            t = model.get(ent)
            if t is None:
                problems.append(f"{path}: unknown table '{ent}'")
            elif kind == "Column" and prop not in t["columns"]:
                problems.append(f"{path}: unknown column {ent}[{prop}]")
            elif kind == "Measure" and prop not in t["measures"]:
                problems.append(f"{path}: unknown measure {ent}[{prop}]")
    print(f"model tables: {len(model)}, measures: {sum(len(t['measures']) for t in model.values())}")
    print(f"visual files scanned: {visuals}, distinct field references checked: {refs_total}")
    if problems:
        print("PROBLEMS:")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print("OK - every referenced table, column and measure exists in the model.")


if __name__ == "__main__":
    main()
