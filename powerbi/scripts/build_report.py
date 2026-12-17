#!/usr/bin/env python
"""
Deterministic PBIR generator for the FinancialAnalysis report (SYNTHETIC demo data).

Writes the custom theme, five report pages and all visuals into
FinancialAnalysis.Report/definition. Re-running regenerates the pages from scratch
(existing page folders are replaced); the report binding and project shell are left alone.

Design identity: "Executive Ledger" - calm light canvas, navy header band with a gold hairline,
white rounded tiles, one blue/teal data palette with green/red reserved for variance.
"""
import copy
import hashlib
import json
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REPORT = os.path.join(ROOT, "FinancialAnalysis.Report")
DEFN = os.path.join(REPORT, "definition")
RES = os.path.join(REPORT, "StaticResources", "RegisteredResources")

SCHEMA_VC = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.9.0/schema.json"
SCHEMA_PAGE = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json"
SCHEMA_PAGES = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.1.0/schema.json"
THEME_NAME = "ExecutiveLedger-7c41a9e2.json"

# ----------------------------------------------------------------------------- palette
INK = "#0B1F3A"      # header band, primary text on tiles
BLUE = "#1E4E8C"     # actual
TEAL = "#12A6A6"     # forecast / accent
GREY = "#A9B4C6"     # budget
LGREY = "#C9D1DE"    # prior year
GOLD = "#F2B134"     # hairline / selected tab
POS = "#1E9E6A"
NEG = "#D64545"
UPS = "#2E9E6B"
DOWN = "#E08A2E"
TEXT = "#1D2939"
TEXT2 = "#667085"
CANVAS = "#EEF1F6"
CARD = "#FFFFFF"
BORDER = "#DFE4EC"
GRID = "#E7EBF1"
FONT = "Segoe UI"
FONT_SB = "Segoe UI Semibold"

W, H = 1920, 1080
MARGIN = 32
CONTENT_W = W - 2 * MARGIN   # 1856
GAP = 24

# ----------------------------------------------------------------------------- expression helpers
def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


class Dyn:
    """Text taken from a text measure (follows the as-of month) instead of a fixed string."""

    def __init__(self, table, measure):
        self.table, self.measure = table, measure

    def __str__(self):
        return self.measure


def text_prop(t):
    """Property value for a text setting: a literal for a string, a measure expression for Dyn."""
    if isinstance(t, Dyn):
        return {"expr": mea_expr(t.table, t.measure)}
    return s(t)


def s(t):
    return lit("'" + str(t).replace("'", "''") + "'")


def n(v):
    return lit(f"{v}D")


def i(v):
    return lit(f"{v}L")


def b(v):
    return lit("true" if v else "false")


def clr(hexv):
    return {"solid": {"color": {"expr": {"Literal": {"Value": f"'{hexv}'"}}}}}


def hid(*parts):
    return hashlib.md5("|".join(str(p) for p in parts).encode()).hexdigest()[:20]


def col(table, column):
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": column}}


def mea(table, measure):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": table}}, "Property": measure}}


def pc(table, column, display=None, active=None):
    p = {"field": col(table, column), "queryRef": f"{table}.{column}", "nativeQueryRef": column}
    if display:
        p["displayName"] = display
    if active is not None:
        p["active"] = active
    return p


def pm(table, measure, display=None):
    p = {"field": mea(table, measure), "queryRef": f"{table}.{measure}", "nativeQueryRef": measure}
    if display:
        p["displayName"] = display
    return p


def mea_expr(table, measure):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": table}}, "Property": measure}}


def cat_filter(table, column, values, key):
    return {
        "name": "Filter" + hid("flt", key, table, column)[:20] + "0000",
        "field": col(table, column),
        "type": "Categorical",
        "filter": {
            "Version": 2,
            "From": [{"Name": "t", "Entity": table, "Type": 0}],
            "Where": [{"Condition": {"In": {
                "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": column}}],
                "Values": [[{"Literal": {"Value": "'" + v.replace("'", "''") + "'"}}] for v in values]}}}],
        },
        "howCreated": "User",
    }


# ----------------------------------------------------------------------------- container formatting
def vco(title=None, subtitle=None, bg=CARD, border=True, pad=(12, 12, 16, 16), header=False, radius=8):
    o = {}
    if title:
        o["title"] = [{"properties": {
            "show": b(True), "text": text_prop(title), "fontFamily": s(FONT_SB), "fontSize": n(12),
            "fontColor": clr(TEXT), "alignment": s("left"), "titleWrap": b(False)}}]
    else:
        o["title"] = [{"properties": {"show": b(False)}}]
    if subtitle:
        o["subTitle"] = [{"properties": {
            "show": b(True), "text": text_prop(subtitle), "fontFamily": s(FONT), "fontSize": n(9),
            "fontColor": clr(TEXT2), "alignment": s("left")}}]
    else:
        o["subTitle"] = [{"properties": {"show": b(False)}}]
    if bg:
        o["background"] = [{"properties": {"show": b(True), "color": clr(bg), "transparency": n(0)}}]
    else:
        o["background"] = [{"properties": {"show": b(False)}}]
    if border:
        o["border"] = [{"properties": {"show": b(True), "color": clr(BORDER), "radius": n(radius), "width": n(1)}}]
    else:
        o["border"] = [{"properties": {"show": b(False)}}]
    t, bt, l, r = pad
    o["padding"] = [{"properties": {"top": n(t), "bottom": n(bt), "left": n(l), "right": n(r)}}]
    o["dropShadow"] = [{"properties": {"show": b(False)}}]
    o["visualHeader"] = [{"properties": {"show": b(header)}}]
    if title:
        o["general"] = [{"properties": {"altText": s(str(title) + (". " + str(subtitle) if subtitle and not isinstance(subtitle, Dyn) else ""))}}]
    return o


def axes(cat_size=9, val_show=True, val_title=None, units=None, grid=True, cat_show=True, rotate=None, val_end=None, val_start=None, precision=None, pref_width=None, inner_padding=None):
    c = {"show": b(cat_show), "fontFamily": s(FONT), "fontSize": n(cat_size), "labelColor": clr(TEXT2),
         "showAxisTitle": b(False), "gridlineShow": b(False)}
    if rotate is not None:
        c["maxMarginFactor"] = i(rotate)
    if pref_width is not None:
        c["preferredCategoryWidth"] = n(pref_width)
    if inner_padding is not None:
        c["innerPadding"] = n(inner_padding)
    v = {"show": b(val_show), "fontFamily": s(FONT), "fontSize": n(9), "labelColor": clr(TEXT2),
         "showAxisTitle": b(bool(val_title)), "gridlineShow": b(grid), "gridlineColor": clr(GRID),
         "gridlineStyle": s("solid"), "gridlineThickness": n(1)}
    if val_title:
        v["titleText"] = s(val_title)
        v["titleFontSize"] = n(9)
        v["titleColor"] = clr(TEXT2)
    if units is not None:
        v["labelDisplayUnits"] = n(units)
        v["labelPrecision"] = i(precision if precision is not None else 0)
    if val_start is not None:
        v["start"] = n(val_start)
    if val_end is not None:
        v["end"] = n(val_end)
    return {"categoryAxis": [{"properties": c}], "valueAxis": [{"properties": v}]}


def legend(show=True, pos="TopRight", line=False):
    if not show:
        return {"legend": [{"properties": {"show": b(False)}}]}
    p = {"show": b(True), "position": s(pos), "fontFamily": s(FONT), "fontSize": n(9), "labelColor": clr(TEXT2)}
    if line:
        p["legendMarkerRendering"] = s("lineOnly")
    return {"legend": [{"properties": p}]}


def labels(show=True, size=9, units=None, color=TEXT2, position=None, precision=None):
    p = {"show": b(show), "fontFamily": s(FONT), "fontSize": n(size), "color": clr(color)}
    if units is not None:
        p["labelDisplayUnits"] = n(units)
    if position:
        p["labelPosition"] = s(position)
    if precision is not None:
        p["labelPrecision"] = i(precision)
    return {"labels": [{"properties": p}]}


# ----------------------------------------------------------------------------- screenshot proof pages (never in the shipped report)
# PAGE_PROOF=1 adds copies of some pages with slicers pre-selected (isolated: no synchronisation with the real pages), so a screenshot can show what a
# click does. They are rebuilt away by a plain build.
PROOF = {"suffix": "", "label": "", "sel": {}}


def proof_sel(sv, table, column, header):
    vals = PROOF["sel"].get(header)
    if vals:
        gen = sv["objects"].setdefault("general", [{"properties": {}}])
        expr = {"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": column}}
        values = [[{"Literal": {"Value": "'" + v.replace("'", "''") + "'"}}] for v in vals]
        cond = {"Condition": {"In": {"Expressions": [expr], "Values": values}}}
        gen[0]["properties"]["filter"] = {"filter": {"Version": 2, "From": [{"Name": "t", "Entity": table, "Type": 0}], "Where": [cond]}}
    return sv


# ----------------------------------------------------------------------------- visual containers
class Page:
    def __init__(self, key, title, subtitle, order, tab=None, subtitle_measure=None):
        self.subtitle_measure = subtitle_measure   # (table, measure): a card bound to a text measure replaces the fixed subtitle
        self.tab = tab or title
        self.key = key
        self.id = hid("page", key)
        self.title = title
        self.subtitle = subtitle
        self.order = order
        if PROOF["suffix"]:
            self.key += PROOF["suffix"]
            self.id = hid("page", self.key)
            self.tab = (tab or title) + " · " + PROOF["label"]
        self.visuals = []   # (name, dict)
        self._z = 0
        self._tab = 0
        self.filters = []

    def add(self, vid, x, y, w, h, visual, z=None, extra=None):
        if z is None:
            self._z += 1000
            z = self._z
        self._tab += 1
        name = hid(self.key, vid)
        d = {"$schema": SCHEMA_VC, "name": name,
             "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": self._tab * 100}}
        d["visual"] = copy.deepcopy(visual)
        if PROOF["suffix"]:
            d["visual"].pop("syncGroup", None)
        if extra:
            d.update(copy.deepcopy(extra))
        self.visuals.append((name, d))
        return name


def textbox(text, size, color, bold=False, align="left", font=None, italic=False):
    run = {"value": text, "textStyle": {"fontFamily": font or (FONT_SB if bold else FONT), "fontSize": f"{size}pt", "color": color}}
    if italic:
        run["textStyle"]["fontStyle"] = "italic"
    return {
        "visualType": "textbox",
        "objects": {"general": [{"properties": {"paragraphs": [{"textRuns": [run], "horizontalTextAlignment": align}]}}]},
        "visualContainerObjects": {
            "background": [{"properties": {"show": b(False)}}],
            "border": [{"properties": {"show": b(False)}}],
            "padding": [{"properties": {"top": n(0), "bottom": n(0), "left": n(0), "right": n(0)}}],
        },
    }


def shape(fill, outline=None, radius=None, outline_w=1):
    sh = {"tileShape": s("rectangleRounded" if radius else "rectangle")}
    if radius:
        sh["rectangleRoundedCurve"] = i(radius)
    objs = {
        "shape": [{"properties": sh}],
        "fill": [{"properties": {"fillColor": clr(fill), "transparency": n(0)}, "selector": {"id": "default"}}],
    }
    if outline:
        objs["outline"] = [{"properties": {"show": b(True), "lineColor": clr(outline), "weight": n(outline_w), "transparency": n(0)},
                            "selector": {"id": "default"}}]
    else:
        objs["outline"] = [{"properties": {"show": b(False)}, "selector": {"id": "default"}}]
    return {
        "visualType": "shape",
        "objects": objs,
        "visualContainerObjects": {
            "background": [{"properties": {"show": b(False)}}],
            "border": [{"properties": {"show": b(False)}}],
            "padding": [{"properties": {"top": n(0), "bottom": n(0), "left": n(0), "right": n(0)}}],
            "visualHeader": [{"properties": {"show": b(False)}}],
        },
    }


def card(table, measure, label=None, value_size=28, label_size=10, value_color=INK, is_text=False, label_show=True,
         align="left", units=None, prec=None, color_measure=None, callout_fill=None):
    vprops = {"fontFamily": s(FONT_SB), "fontSize": n(value_size), "fontColor": clr(value_color),
              "horizontalAlignment": s(align)}
    if color_measure:
        vprops["fontColor"] = {"solid": {"color": {"expr": mea_expr(color_measure[0], color_measure[1])}}}
    if units is not None:
        vprops["labelDisplayUnits"] = n(units)
        vprops["labelPrecision"] = i(prec if prec is not None else 1)
    dyn_label = label if isinstance(label, Dyn) else None
    if dyn_label:
        label_show = False
    objs = {
        "value": [{"properties": vprops, "selector": {"id": "default"}}],
        "label": [{"properties": {"show": b(label_show), "text": s(str(label or measure)), "fontFamily": s(FONT_SB),
                                  "fontSize": n(label_size), "fontColor": clr(TEXT2), "position": s("aboveValue"),
                                  "horizontalAlignment": s(align)}, "selector": {"id": "default"}}],
        "padding": [{"properties": {"paddingUniform": i(8)}, "selector": {"id": "default"}}],
        "layout": [{"properties": {"paddingUniform": i(0)}, "selector": {"id": "default"}}],
        "outline": [{"properties": {"show": b(False)}, "selector": {"id": "default"}}],
    }
    if callout_fill:   # the card's own pill is white by default; paint it in the colour of whatever is behind (e.g. the header band)
        objs["cardCalloutArea"] = [{"properties": {"show": b(True), "backgroundFillColor": clr(callout_fill), "backgroundTransparency": n(0)}, "selector": {"id": "default"}}]
    return {
        "visualType": "cardVisual",
        "query": {"queryState": {"Data": {"projections": [pm(table, measure)]}}},
        "objects": objs,
        "visualContainerObjects": {
            "title": ([{"properties": {"show": b(True), "text": text_prop(dyn_label), "fontFamily": s(FONT_SB), "fontSize": n(label_size),
                                       "fontColor": clr(TEXT2), "alignment": s(align), "titleWrap": b(False)}}]
                      if dyn_label else [{"properties": {"show": b(False)}}]),
            "subTitle": [{"properties": {"show": b(False)}}],
            "background": [{"properties": {"show": b(False)}}],
            "border": [{"properties": {"show": b(False)}}],
            "padding": [{"properties": {"top": n(0), "bottom": n(0), "left": n(0), "right": n(0)}}],
            "spacing": [{"properties": {"customizeSpacing": b(True), "verticalSpacing": n(2)}}],
            "visualHeader": [{"properties": {"show": b(False)}}],
            "general": [{"properties": {"altText": s("Key figure: " + str(label or measure))}}],
        },
    }


def slicer(table, column, header, w=208, mode="Dropdown"):
    sv = {
        "visualType": "slicer",
        "query": {"queryState": {"Values": {"projections": [pc(table, column)]}}},
        "objects": {
            "data": [{"properties": {"mode": s(mode)}}],
            "header": [{"properties": {"show": b(True), "text": s(header), "fontFamily": s(FONT_SB), "textSize": n(10),
                                       "fontColor": clr(TEXT2)}}],
            "items": [{"properties": {"fontFamily": s(FONT), "textSize": n(10), "fontColor": clr(TEXT)}}],
        },
        "visualContainerObjects": {
            "background": [{"properties": {"show": b(True), "color": clr(CARD), "transparency": n(0)}}],
            "border": [{"properties": {"show": b(True), "color": clr(BORDER), "radius": n(6), "width": n(1)}}],
            "padding": [{"properties": {"top": n(8), "bottom": n(8), "left": n(8), "right": n(8)}}],
            "visualHeader": [{"properties": {"show": b(False)}}],
        },
    }
    return proof_sel(sv, table, column, header)


def tile_slicer(table, column, header, w=208):
    """Slicer with the items shown side by side as buttons (no dropdown list that opens over the tiles below). Click = choose one, click again = clear, Ctrl+click = several."""
    sv = slicer(table, column, header, w, mode="Basic")
    sv["objects"]["general"] = [{"properties": {"orientation": n(1)}}]
    sv["objects"]["selection"] = [{"properties": {"selectAllCheckboxEnabled": b(False)}}]
    sv["objects"]["items"] = [{"properties": {"fontFamily": s(FONT), "textSize": n(10), "fontColor": clr(TEXT)}}]
    return proof_sel(sv, table, column, header)


def navigator():
    def state(sel, **p):
        return {"properties": p, "selector": {"id": sel}}
    return {
        "visualType": "pageNavigator",
        "objects": {
            "text": [
                state("default", fontFamily=s(FONT), fontSize=n(10), fontColor=clr("#C7D3E6"), horizontalAlignment=s("center"),
                      verticalAlignment=s("middle")),
                state("hover", fontColor=clr("#FFFFFF")),
                state("selected", fontFamily=s(FONT_SB), fontColor=clr("#FFFFFF"), bold=b(True)),
            ],
            "fill": [
                state("default", fillColor=clr(INK), transparency=n(100)),
                state("hover", fillColor=clr("#17335C"), transparency=n(0)),
                state("selected", fillColor=clr("#17335C"), transparency=n(0)),
            ],
            "outline": [state("default", show=b(False))],
            "accentBar": [
                state("default", show=b(False)),
                state("selected", show=b(True), position=s("Bottom"), color=clr(GOLD), width=n(3)),
            ],
            "layout": [{"properties": {"cellPadding": i(4)}}],
            "pages": [{"properties": {"showHiddenPages": b(False), "showTooltipPages": b(False)}}],
        },
        "visualContainerObjects": {
            "background": [{"properties": {"show": b(False)}}],
            "border": [{"properties": {"show": b(False)}}],
            "padding": [{"properties": {"top": n(0), "bottom": n(0), "left": n(0), "right": n(0)}}],
            "visualHeader": [{"properties": {"show": b(False)}}],
        },
    }


# ----------------------------------------------------------------------------- chart builders
def series_point(measure_ref, color, dashed=False, width=2.5):
    return measure_ref, color, dashed, width


def line_chart(title, subtitle, cat, ys, colors, dashed=(), filters=None, widths=None, legend_show=True,
               y2=None, units=None, val_start=None, val_end=None, tooltips=None, labels_on=None, area=False, prec=None,
               chart_vco=None, cat_show=True, ref_line=None, legend_pos="TopRight", pref_width=None, dotted=()):
    """cat = (table, col); ys = [(table, measure, display)], colors = {measure: hex}"""
    qs = {"Category": {"projections": [pc(cat[0], cat[1], active=True)]},
          "Y": {"projections": [pm(t, m, d) for (t, m, d) in ys]}}
    if y2:
        qs["Y2"] = {"projections": [pm(t, m, d) for (t, m, d) in y2]}
    if tooltips:
        qs["Tooltips"] = {"projections": [pm(t, m, d) for (t, m, d) in tooltips]}
    objs = {}
    dp, ls = [], []
    for (t, m, d) in list(ys) + list(y2 or []):
        ref = f"{t}.{m}"
        dp.append({"properties": {"fill": clr(colors[m])}, "selector": {"metadata": ref}})
        ls.append({"properties": {
            "strokeWidth": n((widths or {}).get(m, 2.5)),
            "lineStyle": s("dashed" if m in dashed else ("dotted" if m in dotted else "solid")),
            "showMarker": b(False),
            "lineChartType": s("linear"),
            "areaShow": b(area and m == ys[0][1])},
            "selector": {"metadata": ref}})
    objs["dataPoint"] = dp
    objs["lineStyles"] = ls
    objs.update(axes(units=units, val_start=val_start, val_end=val_end, precision=prec, cat_show=cat_show, pref_width=pref_width))
    objs.update(legend(legend_show, pos=legend_pos, line=True))
    if ref_line is not None:
        objs["y1AxisReferenceLine"] = [{"properties": {"show": b(True), "value": n(ref_line), "displayName": s("100%"), "lineColor": clr(TEXT2),
                                                        "style": s("dashed"), "width": n(1), "dataLabelShow": b(True), "dataLabelText": s("Name")}}]
    objs.update(labels(bool(labels_on)))
    if y2:
        objs["y2Axis"] = [{"properties": {"show": b(True), "fontFamily": s(FONT), "fontSize": n(9), "labelColor": clr(TEXT2),
                                          "showAxisTitle": b(False), "gridlineShow": b(False)}}]
    v = {"visualType": "lineChart", "query": {"queryState": qs}, "objects": objs, "visualContainerObjects": chart_vco or vco(title, subtitle)}
    extra = {"filterConfig": {"filters": filters}} if filters else None
    return v, extra


def column_chart(vtype, title, subtitle, cat, ys, colors, legend_show=True, filters=None, stacked_labels=False,
                 series=None, lbl=False, sort=None, units=None, gap=None, overlap=None, rotate=None, horizontal=False,
                 lbl_units=None, lbl_pos=None, prec=None, lbl_prec=None, point_color=None, tooltip_page=None, tooltips=None, label_series=None, val_end=None, pref_width=None):
    qs = {"Category": {"projections": [pc(cat[0], cat[1], active=True)]},
          "Y": {"projections": [pm(t, m, d) for (t, m, d) in ys]}}
    if series:
        qs["Series"] = {"projections": [pc(series[0], series[1])]}
    if tooltips:
        qs["Tooltips"] = {"projections": [pm(t, m, d) for (t, m, d) in tooltips]}
    objs = {}
    if not series:
        objs["dataPoint"] = [{"properties": {"fill": clr(colors[m])}, "selector": {"metadata": f"{t}.{m}"}} for (t, m, d) in ys]
    objs.update(axes(units=units, rotate=rotate, val_show=not horizontal, grid=not horizontal, precision=prec, val_end=val_end, pref_width=pref_width))
    objs.update(legend(legend_show))
    objs.update(labels(lbl, units=lbl_units, position=lbl_pos, precision=lbl_prec))
    if label_series:
        lp = {"show": b(True), "fontFamily": s(FONT), "fontSize": n(9), "color": clr(TEXT2), "labelPosition": s(lbl_pos or "OutsideEnd")}
        if lbl_units is not None:
            lp["labelDisplayUnits"] = n(lbl_units)
            lp["labelPrecision"] = i(lbl_prec if lbl_prec is not None else 1)
        objs["labels"] = [{"properties": {"show": b(False)}}] + [{"properties": lp, "selector": {"metadata": r}} for r in label_series]
    if point_color:
        objs["dataPoint"] = [{"properties": {"fill": {"solid": {"color": {"expr": mea_expr(point_color[0], point_color[1])}}}}, "selector": {"data": [{"roles": ["Category"]}]}}]
    if gap is not None:
        objs["layout"] = [{"properties": {"clusteredGapSize": n(gap), "clusteredGapOverlaps": b(overlap is not None)}}]
    cvco = vco(title, subtitle)
    if tooltip_page:
        cvco["visualTooltip"] = [{"properties": {"show": b(True), "type": s("Canvas"), "section": s(tooltip_page)}}]
    v = {"visualType": vtype, "query": {"queryState": qs}, "objects": objs, "visualContainerObjects": cvco}
    if sort:
        t, m, direction = sort
        v["query"]["sortDefinition"] = {"sort": [{"field": mea(t, m), "direction": direction}], "isDefaultSort": True}
    extra = {"filterConfig": {"filters": filters}} if filters else None
    return v, extra


def matrix(title, subtitle, rows, values, cols=None, filters=None, row_w=None, header_bg=INK, value_size=10, row_pad=3,
           totals=True, font_cf=None, grad_cf=None, head_size=10):
    """font_cf: {measure_name: (table, colour_measure)}; grad_cf: {measure_name: (min_hex, max_hex)}"""
    qs = {"Rows": {"projections": [pc(t, c) for (t, c) in rows]},
          "Values": {"projections": [pm(t, m, d) for (t, m, d) in values]}}
    if cols:
        qs["Columns"] = {"projections": [pc(t, c) for (t, c) in cols]}
    objs = {
        "columnHeaders": [{"properties": {
            "autoSizeColumnWidth": b(True), "columnAdjustment": s("growToFit"), "fontFamily": s(FONT_SB), "fontSize": n(head_size),
            "fontColor": clr("#FFFFFF"), "backColor": clr(header_bg), "alignment": s("Center")}}],
        "rowHeaders": [{"properties": {
            "fontFamily": s(FONT_SB), "fontSize": n(10), "fontColor": clr(TEXT), "backColor": clr(CARD), "stepped": b(False)}}],
        "values": [{"properties": {
            "fontFamily": s(FONT), "fontSize": n(value_size),
            "fontColorPrimary": clr(TEXT), "fontColorSecondary": clr(TEXT),
            "backColorPrimary": clr(CARD), "backColorSecondary": clr("#F6F8FB")}}],
        "grid": [{"properties": {"gridVertical": b(False), "gridHorizontal": b(True), "gridHorizontalColor": clr(GRID),
                                 "gridHorizontalWeight": n(1), "rowPadding": n(row_pad), "outlineColor": clr(BORDER)}}],
    }
    for (t_, m_, d_) in values:
        ref = f"{t_}.{m_}"
        sel = {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": ref}
        if font_cf and m_ in font_cf:
            objs["values"].append({"properties": {"fontColor": {"solid": {"color": {"expr": mea_expr(font_cf[m_][0], font_cf[m_][1])}}}}, "selector": sel})
        if grad_cf and m_ in grad_cf:
            lo, hi = grad_cf[m_]
            objs["values"].append({"properties": {"backColor": {"solid": {"color": {"expr": {"FillRule": {
                "Input": {"SelectRef": {"ExpressionName": ref}},
                "FillRule": {"linearGradient2": {
                    "min": {"color": {"Literal": {"Value": f"'{lo}'"}}},
                    "max": {"color": {"Literal": {"Value": f"'{hi}'"}}},
                    "nullColoringStrategy": {"strategy": {"Literal": {"Value": "'noColor'"}}}}}}}}}}}, "selector": sel})
    if totals:
        objs["total"] = [{"properties": {"fontFamily": s(FONT_SB), "fontSize": n(10)}}]
        objs["rowTotal"] = [{"properties": {"fontColor": clr(TEXT), "backColor": clr("#E8EDF5")}}]
        objs["columnTotal"] = [{"properties": {"fontColor": clr(TEXT), "backColor": clr("#E8EDF5")}}]
    else:   # no grand total row or column (4.11d: switched off in Desktop, not painted in the card colour); same property Desktop saves
        sub = {"rowSubtotals": b(False)}
        if cols:
            sub["columnSubtotals"] = b(False)
        objs["subTotals"] = [{"properties": sub}]
    vc = vco(title, subtitle)
    vc["stylePreset"] = [{"properties": {"name": s("None")}}]
    v = {"visualType": "pivotTable", "query": {"queryState": qs}, "objects": objs, "visualContainerObjects": vc}
    extra = {"filterConfig": {"filters": filters}} if filters else None
    return v, extra


# ----------------------------------------------------------------------------- page chrome
FOOTER = "SYNTHETIC DEMO DATA  •  Fictional company Northwind Cloud Software  •  EUR  •  Fiscal year = October to September  •  Not real financial information"
TIP_ID = hid("page", "tip")
DRILL_ID = hid("page", "acct")
M = 1000000
K = 1000


def reset_button():
    return {
        "visualType": "actionButton",
        "objects": {
            "text": [{"properties": {"show": b(True)}},
                     {"properties": {"text": s("Reset filters"), "fontFamily": s(FONT_SB), "fontSize": n(10), "fontColor": clr(TEXT),
                                     "horizontalAlignment": s("center")}, "selector": {"id": "default"}}],
            "icon": [{"properties": {"show": b(False)}}],
            "fill": [{"properties": {"show": b(True)}},
                     {"properties": {"fillColor": clr(CARD)}, "selector": {"id": "default"}}],
            "outline": [{"properties": {"show": b(True)}},
                        {"properties": {"lineColor": clr(BORDER), "weight": n(1)}, "selector": {"id": "default"}}],
            "shape": [{"properties": {"tileShape": s("rectangleRounded"), "roundEdge": i(6)}},
                      {"properties": {"tileShape": s("rectangleRounded")}, "selector": {"id": "default"}}],
        },
        "visualContainerObjects": {
            "background": [{"properties": {"show": b(False)}}],
            "border": [{"properties": {"show": b(False)}}],
            "visualLink": [{"properties": {"show": b(True), "type": s("ClearAllSlicers"),
                                           "tooltip": s("Clear every slicer on this page and return to the consolidated, company-wide view")}}],
            "general": [{"properties": {"altText": s("Reset filters button: clears all slicers")}}],
        },
    }


def back_button():
    v = reset_button()
    v["objects"]["text"][1]["properties"]["text"] = s("← Back")
    v["visualContainerObjects"]["visualLink"] = [{"properties": {"show": b(True), "type": s("Back")}}]
    v["visualContainerObjects"]["general"] = [{"properties": {"altText": s("Back to the previous page")}}]
    return v


def header(pg, back=False):
    pg.add("band", 0, 0, W, 88, shape(INK), z=0)
    pg.add("hairline", 0, 88, W, 3, shape(GOLD), z=10)
    pg.add("title", MARGIN, 12, 900, 40, textbox(pg.title, 20, "#FFFFFF", bold=True), z=2000)
    if pg.subtitle_measure:
        pg.add("subtitle", MARGIN, 52, 740, 26, card(pg.subtitle_measure[0], pg.subtitle_measure[1], label_show=False, value_size=11,
                                                       value_color="#9FB4D0", callout_fill=INK), z=2100)
    else:
        pg.add("subtitle", MARGIN, 52, 940, 26, textbox(pg.subtitle, 11, "#9FB4D0"), z=2100)
    if not back:
        pg.add("nav", 780, 18, 1108, 52, navigator(), z=2200)
    pg.add("footer", MARGIN, 1052, 1856, 20, textbox(FOOTER, 8, "#8A94A6", align="left"), z=3100)


def chrome(pg, slicers, caption=True, caption_below=False):
    """Header band, title, navigator, synchronised filter strip, reset button, period caption, footer.
    A slicer tuple may carry a sixth element "tiles": the items are shown as buttons instead of a dropdown list.
    caption_below: the period caption sits on its own thin line under the slicers (the slicer row then uses the full width)."""
    header(pg)
    x = MARGIN
    sh = 76 if caption_below else 80
    for spec in slicers:
        table, column, head, w, sync = spec[:5]
        tiles = len(spec) > 5 and spec[5] == "tiles"
        sv = tile_slicer(table, column, head, w) if tiles else slicer(table, column, head)
        if sync:
            sv["syncGroup"] = {"groupName": sync, "fieldChanges": True, "filterChanges": True}
        if head == "Period basis":
            sv["objects"]["selection"] = [{"properties": {"singleSelect": b(True), "selectAllCheckboxEnabled": b(False)}}]
        pg.add("slicer_" + head, x, 96, w, sh, sv)
        x += w + 16
    pg.add("reset", x, 108 if caption_below else 112, 120, 48, reset_button(), extra={"howCreated": "InsertVisualButton"})
    x += 136
    if caption and caption_below:
        pg.add("period", MARGIN, 172, CONTENT_W, 16,
               card("Date", "Reporting Period", label_show=False, value_size=9, value_color=TEXT2, align="right"), z=3000)
    elif caption:
        pg.add("period", x, 112, W - MARGIN - x, 48,
               card("Date", "Reporting Period", label_show=False, value_size=10, value_color=TEXT2, align="right"), z=3000)


def kpi_row(pg, y, tiles, n_tiles):
    """tiles: dict(label, table, measure, ctx_table, ctx_measure, accent, units, prec, ctx_color=(table, measure))"""
    w = int((CONTENT_W - GAP * (n_tiles - 1)) / n_tiles)
    x = MARGIN
    for t in tiles:
        k = t["measure"]
        pg.add("kpi_bg_" + k, x, y, w, 152, shape(CARD, outline=BORDER, radius=8), z=100)
        pg.add("kpi_acc_" + k, x, y + 14, 4, 124, shape(t.get("accent", BLUE)), z=150)
        pg.add("kpi_val_" + k, x + 12, y + 8, w - 24, 96,
               card(t["table"], t["measure"], t["label"], units=t.get("units"), prec=t.get("prec"),
                    value_size=t.get("size", 28), label_size=t.get("label_size", 10)), z=4000)
        pg.add("kpi_ctx_" + k, x + 12, y + 104, w - 24, 40,
               card(t["ctx_table"], t["ctx_measure"], label_show=False, value_size=t.get("ctx_size", 11), value_color=TEXT2,
                    color_measure=t.get("ctx_color")), z=4100)
        x += w + GAP


def donut(title, subtitle, cat, measure, display, filters=None):
    v = {
        "visualType": "donutChart",
        "query": {"queryState": {"Category": {"projections": [pc(cat[0], cat[1])]},
                                 "Y": {"projections": [pm(measure[0], measure[1], display)]}}},
        "objects": {
            "legend": [{"properties": {"show": b(True), "position": s("Bottom"), "fontFamily": s(FONT), "fontSize": n(9), "labelColor": clr(TEXT2)}}],
            "labels": [{"properties": {"show": b(True), "fontFamily": s(FONT_SB), "fontSize": n(10), "color": clr(TEXT),
                                       "labelStyle": s("Percent of total"), "percentageLabelPrecision": i(0)}}],
            "slices": [{"properties": {"innerRadiusRatio": i(60)}}],
            "centerValue": [{"properties": {"show": b(False)}}],
        },
        "visualContainerObjects": vco(title, subtitle),
    }
    return v, ({"filterConfig": {"filters": filters}} if filters else None)


def segment_donut(title, subtitle):
    """Donut over the disconnected 'Segment Mix' list: the Customer segment slicer never filters it, so every segment stays in the ring;
    a slice that is not chosen in the slicer turns pale (colour from a measure), the chosen one keeps its colour."""
    v, ex = donut(title, subtitle, ("Segment Mix", "Segment"), ("Financials", "Revenue (ytd) by segment"), "Revenue YTD")
    v["objects"]["dataPoint"] = [{"properties": {"fill": {"solid": {"color": {"expr": mea_expr("Financials", "Segment Slice Color")}}}},
                                  "selector": {"data": [{"roles": ["Category"]}]}}]
    return v, ex


def bridge_chart():
    steps = "ARR Bridge Step"
    ys = [("Recurring Revenue", "ARR Bridge Base", "Base"), ("Recurring Revenue", "ARR Bridge Total", "ARR"),
          ("Recurring Revenue", "ARR Bridge Increase", "Increase"), ("Recurring Revenue", "ARR Bridge Decrease", "Decrease")]
    colors = {"ARR Bridge Base": GREY, "ARR Bridge Total": BLUE, "ARR Bridge Increase": POS, "ARR Bridge Decrease": NEG}
    dp = []
    for (t, m, d) in ys:
        props = {"fill": clr(colors[m])}
        if m == "ARR Bridge Base":
            props["fillTransparency"] = n(100)
        dp.append({"properties": props, "selector": {"metadata": f"{t}.{m}"}})
    lbls = [{"properties": {"show": b(True), "fontFamily": s(FONT_SB), "fontSize": n(9), "color": clr(TEXT),
                            "labelDisplayUnits": n(M), "labelPrecision": i(1), "labelPosition": s("InsideEnd")}},
            {"properties": {"show": b(False)}, "selector": {"metadata": "Recurring Revenue.ARR Bridge Base"}},
            {"properties": {"color": clr("#FFFFFF")}, "selector": {"metadata": "Recurring Revenue.ARR Bridge Total"}}]
    objs = {"dataPoint": dp, "labels": lbls}
    objs.update(axes(units=M, precision=0, rotate=None, inner_padding=8))
    objs["legend"] = [{"properties": {"show": b(False)}}]
    v = {"visualType": "columnChart",
         "query": {"queryState": {"Category": {"projections": [pc("ARR Bridge Step", "ARR Bridge Step", active=True)]},
                                  "Y": {"projections": [pm(t, m, d) for (t, m, d) in ys]}},
                   "sortDefinition": {"sort": [{"field": col("ARR Bridge Step", "ARR Bridge Step"), "direction": "Ascending"}]}},
         "objects": objs,
         "visualContainerObjects": vco("ARR bridge", "Opening to closing ARR for the selected period, EUR M • green adds, red reduces")}
    return v



def compact_vco(title=None, size=10):
    """Chart inside a shared card: no own background/border, small title."""
    o = vco(title, None, bg=None, border=False, pad=(2, 2, 8, 8))
    if title:
        o["title"][0]["properties"]["fontSize"] = n(size)
        o["title"][0]["properties"]["fontColor"] = clr(TEXT2)
    return o


def mark_series(v, measure_ref, size=9):
    """A line series that only draws a marker (the chosen month): no line, a gold diamond."""
    for e in v["objects"]["lineStyles"]:
        if e.get("selector", {}).get("metadata") == measure_ref:
            e["properties"].update({"strokeTransparency": n(100), "showMarker": b(True), "markerShape": s("diamond"), "markerSize": n(size), "markerColor": clr(GOLD)})
    return v


def margin_pair(pg, x, y, w, h):
    """Two vertically stacked mini line charts (gross margin, EBITDA margin) for the 12 months ending at the chosen month (the last actual month when none is
    chosen); the chosen month carries a gold marker. No legend: the subtitle says what solid, dashed and the marker mean."""
    pg.add("margin_card", x, y, w, h, shape(CARD, outline=BORDER, radius=8), z=100)
    pg.add("margin_title", x + 16, y + 10, w - 32, 26, textbox("Gross margin and EBITDA margin", 12, TEXT, bold=True), z=3000)
    pg.add("margin_sub", x + 16, y + 36, w - 32, 18,
           card("Financials", "P&L Margin Subtitle", label_show=False, value_size=9, value_color=TEXT2, align="left", callout_fill=CARD), z=3010)
    ch = int((h - 64) / 2)
    flt = [measure_filter("Date", "Trend In Window", 1, "pl-margin")]
    for (vid, ttl, act, bud, sel, cat_on, prec, yy, hh) in (
            ("margin_gross", "Gross margin", "Gross Margin (trend)", "Gross Margin (budget) (trend)", "Gross Margin (selected month)", False, 1, y + 58, ch),
            ("margin_ebitda", "EBITDA margin", "EBITDA Margin (trend)", "EBITDA Margin (budget) (trend)", "EBITDA Margin (selected month)", True, 0, y + 58 + ch, h - 64 - ch)):
        v, ex = line_chart(None, None, ("Trend Month", "Month"),
                           [("Financials", act, "Actual (solid)"), ("Financials", bud, "Budget (dashed)"), ("Financials", sel, "Chosen month")],
                           {act: BLUE, bud: GREY, sel: GOLD}, dashed=(bud,), widths={act: 2.5, bud: 2, sel: 2.5}, cat_show=cat_on, prec=prec,
                           chart_vco=compact_vco(ttl), legend_show=False, filters=flt)
        mark_series(v, f"Financials.{sel}")
        pg.add(vid, x + 8, yy, w - 16, hh, v, extra=ex)


def cost_month_chart(pg, x, y, w, h):
    """Stacked cost by P&L section: months (nothing, a month or a year chosen) or fiscal quarters with the amount of every cost type in every bar (a quarter chosen).
    No totals and no markers. The legend is a line of coloured squares."""
    F = "Financials"
    pg.add("cost_card", x, y, w, h, shape(CARD, outline=BORDER, radius=8), z=100)
    pg.add("cost_title", x + 16, y + 10, w - 32, 26, textbox("Cost structure", 12, TEXT, bold=True), z=3000)
    pg.add("cost_sub", x + 16, y + 36, w - 32, 18,
           card(F, "P&L Cost Structure Subtitle", label_show=False, value_size=9, value_color=TEXT2, align="left", callout_fill=CARD), z=3010)
    runs = []
    for (colr, name) in ((BLUE, "Cost of Goods Sold"), (TEAL, "Sales & Marketing"), (GREY, "Research & Development"), (GOLD, "General & Administrative")):
        runs.append({"value": "\u25a0 ", "textStyle": {"fontFamily": FONT, "fontSize": "9pt", "color": colr}})
        runs.append({"value": name + "     ", "textStyle": {"fontFamily": FONT, "fontSize": "9pt", "color": TEXT2}})
    legend_box = {"visualType": "textbox",
                  "objects": {"general": [{"properties": {"paragraphs": [{"textRuns": runs, "horizontalTextAlignment": "right"}]}}]},
                  "visualContainerObjects": {"background": [{"properties": {"show": b(False)}}], "border": [{"properties": {"show": b(False)}}]}}
    pg.add("cost_legend", x + 16, y + 54, w - 32, 34, legend_box, z=3020)
    # one measure per P&L section (not a series split): the labels of the columns can then be switched on or off by measure
    sections = (("Costs COGS (axis)", "Cost of Goods Sold", BLUE), ("Costs S&M (axis)", "Sales & Marketing", TEAL),
                ("Costs R&D (axis)", "Research & Development", GREY), ("Costs G&A (axis)", "General & Administrative", GOLD))
    ys = [(F, mname, disp) for (mname, disp, _) in sections]
    colors = {mname: colr for (mname, _, colr) in sections}

    def make(quarters):
        """Two twin charts share one place and are never both filled: the quarter one (a quarter is chosen) prints the amount of every cost type in every bar,
        the monthly one (nothing, a month or a year chosen) prints no numbers. No total and no marker in either.
        Both are combo charts without a line: that is the chart type whose data labels were tested to render on every stacked segment."""
        flt = [measure_filter("Date", "Trend Axis In View", 1, "pl-cost-axis-" + ("q" if quarters else "m")),
               measure_filter("Date", "Trend Quarter Mode" if quarters else "Trend Month Mode", 1, "pl-cost-mode-" + ("q" if quarters else "m"))]
        qs = {"Category": {"projections": [pc("Trend Axis", "Label", active=True)]},
              "Y": {"projections": [pm(F, mname, disp) for (mname, disp, _) in sections]}}
        lp = {"show": b(quarters), "fontFamily": s(FONT_SB), "fontSize": n(9), "color": clr(TEXT), "labelDisplayUnits": n(M), "labelPrecision": i(2)}
        objs = {"dataPoint": [{"properties": {"fill": clr(colr)}, "selector": {"metadata": f"{F}.{mname}"}} for (mname, _, colr) in sections],
                "labels": [{"properties": lp}],
                "legend": [{"properties": {"show": b(False)}}]}
        ax = axes(units=M, precision=1, inner_padding=25)
        ax["valueAxis"][0]["properties"]["sharedAxis"] = b(True)
        objs.update(ax)
        v = {"visualType": "lineStackedColumnComboChart", "query": {"queryState": qs}, "objects": objs, "visualContainerObjects": compact_vco(None)}
        return v, {"filterConfig": {"filters": flt}}

    v, ex = make(False)
    pg.add("cost_structure", x + 8, y + 90, w - 16, h - 98, v, extra=ex)
    v, ex = make(True)
    pg.add("cost_structure_quarters", x + 8, y + 90, w - 16, h - 98, v, extra=ex, z=3030)


def retention_pair(pg, x, y, w, h):
    """NRR and GRR as two aligned compact trend charts, each with its latest value and a 100% reference line."""
    pg.add("ret_card", x, y, w, h, shape(CARD, outline=BORDER, radius=8), z=100)
    pg.add("ret_title", x + 16, y + 10, w - 32, 26, textbox("Net and gross revenue retention", 12, TEXT, bold=True), z=3000)
    # the line under the title says which 12 months are shown and why months are missing when the history is too short
    pg.add("ret_sub", x + 16, y + 34, w - 32, 22,
           card("Recurring Revenue", "Retention Chart Subtitle", label_show=False, value_size=9, value_color=TEXT2, align="left", callout_fill=CARD), z=3010)
    ch = int((h - 64) / 2)
    rows = [("nrr", "Net Revenue Retention (%)", "Net Revenue Retention (trend)", "NRR \u00b7 LATEST", "Net revenue retention", 0.85, 1.25, BLUE, False, 0),
            ("grr", "Gross Revenue Retention (%)", "Gross Revenue Retention (trend)", "GRR \u00b7 LATEST", "Gross revenue retention", 0.75, 1.00, TEAL, True, 0)]
    yy = y + 58
    for (k, m, mt, lab, ttl, lo, hi, col_, show_dates, prec) in rows:
        hh = ch if k == "nrr" else h - 64 - ch
        pg.add("ret_val_" + k, x + 12, yy, 150, 100, card("Recurring Revenue", m, lab, value_size=26, label_size=9), z=4000)
        v, ex = line_chart(None, None, ("Trend Month", "Month"), [("Recurring Revenue", mt, k.upper())], {mt: col_},
                           widths={mt: 2.5}, legend_show=False, cat_show=show_dates, val_start=lo, val_end=hi, ref_line=1.0, prec=prec,
                           units=None, chart_vco=compact_vco(ttl), filters=[measure_filter("Date", "Trend In Window", 1, "trend-" + k)])
        pg.add("ret_chart_" + k, x + 168, yy - 4, w - 176, hh, v, extra=ex)
        yy += hh


def r12m_chart():
    """Revenue R12M as columns on the left axis (starts at 0, never truncated); EBITDA R12M as a line on the right axis with its own scale.
    The right axis takes its number format from the plain EBITDA measure. A hidden twin line (the measure whose dynamic format string prints the
    EBITDA margin R12M) sits on the same points and carries the data labels, so every point is labelled with its margin %."""
    rev = ("Financials", "Revenue (outlook r12m)", "Revenue R12M (left axis)")
    ebt = ("Financials", "EBITDA (outlook r12m)", "EBITDA R12M (right axis)")
    lab = ("Financials", "EBITDA R12M (with margin label)", "Labels: EBITDA margin R12M")
    v, ex = combo2("lineClusteredColumnComboChart", "Rolling 12-month revenue and EBITDA", Dyn("Date", "R12M Chart Subtitle"),
                   ("Date", "Year Month"), [rev], [ebt, lab],
                   {"Revenue (outlook r12m)": BLUE, "EBITDA (outlook r12m)": TEAL, "EBITDA R12M (with margin label)": TEAL},
                   shared=False, units=M, prec=0, y2_units=M, y2_prec=1, line_labels=True, line_visible=True, val_start=0, legend_show=True,
                   line_hidden=("EBITDA R12M (with margin label)",))
    lbls = v["objects"]["labels"]
    lbls[0]["properties"].update({"fontSize": n(8), "labelDisplayUnits": n(1)})
    lbls.append({"properties": {"show": b(False)}, "selector": {"metadata": "Financials.EBITDA (outlook r12m)"}})
    return v


# ----------------------------------------------------------------------------- pages
YEAR = ("Date", "Fiscal Year", "Fiscal year", 144, "Year")
YMON = ("Date", "Year Month", "Month", 176, "Month")
QTR = ("Date", "Fiscal Year Quarter", "Quarter", 150, "Quarter")          # Executive Overview and P&L Analysis only: choosing a quarter turns their quarter charts to quarters
# narrower copies for P&L Analysis, which has seven slicers in the row
YEAR_P, QTR_P, YMON_P = ("Date", "Fiscal Year", "Fiscal year", 120, "Year"), ("Date", "Fiscal Year Quarter", "Quarter", 130, "Quarter"), ("Date", "Year Month", "Month", 150, "Month")
REG_P, PROD_P, SEG_P, BASIS_P = ("Region", "Region", "Region", 150, "Region"), ("Product", "Product", "Product", 150, "Product"), ("Customer Segment", "Customer Segment", "Customer segment", 160, "Segment"), ("Period Basis", "Period Basis", "Period basis", 160, None)
REG = ("Region", "Region", "Region", 176, "Region")
PROD = ("Product", "Product", "Product", 176, "Product")
SEG = ("Customer Segment", "Customer Segment", "Customer segment", 176, "Segment")
BASIS = ("Period Basis", "Period Basis", "Period basis", 176, None)
# Revenue & SaaS: the short lists are buttons (no dropdown list opening over the KPI tiles); only the long Month list stays a dropdown
YEAR_T = ("Date", "Fiscal Year", "Fiscal year", 250, "Year", "tiles")
REG_T = ("Region", "Region", "Region", 330, "Region", "tiles")
PROD_T = ("Product", "Product", "Product", 520, "Product", "tiles")
SEG_T = ("Customer Segment", "Customer Segment", "Customer segment", 320, "Segment", "tiles")


def actual_filter():
    f = cat_filter("Date", "Period Type", ["Actual"], "page-actual")
    f["isHiddenInViewMode"] = True
    f["isLockedInViewMode"] = True
    return f


def page_exec():
    pg = Page("exec", "Executive Overview", "Revenue, profitability, ARR and cash against budget  •  Northwind Cloud Software", 1)
    pg.filters = [actual_filter()]
    chrome(pg, [YEAR, QTR, YMON])
    kpi_row(pg, 188, [
        dict(label="REVENUE · YTD", table="Financials", measure="Revenue (ytd)", ctx_table="Financials", ctx_measure="Revenue (ytd) vs budget label",
             ctx_color=("Financials", "Revenue (ytd) vs budget color"), accent=BLUE, units=M, prec=1),
        dict(label="EBITDA · YTD", table="Financials", measure="EBITDA (ytd)", ctx_table="Financials", ctx_measure="EBITDA (ytd) vs budget label",
             ctx_color=("Financials", "EBITDA (ytd) vs budget color"), accent=TEAL, units=M, prec=2),
        dict(label="EBITDA MARGIN · YTD", table="Financials", measure="EBITDA Margin (ytd) (%)", ctx_table="Financials",
             ctx_measure="EBITDA Margin (ytd) vs budget label", ctx_color=("Financials", "EBITDA Margin (ytd) vs budget color"), accent=GOLD),
        dict(label="ARR · CLOSING", table="Recurring Revenue", measure="ARR", ctx_table="Recurring Revenue", ctx_measure="ARR vs last year label",
             ctx_color=("Recurring Revenue", "ARR vs last year color"), accent=BLUE, units=M, prec=1),
        dict(label="CASH · CLOSING", table="Cash Flow", measure="Cash Balance", ctx_table="Cash Flow", ctx_measure="Cash Balance vs budget label",
             ctx_color=("Cash Flow", "Cash Balance vs budget color"), accent=TEAL, units=M, prec=1),
    ], 5)
    v, ex = line_chart("Revenue: actual vs budget vs prior year", Dyn("Financials", "Exec Revenue Trend Subtitle"), ("Trend Month", "Month"),
                       [("Financials", "Revenue (trend)", "Actual"), ("Financials", "Revenue (budget) (trend)", "Budget"), ("Financials", "Revenue (ly) (trend)", "Prior year")],
                       {"Revenue (trend)": BLUE, "Revenue (budget) (trend)": GREY, "Revenue (ly) (trend)": LGREY}, dashed=("Revenue (budget) (trend)",),
                       widths={"Revenue (trend)": 3, "Revenue (budget) (trend)": 2, "Revenue (ly) (trend)": 2}, units=M, prec=1,
                       filters=[measure_filter("Date", "Trend In Window", 1, "exec-rev")])
    pg.add("rev_trend", MARGIN, 364, 1216, 330, v, extra=ex)
    v, ex = column_chart("clusteredColumnChart", Dyn("Financials", "Exec EBITDA Trend Title"), Dyn("Financials", "Exec EBITDA Trend Subtitle"),
                         ("Trend Axis", "Label"),
                         [("Financials", "EBITDA (axis)", "Actual"), ("Financials", "EBITDA (budget) (axis)", "Budget")],
                         {"EBITDA (axis)": BLUE, "EBITDA (budget) (axis)": GREY}, lbl=False, gap=35, units=M, prec=1,
                         tooltips=[("Financials", "EBITDA variance to budget (axis)", "Variance to budget"),
                                   ("Financials", "EBITDA variance to budget (%) (axis)", "Variance to budget (%)")],
                         filters=[measure_filter("Date", "Trend Axis In View", 1, "exec-ebitda-axis")])
    pg.add("ebitda_q", 1272, 364, 616, 330, v, extra=ex)
    flt = [cat_filter("Profit and Loss Line", "Line Type", ["Amount"], "var-amount")]
    v, ex = column_chart("clusteredBarChart", "Year-to-date variance to budget by P&L line", "EUR thousands • green = favourable, red = unfavourable",
                         ("Profit and Loss Line", "Profit and Loss Line"),
                         [("Profit and Loss Line", "P&L YTD Variance Favourable", "Favourable"), ("Profit and Loss Line", "P&L YTD Variance Unfavourable", "Unfavourable")],
                         {"P&L YTD Variance Favourable": POS, "P&L YTD Variance Unfavourable": NEG}, legend_show=False, filters=flt,
                         lbl=True, lbl_units=K, lbl_prec=0, lbl_pos="OutsideEnd", horizontal=True, gap=35, overlap=True)
    pg.add("var_chart", MARGIN, 718, 904, 322, v, extra=ex)
    v, ex = matrix("Key financial indicators", None,
                   [("Profit and Loss Line", "Profit and Loss Line")],
                   [("Profit and Loss Line", "P&L YTD Actual", "Actual"), ("Profit and Loss Line", "P&L YTD Budget", "Budget"),
                    ("Profit and Loss Line", "P&L YTD Variance", "Variance"), ("Profit and Loss Line", "P&L YTD Variance (%)", "Var. %"),
                    ("Profit and Loss Line", "P&L YTD vs Prior Year (%)", "vs PY %")], totals=False, row_pad=1, value_size=9,
                   font_cf={"P&L YTD Variance": ("Profit and Loss Line", "P&L YTD Variance color"),
                            "P&L YTD Variance (%)": ("Profit and Loss Line", "P&L YTD Variance color")})
    v["visualContainerObjects"]["title"][0]["properties"]["text"] = s("Key financial indicators • year to date, EUR thousands")
    pg.add("scorecard", 960, 718, 928, 322, v, extra=ex)
    return pg


def page_pl():
    pg = Page("pl", "P&L Analysis", "Management profit and loss: actual vs budget vs prior year on a selectable period basis", 2)
    pg.filters = [actual_filter()]
    chrome(pg, [YEAR_P, QTR_P, YMON_P, REG_P, PROD_P, SEG_P, BASIS_P])
    vals = [("P&L Basis Actual", "Actual"), ("P&L Basis Budget", "Budget"), ("P&L Basis Variance", "Var."), ("P&L Basis Variance (%)", "Var. %"),
            ("P&L Basis Prior Year", "Prior year"), ("P&L Basis vs Prior Year (%)", "vs PY %"), ("P&L Basis % of Revenue", "% of rev.")]
    v, ex = matrix("Profit and loss statement",
                   "EUR thousands • basis from the Period basis slicer (default year to date) • variance: green = favourable, red = unfavourable",
                   [("Profit and Loss Line", "Profit and Loss Line")], [("Profit and Loss Line", m, d) for (m, d) in vals],
                   totals=False, row_pad=6, value_size=11,
                   font_cf={"P&L Basis Variance": ("Profit and Loss Line", "P&L Basis Variance color"),
                            "P&L Basis Variance (%)": ("Profit and Loss Line", "P&L Basis Variance color")})
    pg.add("pl_matrix", MARGIN, 188, 1216, 476, v, extra=ex)
    flt = [cat_filter("Account", "Account Group", ["Cost of Goods Sold", "Sales & Marketing", "Research & Development", "General & Administrative"], "cost-groups")]
    v, ex = column_chart("barChart", "Cost breakdown by account", Dyn("Financials", "Cost Basis Subtitle"),
                         ("Account", "Account"), [("Financials", "Total Costs (basis)", "Cost")], {"Total Costs (basis)": BLUE},
                         legend_show=False, filters=flt, lbl=True, lbl_units=M, lbl_prec=2, horizontal=True,
                         sort=("Financials", "Total Costs (basis)", "Descending"))
    pg.add("cost_breakdown", 1272, 188, 616, 476, v, extra=ex)
    margin_pair(pg, MARGIN, 688, 904, 352)
    cost_month_chart(pg, 960, 688, 928, 352)
    return pg


def page_saas():
    pg = Page("saas", "Revenue & SaaS Performance", "ARR movements, retention and unit economics", 3, tab="Revenue & SaaS")
    pg.filters = [actual_filter()]
    chrome(pg, [YEAR_T, YMON, REG_T, PROD_T, SEG_T], caption_below=True)
    kpi_row(pg, 188, [
        dict(label="ARR · CLOSING", table="Recurring Revenue", measure="ARR", ctx_table="Recurring Revenue", ctx_measure="ARR vs last year label",
             ctx_color=("Recurring Revenue", "ARR vs last year color"), accent=BLUE, units=M, prec=1),
        dict(label="MRR · CLOSING", table="Recurring Revenue", measure="MRR", ctx_table="Recurring Revenue", ctx_measure="ARR vs budget label",
             ctx_color=("Recurring Revenue", "ARR vs budget color"), accent=TEAL, units=M, prec=2),
        dict(label="NET NEW ARR · YTD", table="Recurring Revenue", measure="Net New ARR (ytd)", ctx_table="Recurring Revenue",
             ctx_measure="Net New ARR (ytd) vs budget label", ctx_color=("Recurring Revenue", "Net New ARR (ytd) vs budget color"), accent=GOLD, units=M, prec=1),
        dict(label="NET REVENUE RETENTION · R12M", table="Recurring Revenue", measure="Net Revenue Retention (%)", ctx_table="Recurring Revenue",
             ctx_measure="Retention label", accent=BLUE),
        dict(label="LTV : CAC", table="Recurring Revenue", measure="LTV to CAC Ratio", ctx_table="Recurring Revenue", ctx_measure="Unit economics label", accent=TEAL),
    ], 5)
    # axis = the disconnected 'Trend Month' list: with one month chosen in the Month slicer the chart shows the 12 months that END at that month
    v, ex = line_chart("ARR trend vs budget", Dyn("Recurring Revenue", "ARR Trend Subtitle"), ("Trend Month", "Month"),
                       [("Recurring Revenue", "ARR (trend)", "Actual ARR (solid)"), ("Recurring Revenue", "ARR (budget) (trend)", "Budget ARR (dashed)")],
                       {"ARR (trend)": BLUE, "ARR (budget) (trend)": GREY}, dashed=("ARR (budget) (trend)",), widths={"ARR (trend)": 3, "ARR (budget) (trend)": 2},
                       tooltips=[("Recurring Revenue", "MRR (trend)", "MRR")], area=True, units=M, prec=1,
                       filters=[measure_filter("Date", "Trend In Window", 1, "trend-arr")])
    pg.add("arr_trend", MARGIN, 364, 904, 330, v, extra=ex)
    pg.add("arr_bridge", 960, 364, 928, 330, bridge_chart())
    v, ex = column_chart("clusteredBarChart", "Revenue by region", "Year to date, EUR M • actual vs budget • hover for detail",
                         ("Region", "Region"), [("Financials", "Revenue (ytd)", "Actual"), ("Financials", "Revenue (ytd budget)", "Budget")],
                         {"Revenue (ytd)": BLUE, "Revenue (ytd budget)": GREY}, lbl=True, lbl_units=M, lbl_prec=1, lbl_pos="OutsideEnd",
                         horizontal=True, gap=45, tooltip_page=TIP_ID, val_end=12000000)
    pg.add("rev_region", MARGIN, 718, 600, 322, v, extra=ex)
    v, ex = segment_donut("Revenue by customer segment", "Share of year-to-date revenue • all segments stay in the ring; the chosen segment is highlighted")
    pg.add("rev_segment", 656, 718, 600, 322, v, extra=ex)
    retention_pair(pg, 1280, 718, 608, 322)
    return pg


def page_cost():
    pg = Page("cost", "Cost & Profitability Analysis", "Where the money goes, who spends it and where it earns a margin", 4, tab="Cost & Profitability")
    pg.filters = [actual_filter()]
    chrome(pg, [YEAR, YMON, REG, PROD, SEG])
    kpi_row(pg, 188, [
        dict(label="TOTAL COSTS · YTD", table="Financials", measure="Total Costs (ytd)", ctx_table="Financials", ctx_measure="Total Costs (ytd) vs budget label",
             ctx_color=("Financials", "Total Costs (ytd) vs budget color"), accent=BLUE, units=M, prec=1),
        dict(label="PAYROLL · YTD", table="Financials", measure="Payroll Expense (ytd)", ctx_table="Financials", ctx_measure="Payroll Expense (ytd) share label",
             accent=TEAL, units=M, prec=1),
        dict(label="GROSS MARGIN · YTD", table="Financials", measure="Gross Margin (ytd) (%)", ctx_table="Financials", ctx_measure="Gross Margin (ytd) vs budget label",
             ctx_color=("Financials", "Gross Margin (ytd) vs budget color"), accent=GOLD),
        dict(label="HEADCOUNT · CLOSING", table="Headcount", measure="Headcount", ctx_table="Headcount", ctx_measure="Headcount vs budget label", accent=BLUE),
    ], 4)
    dept = [cat_filter("Department", "Department", ["Sales", "Marketing", "Customer Success", "Professional Services", "Cloud Operations", "Research & Development", "General & Administrative"], "depts")]
    v, ex = column_chart("clusteredBarChart", "Departmental spending", "Year to date, EUR M • actual vs budget", ("Department", "Department"),
                         [("Financials", "Total Costs (ytd)", "Actual"), ("Financials", "Total Costs (ytd budget)", "Budget")],
                         {"Total Costs (ytd)": BLUE, "Total Costs (ytd budget)": GREY}, filters=dept, lbl=True, lbl_units=M, lbl_prec=2, horizontal=True, gap=40, overlap=True)
    pg.add("dept_spend", MARGIN, 364, 904, 330, v, extra=ex)
    grp = [cat_filter("Account", "Account Group", ["Cost of Goods Sold", "Sales & Marketing", "Research & Development", "General & Administrative"], "cost-groups")]
    v, ex = column_chart("columnChart", "Cost structure trend", Dyn("Financials", "Cost Trend Subtitle"), ("Trend Month", "Month"),
                         [("Financials", "Total Costs (trend)", "Total costs")], {"Total Costs (trend)": BLUE}, series=("Account", "Account Group"),
                         filters=grp + [measure_filter("Date", "Trend In Window", 1, "cost-trend")], units=M, prec=1)
    pg.add("cost_trend", 960, 364, 928, 330, v, extra=ex)
    ctype = [cat_filter("Account", "Cost Type", ["Payroll", "Non-Payroll"], "cost-types")]
    v, ex = donut("Payroll vs non-payroll", "Share of total cost, year to date", ("Account", "Cost Type"), ("Financials", "Total Costs (ytd)"), "Cost YTD", filters=ctype)
    pg.add("payroll_mix", MARGIN, 718, 400, 322, v, extra=ex)
    v, ex = matrix("Profitability by region and product", "EBITDA margin, rolling 12 months (smooths quarter-end allocation swings) • darker green = higher margin",
                   [("Region", "Region")], [("Financials", "EBITDA Margin (r12m) (%)", "EBITDA margin")], cols=[("Product", "Product")], row_pad=8, value_size=11,
                   grad_cf={"EBITDA Margin (r12m) (%)": ("#F4C7C3", "#A8DCC1")})
    pg.add("profit_matrix", 456, 718, 640, 322, v, extra=ex)
    v, ex = column_chart("barChart", "Main budget variance drivers", "Cost year to date vs budget by account, EUR thousands • red = overspend, green = underspend",
                         ("Account", "Account"), [("Financials", "Total Costs variance to budget (ytd)", "Variance to budget")],
                         {"Total Costs variance to budget (ytd)": NEG}, legend_show=False, filters=grp, lbl=True, lbl_units=K, lbl_prec=0,
                         sort=("Financials", "Total Costs variance to budget (ytd)", "Descending"), horizontal=True, lbl_pos="OutsideEnd",
                         point_color=("Financials", "Cost variance color (ytd)"), pref_width=14)
    pg.add("var_drivers", 1120, 718, 768, 322, v, extra=ex)
    return pg


def page_fcst():
    pg = Page("fcst", "Forecasting & Scenarios", "Twelve-month outlook in three cases, with revenue and cost sensitivity", 5, tab="Forecast & Scenarios",
              subtitle_measure=("Date", "Forecast Horizon Label"))
    # Published forecast versions (Scenario Type = "Version") must never appear on the old pages, so every scenario list
    # also restricts the type to the three planning types (milestone 2.1, PBI-04).
    case_filter = [cat_filter("Scenario", "Scenario Case", ["Base", "Upside", "Downside"], "case"),
                   cat_filter("Scenario", "Scenario Type", ["Actual", "Budget", "Forecast"], "scn-type")]
    header(pg)
    sv = slicer("Scenario", "Scenario Case", "Forecast case")
    sv["objects"]["selection"] = [{"properties": {"singleSelect": b(True), "selectAllCheckboxEnabled": b(False)}}]
    pg.add("slicer_case", MARGIN, 96, 280, 80, sv, extra={"filterConfig": {"filters": case_filter}})
    pg.add("reset", 328, 112, 120, 48, reset_button(), extra={"howCreated": "InsertVisualButton"})
    pg.add("strip_note", 464, 124, 1424, 32,
           textbox("Cards follow the selected case (Base when none) • charts show all three cases • cash is company-level, not split by region", 10, TEXT2, align="right"), z=3000)
    kpi_row(pg, 188, [
        dict(label="REVENUE · NEXT 12 MONTHS", table="Financials", measure="Revenue (forecast horizon)", ctx_table="Financials",
             ctx_measure="Revenue (forecast horizon) vs actual label", ctx_color=("Financials", "Revenue (forecast horizon) vs actual color"), accent=BLUE, units=M, prec=1),
        dict(label="EBITDA · NEXT 12 MONTHS", table="Financials", measure="EBITDA (forecast horizon)", ctx_table="Financials",
             ctx_measure="EBITDA (forecast horizon) vs actual label", ctx_color=("Financials", "EBITDA (forecast horizon) vs actual color"), accent=TEAL, units=M, prec=2),
        dict(label=Dyn("Date", "ARR Tile Label"), table="Recurring Revenue", measure="ARR at forecast horizon", ctx_table="Recurring Revenue",
             ctx_measure="ARR at forecast horizon vs today label", ctx_color=("Recurring Revenue", "ARR at forecast horizon vs today color"), accent=GOLD, units=M, prec=1),
        dict(label=Dyn("Date", "Cash Tile Label"), table="Cash Flow", measure="Cash Balance at forecast horizon", ctx_table="Cash Flow",
             ctx_measure="Cash Balance at forecast horizon vs today label", ctx_color=("Cash Flow", "Cash Balance at forecast horizon vs today color"), accent=BLUE, units=M, prec=1),
    ], 4)
    v, ex = line_chart("Revenue: history vs forecast cases", Dyn("Date", "Forecast Chart Subtitle"), ("Date", "Year Month"),
                       [("Financials", "Revenue", "Actual"), ("Financials", "Revenue (budget)", "Budget"), ("Financials", "Revenue (base)", "Base"),
                        ("Financials", "Revenue (upside)", "Upside"), ("Financials", "Revenue (downside)", "Downside")],
                       {"Revenue": BLUE, "Revenue (budget)": GREY, "Revenue (base)": TEAL, "Revenue (upside)": UPS, "Revenue (downside)": DOWN},
                       dashed=("Revenue (budget)", "Revenue (upside)", "Revenue (downside)"), widths={"Revenue": 3, "Revenue (base)": 3}, units=M, prec=1,
                       filters=[measure_filter("Date", "Chart Window 24M", 1, "win24-rev")])
    pg.add("rev_fcst", 1272, 364, 616, 330, v, extra=ex)
    pg.add("r12m_outlook", MARGIN, 364, 1216, 330, r12m_chart())
    qf = [cat_filter("Scenario", "Scenario Type", ["Forecast"], "fc-scn")]
    v, ex = matrix("Scenario comparison",
                   "Next 12 months, EUR M • Upside and Downside change the Base drivers",
                   [("Scenario", "Scenario Case")],
                   [("Financials", "Revenue (forecast horizon) (EUR M)", "Revenue"), ("Financials", "EBITDA (forecast horizon) (EUR M)", "EBITDA"),
                    ("Financials", "EBITDA Margin (forecast horizon) (%)", "EBITDA %"), ("Financials", "EBITDA (forecast horizon) vs Base (EUR M)", "vs Base"),
                    ("Recurring Revenue", "Net New ARR (forecast horizon) (EUR M)", "Net new ARR"),
                    ("Recurring Revenue", "Net Revenue Retention (forecast horizon) (%)", "NRR")],
                   filters=qf, totals=False, row_pad=10, value_size=9, head_size=9)
    pg.add("scenarios", MARGIN, 718, 560, 322, v, extra=ex)
    v, ex = line_chart("Cash position", "Closing cash, EUR M • last 12 actual months and the 12 forecast months, all cases", ("Date", "Year Month"),
                       [("Cash Flow", "Cash Balance", "Actual"), ("Cash Flow", "Cash Balance (budget)", "Budget"), ("Cash Flow", "Cash Balance (base)", "Base"),
                        ("Cash Flow", "Cash Balance (upside)", "Upside"), ("Cash Flow", "Cash Balance (downside)", "Downside")],
                       {"Cash Balance": BLUE, "Cash Balance (budget)": GREY, "Cash Balance (base)": TEAL, "Cash Balance (upside)": UPS, "Cash Balance (downside)": DOWN},
                       dashed=("Cash Balance (budget)", "Cash Balance (upside)", "Cash Balance (downside)"), widths={"Cash Balance": 3, "Cash Balance (base)": 3}, units=M, prec=1,
                       filters=[measure_filter("Date", "Chart Window 24M", 1, "win24-cash")])
    pg.add("cash_fcst", 616, 718, 640, 322, v, extra=ex)
    v, ex = matrix("EBITDA sensitivity", "Next 12 months, EUR M • rows: revenue change • columns: opex change",
                   [("Revenue Sensitivity", "Revenue Sensitivity")], [("Financials", "EBITDA (sensitivity) (EUR M)", "EBITDA")], cols=[("Cost Sensitivity", "Cost Sensitivity")],
                   totals=False, row_pad=6, value_size=11, grad_cf={"EBITDA (sensitivity) (EUR M)": ("#F4C7C3", "#A8DCC1")})
    pg.add("sensitivity", 1280, 718, 608, 322, v, extra=ex)
    return pg


# ----------------------------------------------------------------------------- milestone 2.2: versions and full-year outlook
def combo_chart(title, subtitle, cat, col_ys, line_ys, colors, filters=None, sort=None, units=M, prec=1):
    """Columns (Y) with one or more reference lines (Y2) on the SAME axis (sharedAxis). cat = (table, column); *_ys = [(table, measure, display)]."""
    qs = {"Category": {"projections": [pc(cat[0], cat[1], active=True)]},
          "Y": {"projections": [pm(t, m, d) for (t, m, d) in col_ys]},
          "Y2": {"projections": [pm(t, m, d) for (t, m, d) in line_ys]}}
    objs = {"dataPoint": [{"properties": {"fill": clr(colors[m])}, "selector": {"metadata": f"{t}.{m}"}} for (t, m, d) in list(col_ys) + list(line_ys)],
            "lineStyles": [{"properties": {"strokeWidth": n(3), "lineStyle": s("dashed"), "showMarker": b(False)}, "selector": {"metadata": f"{t}.{m}"}}
                           for (t, m, d) in line_ys]}
    ax = axes(units=units, precision=prec, pref_width=60)
    ax["valueAxis"][0]["properties"]["sharedAxis"] = b(True)
    objs.update(ax)
    objs.update(legend(True))
    lp = {"show": b(True), "fontFamily": s(FONT), "fontSize": n(9), "color": clr(TEXT2), "labelPosition": s("OutsideEnd"),
          "labelDisplayUnits": n(units), "labelPrecision": i(prec)}
    objs["labels"] = [{"properties": {"show": b(False)}}] + [{"properties": lp, "selector": {"metadata": f"{t}.{m}"}} for (t, m, d) in col_ys]
    v = {"visualType": "lineClusteredColumnComboChart", "query": {"queryState": qs}, "objects": objs, "visualContainerObjects": vco(title, subtitle)}
    if sort:
        t, c, direction = sort
        v["query"]["sortDefinition"] = {"sort": [{"field": col(t, c), "direction": direction}], "isDefaultSort": False}
    return v, ({"filterConfig": {"filters": filters}} if filters else None)


def table_visual(title, subtitle, cols, sort=None, widths=None, totals=False, wrap_values=False):
    """cols = [(kind, table, name, display)] with kind 'c' (column) or 'm' (measure)."""
    proj = [pc(t, nm, d) if k == "c" else pm(t, nm, d) for (k, t, nm, d) in cols]
    objs = {
        "columnHeaders": [{"properties": {"fontFamily": s(FONT_SB), "fontSize": n(9), "fontColor": clr("#FFFFFF"), "backColor": clr(INK),
                                          "alignment": s("Center"), "wordWrap": b(True)}}],
        "values": [{"properties": {"fontFamily": s(FONT), "fontSize": n(9), "fontColorPrimary": clr(TEXT), "fontColorSecondary": clr(TEXT),
                                   "backColorPrimary": clr(CARD), "backColorSecondary": clr("#F6F8FB"), "wordWrap": b(wrap_values)}}],
        "grid": [{"properties": {"gridVertical": b(False), "gridHorizontal": b(True), "gridHorizontalColor": clr(GRID), "gridHorizontalWeight": n(1),
                                 "rowPadding": n(4), "outlineColor": clr(BORDER)}}],
        "total": [{"properties": {"totals": b(totals)}}],
    }
    if totals:
        objs["total"] = [{"properties": {"totals": b(True), "fontFamily": s(FONT_SB), "fontSize": n(9), "fontColor": clr(TEXT), "backColor": clr("#E8EDF5")}}]
    if widths:
        objs["columnWidth"] = [{"properties": {"value": n(w)}, "selector": {"metadata": f"{t}.{nm}"}} for (k, t, nm, d), w in zip(cols, widths)]
    v = {"visualType": "tableEx", "query": {"queryState": {"Values": {"projections": proj}}}, "objects": objs, "visualContainerObjects": vco(title, subtitle)}
    if sort:
        t, c, direction = sort
        v["query"]["sortDefinition"] = {"sort": [{"field": col(t, c), "direction": direction}], "isDefaultSort": False}
    return v, None


def version_slicer(pg, vid, x, w, table, column, head, sync=None, single=True):
    sv = slicer(table, column, head)
    if single:
        sv["objects"]["selection"] = [{"properties": {"singleSelect": b(True), "selectAllCheckboxEnabled": b(False)}}]
    if sync:
        sv["syncGroup"] = {"groupName": sync, "fieldChanges": True, "filterChanges": True}
    pg.add(vid, x, 96, w, 80, sv)
    return x + w + 16


def page_versions():
    pg = Page("versions", "Forecast Versions", "Forecasts published in Forecast Studio and how accurate the official ones were", 6,
              tab="Forecast Versions")
    header(pg)
    x = MARGIN
    # Grouped version selector: one single-select list; heading rows (Latest official / Earlier official forecasts / Visitor versions) sit above their versions,
    # newest first. A hierarchy slicer was tested and rejected: its closed state reads "Latest official (Version Group) + ...". Choosing a heading = no version chosen.
    x = version_slicer(pg, "sl_version", x, 260, "Version Selector", "Version Label", "Version (\u2605 = official)", sync="ver")
    x = version_slicer(pg, "sl_compare", x, 260, "Compare With", "Compare With", "Compare with")
    x = version_slicer(pg, "sl_metric", x, 240, "Chart Metric", "Metric", "Chart metric (line chart)")
    x = version_slicer(pg, "sl_acc", x, 250, "Forecast Accuracy", "Metric", "Accuracy metric (error charts)")
    pg.add("reset", x, 112, 120, 48, reset_button(), extra={"howCreated": "InsertVisualButton"})
    pg.add("strip_note", x + 136, 100, W - MARGIN - x - 136, 44,
           card("Scenario", "Compare Note", label_show=False, value_size=10, value_color=TEXT2, align="right"), z=3000)
    # What nothing selected means, and that visitor versions are opened by picking them (owner decision, 4.10i): visitor versions stay public.
    pg.add("default_view_note", x + 136, 150, W - MARGIN - x - 136, 24,
           textbox("Nothing selected = the latest official version (\u2605) only. Visitor versions show only when you pick one in the Version list.",
                   9, TEXT, align="right"), z=3010)
    kpi_row(pg, 188, [
        dict(label="VERSIONS PUBLISHED", table="Scenario", measure="Versions Published", ctx_table="Scenario", ctx_measure="Versions Subtitle", accent=BLUE),
        dict(label="LATEST OFFICIAL VERSION", table="Scenario", measure="Latest Version", ctx_table="Scenario", ctx_measure="Latest Version Published", accent=GOLD),
        dict(label="REVENUE \u00b7 SELECTED VERSION, 12 MONTHS", table="Scenario", measure="Version Revenue (12m)", ctx_table="Scenario",
             ctx_measure="Version Revenue Subtitle", accent=TEAL, units=M, prec=1),
        dict(label="EBITDA \u00b7 SELECTED VERSION, 12 MONTHS", table="Scenario", measure="Version EBITDA (12m)", ctx_table="Scenario",
             ctx_measure="Version EBITDA Subtitle", accent=UPS, units=M, prec=2),
    ], 4)
    v, ex = line_chart(Dyn("Scenario", "Chart Title"),
                       "Actual (solid) \u2022 selected version (dashed) \u2022 compare (dotted) \u2022 budget (grey) \u2022 12 months of actuals and the version's 12 forecast months",
                       ("Date", "Year Month"),
                       [("Scenario", "Chart Actual", "Actual"), ("Scenario", "Chart Selected Version", "Selected version"),
                        ("Scenario", "Chart Compare", "Compare with"), ("Scenario", "Chart Budget", "Budget")],
                       {"Chart Actual": BLUE, "Chart Selected Version": TEAL, "Chart Compare": DOWN, "Chart Budget": GREY},
                       dashed=("Chart Selected Version",), dotted=("Chart Compare",), widths={"Chart Actual": 3, "Chart Selected Version": 3}, units=M, prec=1, pref_width=10)
    pg.add("line", MARGIN, 364, 928, 300, v, extra=ex)
    vf = [cat_filter("Scenario", "Scenario Type", ["Version"], "acc")]
    FAT = "Forecast Accuracy"
    # --- forecast error (WAPE): one card = title, plain-English line, dynamic subtitle (metric in force), chart; the chosen version is strong, the others pale
    cx, cy, cw, chh = 984, 364, 452, 300
    pg.add("wape_card", cx, cy, cw, chh, shape(CARD, outline=BORDER, radius=8), z=100)
    pg.add("wape_title", cx + 16, cy + 10, cw - 32, 26, textbox("Forecast error by official version (WAPE)", 12, TEXT, bold=True), z=3000)
    pg.add("wape_plain", cx + 16, cy + 34, cw - 32, 60,
           textbox("How far each forecast was from what really happened (WAPE, % of the actual; lower is better). "
                   "Groups = method: Naive (last month repeated), Statistical, Published. Dark bar = chosen version.", 9, TEXT), z=3010)
    pg.add("wape_sub", cx + 16, cy + 94, cw - 32, 18, card(FAT, "Accuracy Subtitle", label_show=False, value_size=9, value_color=TEXT2, align="left", callout_fill=CARD), z=3020)
    # A bar-by-bar colour from a measure does not work in a chart with several measures, nor with the methods as the legend (both tested in Desktop).
    # It does work for a legend (Series) of versions: the bars are grouped by method (Naive | Statistical | Published), one bar per version, and the colour
    # measure of the series is strong for the version chosen in the Version selector and pale for the others. Only the chosen version prints its numbers.
    sel = {"data": [{"roles": ["Series"]}], "hierarchyMatching": 1}
    v, ex = column_chart("clusteredColumnChart", None, None, ("Accuracy Method", "Method"), [(FAT, "WAPE by method", "WAPE")], {"WAPE by method": BLUE},
                         filters=vf, lbl=True, lbl_prec=1, series=("Scenario", "Scenario"), legend_show=True)
    v["visualContainerObjects"] = compact_vco(None)
    v["objects"]["dataPoint"] = [{"properties": {"fill": {"solid": {"color": {"expr": mea_expr(FAT, "WAPE Version Color")}}}}, "selector": sel}]
    v["objects"]["labels"].append({"properties": {"color": {"solid": {"color": {"expr": mea_expr(FAT, "WAPE Label Color")}}}}, "selector": sel})
    pg.add("wape", cx + 4, cy + 114, cw - 8, chh - 118, v, extra=ex)
    # --- forecast value added
    fx, fw = 1460, 428
    pg.add("fva_card", fx, cy, fw, chh, shape(CARD, outline=BORDER, radius=8), z=100)
    pg.add("fva_title", fx + 16, cy + 10, fw - 32, 26, textbox("Forecast value added by judgement", 12, TEXT, bold=True), z=3000)
    pg.add("fva_plain", fx + 16, cy + 34, fw - 32, 60,
           textbox("Statistical error minus published error, in percentage points. Above 0: the forecast as published beat the statistical baseline; "
                   "below 0: it did not.", 9, TEXT), z=3010)
    pg.add("fva_sub", fx + 16, cy + 94, fw - 32, 18, textbox("Same metric as the left chart • strong colour = chosen version", 9, TEXT2), z=3020)
    v, ex = column_chart("clusteredColumnChart", None, None, ("Scenario", "Scenario"), [(FAT, "Forecast Value Added (pp)", "Value added (pp)")],
                         {"Forecast Value Added (pp)": UPS}, legend_show=False, filters=vf, lbl=True, lbl_prec=1,
                         point_color=(FAT, "Value Added Bar Color"))
    v["visualContainerObjects"] = compact_vco(None)
    pg.add("fva", fx + 4, cy + 114, fw - 8, chh - 118, v, extra=ex)
    v, ex = table_visual("Published versions", "Every version published in Forecast Studio; \u2605 marks the official monthly versions",
                         [("c", "Version List", "Version Label", "Version"), ("c", "Version List", "Kind", "Type"), ("c", "Version List", "As-of Date", "As-of"),
                          ("c", "Version List", "Published At (UTC)", "Published (UTC)"), ("c", "Version List", "Published By", "Published by"),
                          ("c", "Version List", "Forecast Case", "Case"), ("m", "Scenario", "Row Revenue (12m)", "Revenue 12m"),
                          ("m", "Scenario", "Row EBITDA (12m)", "EBITDA 12m"), ("m", "Scenario", "Row EBITDA Margin (%)", "EBITDA %"),
                          ("m", "Scenario", "Row ARR at End", "ARR at end"), ("m", "Scenario", "Row Cash at End", "Cash at end"),
                          ("c", "Version List", "Comment", "Comment")],
                         sort=("Version List", "Version Label", "Ascending"),
                         widths=[88, 62, 70, 100, 104, 44, 78, 78, 56, 78, 78, 370], wrap_values=True)  # the comment is read in full (4.10i): "Method change: ..."
    pg.add("versions", MARGIN, 800, 1216, 240, v, extra=ex)
    # Item 9 (4.11d): the comment of the chosen version is also shown in full, wrapped, above the list (a long "Method change: ..." text is cut in a narrow table cell).
    v, ex = table_visual(None, None, [("m", "Scenario", "Selected Version Comment", "Comment of the selected version")], widths=[1176], wrap_values=True)
    pg.add("version_comment", MARGIN, 688, 1216, 104, v, extra=ex)
    v, ex = matrix(Dyn("Scenario", "What Changed Title"), Dyn("Scenario", "What Changed Subtitle"), [("Profit and Loss Line", "Profit and Loss Line")],
                   [("Profit and Loss Line", "P&L Version", "Selected"), ("Profit and Loss Line", "P&L Compare", "Compare with"),
                    ("Profit and Loss Line", "P&L Version vs Compare", "Change"), ("Profit and Loss Line", "P&L Version vs Compare (%)", "Change %")],
                   totals=False, row_pad=1, value_size=9, head_size=9)
    pg.add("changed", 1272, 688, 616, 352, v, extra=ex)
    return pg


FCST_LIGHT = "#8FB8DE"   # forecast columns: lighter than the actual blue
REF_GOLD = "#E0A526"     # the reference bar (System Base, or the latest official version when System Base is the source)


def measure_filter(table, measure, value, key):
    """Visual-level filter 'measure is <value>' (used on the source slicer: only sources that reach the year end are listed)."""
    return {
        "name": "Filter" + hid("mflt", key, table, measure)[:20] + "0000",
        "field": mea(table, measure),
        "type": "Advanced",
        "filter": {
            "Version": 2,
            "From": [{"Name": "f", "Entity": table, "Type": 0}],
            "Where": [{"Condition": {"Comparison": {
                "ComparisonKind": 0,
                "Left": {"Measure": {"Expression": {"SourceRef": {"Source": "f"}}, "Property": measure}},
                "Right": {"Literal": {"Value": f"{value}L"}}}}}],
        },
        "howCreated": "User",
    }


def combo2(vtype, title, subtitle, cat, col_ys, line_ys, colors, shared=True, units=M, prec=1, val_show=True, grid=True, col_labels=False,
           line_labels=False, line_visible=True, line_dashed=(), transparent=(), legend_show=True, y2_units=M, y2_prec=1, filters=None, sort=None, line_width=3, pref_width=None,
           val_start=None, legend_pos="TopRight", line_hidden=()):
    """Columns (Y, clustered or stacked by vtype) and lines (Y2). Lines on the same axis when shared. A line can be invisible and only carry data labels (above the bars)."""
    qs = {"Category": {"projections": [pc(cat[0], cat[1], active=True)]},
          "Y": {"projections": [pm(t, m, d) for (t, m, d) in col_ys]},
          "Y2": {"projections": [pm(t, m, d) for (t, m, d) in line_ys]}}
    dp = []
    for (t, m, d) in list(col_ys) + list(line_ys):
        props = {"fill": clr(colors[m])}
        if m in transparent:
            props["fillTransparency"] = n(100)
        dp.append({"properties": props, "selector": {"metadata": f"{t}.{m}"}})
    objs = {"dataPoint": dp,
            "lineStyles": [{"properties": {"strokeShow": b(True), "strokeTransparency": n(0 if (line_visible and m not in line_hidden) else 100), "strokeWidth": n(line_width), "lineStyle": s("dashed" if m in line_dashed else "solid"), "showMarker": b(False)},
                            "selector": {"metadata": f"{t}.{m}"}} for (t, m, d) in line_ys]}
    ax = axes(units=units, precision=prec, pref_width=pref_width, val_show=val_show, grid=grid and val_show, inner_padding=8, val_start=val_start)
    ax["valueAxis"][0]["properties"]["sharedAxis"] = b(shared)
    objs.update(ax)
    if not shared:
        vp = ax["valueAxis"][0]["properties"]
        vp.update({"secShow": b(True), "secFontFamily": s(FONT), "secFontSize": n(9), "secLabelColor": clr(TEXT2), "secShowAxisTitle": b(False),
                   "secLabelDisplayUnits": n(y2_units), "secLabelPrecision": i(y2_prec), "alignZeros": b(True)})
    objs.update(legend(legend_show, pos=legend_pos))
    if line_labels and not col_labels:
        # labels on for the line series (data labels above the bars), explicitly off for every column series
        lbls = [{"properties": {"show": b(True), "fontFamily": s(FONT_SB), "fontSize": n(9), "color": clr(TEXT), "labelPosition": s("Above"),
                                "labelDisplayUnits": n(1), "labelPrecision": i(0)}}]
        for (t, m, d) in col_ys:
            lbls.append({"properties": {"show": b(False)}, "selector": {"metadata": f"{t}.{m}"}})
    else:
        lbls = [{"properties": {"show": b(False)}}]
        for (t, m, d) in col_ys:
            if col_labels and m in col_labels:
                lbls.append({"properties": {"show": b(True), "fontFamily": s(FONT), "fontSize": n(9), "color": clr(TEXT2), "labelPosition": s("OutsideEnd"),
                                            "labelDisplayUnits": n(units), "labelPrecision": i(prec)}, "selector": {"metadata": f"{t}.{m}"}})
    objs["labels"] = lbls
    v = {"visualType": vtype, "query": {"queryState": qs}, "objects": objs, "visualContainerObjects": vco(title, subtitle)}
    if sort:
        t, c, direction = sort
        v["query"]["sortDefinition"] = {"sort": [{"field": col(t, c), "direction": direction}], "isDefaultSort": False}
    return v, ({"filterConfig": {"filters": filters}} if filters else None)


def waterfall2(title, subtitle, step_table, step_col, base, total, inc, dec, pos, val_show=True, table="Financials"):
    """Waterfall as stacked columns (invisible base, totals, increases, decreases) plus an invisible line whose data labels sit above every bar."""
    ys = [(table, base, "Base"), (table, total, "Total"), (table, inc, "Increase"), (table, dec, "Decrease")]
    return combo2("lineStackedColumnComboChart", title, subtitle, (step_table, step_col), ys, [(table, pos, "Label")],
                  {base: GREY, total: BLUE, inc: POS, dec: NEG, pos: TEXT2}, shared=True, units=M, prec=0, val_show=val_show, grid=False,
                  line_visible=False, line_labels={pos}, transparent=(base,), legend_show=False,
                  sort=(step_table, step_col + " Order", "Ascending"))


def gap_bridge(title, subtitle, kind="ARR"):
    """Gap to budget built up from zero (ARR: opening gap, new business, expansion, contraction, churn, total; cash: opening gap, EBITDA, taxes, interest,
    working capital, capex, total). Floating bars are stacked columns: an invisible base, a total bar, and an improving (green) / worsening (red) part for each
    side of zero; an invisible line carries the labels."""
    F = "Financials"
    st = "ARR Gap Bridge Step" if kind == "ARR" else "Cash Gap Bridge Step"
    pre = "FYO ARRG" if kind == "ARR" else "FYO CASHG"
    what = "ARR" if kind == "ARR" else "cash"
    cols = [(F, f"{pre} Base", "Base"), (F, f"{pre} Total", f"Total {what} gap"), (F, f"{pre} Up Neg", "Better than budget"),
            (F, f"{pre} Up Pos", "Better than budget (above 0)"), (F, f"{pre} Down Neg", "Worse than budget"), (F, f"{pre} Down Pos", "Worse than budget (above 0)")]
    colors = {f"{pre} Base": GREY, f"{pre} Total": BLUE, f"{pre} Up Neg": POS, f"{pre} Up Pos": POS, f"{pre} Down Neg": NEG, f"{pre} Down Pos": NEG,
              f"{pre} Label Pos": TEXT2}
    return combo2("lineStackedColumnComboChart", title, subtitle, (st, st), cols, [(F, f"{pre} Label Pos", "Label")], colors, shared=True, units=K, prec=0,
                  val_show=True, grid=True, line_visible=False, line_labels=True, transparent=(f"{pre} Base",), legend_show=False,
                  sort=(st, st + " Order", "Ascending"))


def outlook_chrome(pg, metric_label=None, metric_w=190, metric_values=None):
    """Header; Forecast source slicer (only sources that reach the year end; the latest official version by default), Fiscal year slicer (both synchronised across the two
    outlook pages), optional metric slicer, reset, title and source note."""
    header(pg)
    x = MARGIN
    sv = slicer("Outlook Source", "Source", "Forecast source (★ = official)")
    # Single select but NOT strict (4.11e): a strict single select makes Desktop pick the first item itself and save it, which pinned FC Dec-26 for good.
    # Nothing selected = the latest official version, read by the measure Outlook Source Key (like the Version slicer on Forecast Versions).
    sv["objects"]["selection"] = [{"properties": {"singleSelect": b(True), "selectAllCheckboxEnabled": b(False)}}]
    sv["syncGroup"] = {"groupName": "osrc", "fieldChanges": True, "filterChanges": True}
    if os.environ.get("OUTLOOK_SOURCE"):   # screenshot build only: preselect a source (the shipped report has no preselection: the latest official version is the default)
        sv["objects"]["general"] = [{"properties": {"filter": {"filter": {
            "Version": 2, "From": [{"Name": "t", "Entity": "Outlook Source", "Type": 0}],
            "Where": [{"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": "Source"}}],
                                            "Values": [[{"Literal": {"Value": "'" + os.environ["OUTLOOK_SOURCE"] + "'"}}]]}}}]}}}}]
    pg.add("sl_source", x, 96, 260, 80, sv, extra={"filterConfig": {"filters": [measure_filter("Financials", "FYO Source Covers FY", 1, "osrc")]}})
    x += 276
    sv = slicer("FY Selector", "Fiscal Year", "Fiscal year")
    sv["syncGroup"] = {"groupName": "fy", "fieldChanges": True, "filterChanges": True}
    pg.add("sl_fy", x, 96, 140, 80, sv)
    x += 156
    if metric_label:
        sv = slicer("Chart Metric", "Metric", metric_label)
        sv["objects"]["selection"] = [{"properties": {"strictSingleSelect": b(True), "selectAllCheckboxEnabled": b(False)}}]
        extra = {"filterConfig": {"filters": [cat_filter("Chart Metric", "Metric", metric_values, "drv-metric")]}} if metric_values else None
        pg.add("sl_metric", x, 96, metric_w, 80, sv, extra=extra)
        x += metric_w + 16
    pg.add("reset", x, 112, 120, 48, reset_button(), extra={"howCreated": "InsertVisualButton"})
    x += 136
    pg.add("panel_title", x, 100, W - MARGIN - x, 36,
           card("Financials", "Outlook Panel Title", label_show=False, value_size=16, value_color=INK, align="left"), z=3000)
    pg.add("source_note", x, 138, W - MARGIN - x, 36,
           card("Financials", "FYO Source Note", label_show=False, value_size=10, value_color=TEXT2, align="left"), z=3000)


def outlook_tiles(pg, y):
    """Four tiles: outlook value, gap to budget (EUR and %) in the variance colour, change against the prior fiscal year, and the reference outlook (System Base)."""
    F = "Financials"
    tiles = [("FY REVENUE · OUTLOOK", "Revenue", BLUE, 1), ("FY EBITDA · OUTLOOK", "EBITDA", TEAL, 2),
             ("ARR AT FY END · OUTLOOK", "ARR", GOLD, 1), ("CASH AT FY END · OUTLOOK", "Cash", BLUE, 1)]
    w = int((CONTENT_W - GAP * 3) / 4)
    x = MARGIN
    for (label, m, accent, prec) in tiles:
        pg.add("t_bg_" + m, x, y, w, 164, shape(CARD, outline=BORDER, radius=8), z=100)
        pg.add("t_acc_" + m, x, y + 14, 4, 136, shape(accent), z=150)
        pg.add("t_val_" + m, x + 12, y + 6, w - 24, 76, card(F, f"FYO {m} Outlook", label, units=M, prec=prec, value_size=26), z=4000)
        pg.add("t_gap_" + m, x + 12, y + 84, w - 24, 26,
               card(F, f"FYO {m} Gap Text", label_show=False, value_size=12, color_measure=(F, f"FYO {m} Gap color")), z=4100)
        pg.add("t_py_" + m, x + 12, y + 110, w - 24, 24, card(F, f"FYO {m} PY Text", label_show=False, value_size=11, value_color=TEXT2), z=4200)
        pg.add("t_ref_" + m, x + 12, y + 134, w - 24, 24, card(F, f"FYO {m} Ref Text", label_show=False, value_size=10, value_color="#9A6A00"), z=4300)
        x += w + GAP


def metric_buttons(x, w):
    """Revenue | EBITDA | ARR | Cash in one row (a horizontal slicer on Chart Metric; single choice, Revenue when nothing else is chosen)."""
    sv = slicer("Chart Metric", "Metric", "Metric", mode="Basic")
    sv["objects"]["general"] = [{"properties": {"orientation": n(1)}}]
    sv["objects"]["header"] = [{"properties": {"show": b(False)}}]
    sv["objects"]["selection"] = [{"properties": {"strictSingleSelect": b(True), "selectAllCheckboxEnabled": b(False)}}]
    sv["visualContainerObjects"]["background"] = [{"properties": {"show": b(False)}}]
    sv["visualContainerObjects"]["border"] = [{"properties": {"show": b(False)}}]
    sv["visualContainerObjects"]["padding"] = [{"properties": {"top": n(2), "bottom": n(2), "left": n(4), "right": n(4)}}]
    return sv


def page_outlook():
    pg = Page("outlook", "Full-Year Outlook", "Actual year to date plus the forecast for the rest of the year, against the full-year budget", 7,
              tab="Full-Year Outlook")
    outlook_chrome(pg)
    F, PL, RT = "Financials", "Profit and Loss Line", "Outlook P&L Row"
    outlook_tiles(pg, 188)
    pg.add("tiles_note", MARGIN, 354, CONTENT_W, 20, card("Financials", "FYO Tiles Note", label_show=False, value_size=9, value_color=TEXT2, align="left", callout_fill=CANVAS), z=4400)
    cols = [("P&L FY Actual YTD", "Actual YTD"), ("P&L FY Budget YTD", "Budget YTD"), ("P&L FY Var YTD", "Var YTD"),
            ("P&L FY Remaining", "Remaining forecast"), ("P&L FY Outlook", "Outlook FY"), ("P&L FY Budget", "Budget FY"),
            ("P&L FY Var", "Var FY"), ("P&L FY Var %", "Var %"), ("P&L FY Prior Year", "Prior FY actual"), ("P&L FY vs PY %", "vs PY %")]
    v, ex = matrix("Profit and loss outlook vs budget",
                   "EUR thousands • green = favourable, red = unfavourable",
                   [(RT, "Row Label")], [(PL, m, d) for (m, d) in cols],
                   totals=False, row_pad=3, value_size=10, head_size=9,
                   font_cf={"P&L FY Var YTD": (PL, "P&L FY Var YTD color"), "P&L FY Var": (PL, "P&L FY Var color"), "P&L FY Var %": (PL, "P&L FY Var color")})
    v["query"]["queryState"]["Rows"]["projections"][0]["displayName"] = "P&L line"
    pg.add("pl_outlook", MARGIN, 376, 1216, 400, v, extra=ex)
    # accounts: choose the lines whose accounts should be listed (nothing chosen = lines only); works the same in Desktop and in the service
    sv = slicer("Outlook Expand", "Line to open", "Show accounts for", mode="Basic")
    sv["objects"]["general"] = [{"properties": {"orientation": n(1)}}]
    sv["objects"]["header"] = [{"properties": {"show": b(False)}}]
    sv["objects"]["selection"] = [{"properties": {"selectAllCheckboxEnabled": b(False)}}]
    sv["objects"]["items"] = [{"properties": {"fontFamily": s(FONT), "textSize": n(9), "fontColor": clr(TEXT)}}]
    if os.environ.get("OUTLOOK_PROOF"):   # screenshot build only: Revenue and Cost of Goods Sold chosen
        sv["objects"]["general"][0]["properties"]["filter"] = {"filter": {
            "Version": 2, "From": [{"Name": "t", "Entity": "Outlook Expand", "Type": 0}],
            "Where": [{"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": "Line to open"}}],
                                            "Values": [[{"Literal": {"Value": "'Revenue'"}}], [{"Literal": {"Value": "'Cost of Goods Sold'"}}]]}}}]}}
    sv["visualContainerObjects"]["background"] = [{"properties": {"show": b(False)}}]
    sv["visualContainerObjects"]["border"] = [{"properties": {"show": b(False)}}]
    sv["visualContainerObjects"]["padding"] = [{"properties": {"top": n(2), "bottom": n(2), "left": n(4), "right": n(4)}}]
    pg.add("expand_label", MARGIN + 1216 - 16 - 780, 386, 118, 24, textbox("Show accounts for:", 9, TEXT2, bold=True), z=90000)
    pg.add("expand_slicer", MARGIN + 1216 - 16 - 660, 380, 660, 38, sv, z=90001)
    v, ex = waterfall2("EBITDA bridge: budget to outlook", "FY EBITDA, EUR k • green helps, red hurts • revenue gap, then cost lines against their full-year budget",
                       "EBITDA Bridge Step", "EBITDA Bridge Step", "FYO Bridge Base", "FYO Bridge Total", "FYO Bridge Increase", "FYO Bridge Decrease", "FYO Bridge Label Pos")
    pg.add("ebitda_bridge", 1272, 376, 616, 296, v, extra=ex)
    ys = [(F, "FYO Evolution Budget", "FY budget"), (F, "FYO Evolution Outlook", "Outlook as published"), (F, "FYO Evolution Reference", "System Base today (reference)")]
    v, ex = column_chart("clusteredColumnChart", Dyn(F, "FYO Evolution Title"),
                         "First bar = full-year budget, then each official version that reaches the year end, oldest first • gold = System Base today (reference)",
                         ("Outlook Evolution", "Item"), ys, {"FYO Evolution Budget": GREY, "FYO Evolution Outlook": BLUE, "FYO Evolution Reference": REF_GOLD}, legend_show=True,
                         lbl=True, lbl_units=M, lbl_prec=1, lbl_pos="OutsideEnd", gap=60, overlap=True)
    pg.add("evolution", MARGIN, 800, 1216, 240, v, extra=ex)
    pg.add("metric_buttons", MARGIN + 1216 - 16 - 420, 806, 420, 40, metric_buttons(0, 0), z=90000)
    v, ex = column_chart("clusteredBarChart", "Largest full-year variances by account",
                         "Top 10 by absolute EUR gap, largest first • EUR k and % of budget • green = favourable, red = unfavourable",
                         ("Account", "Account Label"), [(F, "FYO Account Top10 Favourable", "Favourable"), (F, "FYO Account Top10 Unfavourable", "Unfavourable")],
                         {"FYO Account Top10 Favourable": POS, "FYO Account Top10 Unfavourable": NEG}, legend_show=False,
                         lbl=True, lbl_units=1, lbl_prec=0, lbl_pos="OutsideEnd", horizontal=True, gap=35, overlap=True,
                         sort=(F, "FYO Account Top10 Size", "Descending"), val_end=None,
                         tooltips=[(F, "FYO Account Top10 Size", "Absolute gap, EUR")])
    pg.add("top_accounts", 1272, 696, 616, 344, v, extra=ex)
    return pg


def page_drivers():
    pg = Page("drivers", "Outlook Drivers", "Monthly phasing, gap to budget, ARR gap and where the gap comes from", 8, tab="Outlook Drivers")
    outlook_chrome(pg, "Metric (phasing and gap charts)", metric_w=270, metric_values=["Revenue", "EBITDA", "ARR"])
    F = "Financials"
    v, ex = combo_chart(Dyn(F, "FYO Phasing Title"), Dyn(F, "FYO Phasing Subtitle"),
                        ("Date", "Year Month"), [(F, "FYO Phase Actual", "Actual"), (F, "FYO Phase Forecast", "Forecast")], [(F, "FYO Phase Budget", "Budget")],
                        {"FYO Phase Actual": BLUE, "FYO Phase Forecast": FCST_LIGHT, "FYO Phase Budget": GREY})
    pg.add("phasing", MARGIN, 188, 1216, 268, v, extra=ex)
    v, ex = combo2("lineStackedColumnComboChart", Dyn(F, "FYO Gap By Month Title"), Dyn(F, "FYO Gap By Month Subtitle"), ("Date", "Year Month"),
                   [(F, "FYO Phase Gap Above", "Above"), (F, "FYO Phase Gap Below", "Below")], [(F, "FYO Phase Cum Gap", "Cumulative")],
                   {"FYO Phase Gap Above": POS, "FYO Phase Gap Below": NEG, "FYO Phase Cum Gap": INK}, shared=False, units=K, prec=0, y2_units=M, y2_prec=1, legend_show=False)
    pg.add("gap_by_month", 1272, 188, 616, 268, v, extra=ex)
    cw = int((CONTENT_W - GAP) / 2)
    x1, x2 = MARGIN, MARGIN + cw + GAP
    v, ex = gap_bridge("ARR gap bridge " + chr(183) + " ARR only", Dyn(F, "FYO ARRG Subtitle"))
    pg.add("arr_waterfall", x1, 472, cw, 292, v, extra=ex)
    v, ex = gap_bridge("Cash gap bridge " + chr(183) + " cash only", Dyn(F, "FYO CASHG Subtitle"), kind="CASH")
    pg.add("cash_waterfall", x2, 472, cw, 292, v, extra=ex)
    for (vid, x, tbl, tmeas) in (("gap_region", x1, "Region", "FYO Region Gap Title"), ("gap_product", x2, "Product", "FYO Product Gap Title")):
        v, ex = column_chart("clusteredBarChart", Dyn(F, tmeas), Dyn(F, "FYO Gap Split Subtitle"),
                             (tbl, tbl), [(F, "FYO Gap Above", "Above budget"), (F, "FYO Gap Below", "Below budget")],
                             {"FYO Gap Above": POS, "FYO Gap Below": NEG}, legend_show=False,
                             lbl=True, lbl_units=1, lbl_prec=0, lbl_pos="OutsideEnd", horizontal=True, gap=35, overlap=True,
                             sort=(F, "FYO Metric Gap", "Ascending"))
        pg.add(vid, x, 780, cw, 260, v, extra=ex)
    return pg


# ----------------------------------------------------------------------------- AP & Automation (milestone 2.3)
AP, APL, APJ = "AP Invoice", "AP Invoice Line", "AP Journal Line"
AP_ID = hid("page", "ap")
INVOICE_ID = hid("page", "invoice")
ACCT_INV_ID = hid("page", "acctinv")
PRIVACY_NOTE = "Seed and generated invoices are shown in full • visitor uploads are masked (vendor, invoice number, descriptions, AI reasons)"


def page_ap():
    pg = Page("ap", "AP & Automation", "What the AI invoice app does: invoices processed, coding accuracy, speed, cost and where the spend goes", 9, tab="AP & Automation")
    pg.id = AP_ID
    header(pg)
    x = MARGIN
    for (table, column, head, w) in ((AP, "Vendor Name", "Vendor", 260), (AP, "Status", "Status", 176), (AP, "Source", "Source", 176)):
        pg.add("sl_" + head, x, 96, w, 80, slicer(table, column, head))
        x += w + 16
    pg.add("reset", x, 112, 120, 48, reset_button(), extra={"howCreated": "InsertVisualButton"})
    pg.add("privacy", x + 136, 118, W - MARGIN - x - 136, 36, textbox(PRIVACY_NOTE, 10, TEXT2, align="right"), z=3000)
    S = dict(size=26, label_size=9, ctx_size=10)   # eight tiles: a little smaller so labels and subtitles are not cut off
    kpi_row(pg, 188, [
        dict(label="INVOICES PROCESSED", table=AP, measure="AP Invoices Processed", ctx_table=AP, ctx_measure="AP Processed Subtitle", accent=BLUE, **S),
        dict(label="POSTED", table=AP, measure="AP Invoices Posted", ctx_table=AP, ctx_measure="AP Posted Subtitle", accent=TEAL, **S),
        dict(label="REVERSED", table=AP, measure="AP Invoices Reversed", ctx_table=AP, ctx_measure="AP Reversed Subtitle", accent=DOWN, **S),
        dict(label="NET SPEND · POSTED", table=APL, measure="AP Spend (net)", ctx_table=APL, ctx_measure="AP Spend Subtitle", accent=GOLD, units=M, prec=2, **S),
        dict(label="AUTO-CODING ACCURACY", table=APL, measure="AP Auto-Coding Accuracy", ctx_table=APL, ctx_measure="AP Auto-Coding Subtitle", accent=UPS, **S),
        dict(label="AVG CONFIDENCE", table=AP, measure="AP Avg Extraction Confidence", ctx_table=AP, ctx_measure="AP Confidence Subtitle", accent=BLUE, **S),
        dict(label="AVG PROCESSING TIME", table=AP, measure="AP Avg Processing Seconds", ctx_table=AP, ctx_measure="AP Processing Subtitle", accent=TEAL, **S),
        dict(label="AI COST PER INVOICE", table=AP, measure="AP AI Cost per Invoice (USD)", ctx_table=AP, ctx_measure="AP AI Cost Subtitle", accent=GREY, **S),
    ], 8)
    half = int((CONTENT_W - GAP) / 2)
    v, ex = column_chart("columnChart", "Invoices per week by status", "Week of posting (Monday) • posted and reversed invoices",
                         (AP, "Posting Week"), [(AP, "AP Invoices Posted", "Posted"), (AP, "AP Invoices Reversed", "Reversed")],
                         {"AP Invoices Posted": BLUE, "AP Invoices Reversed": DOWN}, legend_show=True, lbl=True, lbl_prec=0)
    v["objects"]["labels"][0]["properties"]["color"] = clr("#FFFFFF")   # labels sit inside the bars
    pg.add("weekly", MARGIN, 364, half, 340, v, extra=ex)
    v, ex = column_chart("clusteredBarChart", "Spend by account", "Net, excl. VAT • posted invoices • EUR thousands, largest first",
                         ("Account", "Account Label"), [(APL, "AP Spend (net)", "Net spend")], {"AP Spend (net)": BLUE}, legend_show=False,
                         lbl=True, lbl_units=K, lbl_prec=0, lbl_pos="OutsideEnd", horizontal=True, gap=30, sort=(APL, "AP Spend (net)", "Descending"))
    pg.add("by_account", MARGIN + half + GAP, 364, half, 340, v, extra=ex)
    y2, h2 = 728, 312
    v, ex = column_chart("clusteredBarChart", "Spend by vendor (top 10)", "Net, excl. VAT • posted invoices • EUR thousands • uploads = 'Visitor upload'",
                         (AP, "Vendor Name"), [(APL, "AP Vendor Spend (top 10)", "Net spend")], {"AP Vendor Spend (top 10)": TEAL}, legend_show=False,
                         lbl=True, lbl_units=K, lbl_prec=0, lbl_pos="OutsideEnd", horizontal=True, gap=30, sort=(APL, "AP Vendor Spend (top 10)", "Descending"))
    pg.add("by_vendor", MARGIN, y2, 520, h2, v, extra=ex)
    v, ex = column_chart("clusteredBarChart", "Spend by department", "Net, excl. VAT • posted invoices • EUR thousands",
                         ("Department", "Department Label"), [(APL, "AP Spend (net)", "Net spend")], {"AP Spend (net)": GOLD}, legend_show=False,
                         lbl=True, lbl_units=K, lbl_prec=0, lbl_pos="OutsideEnd", horizontal=True, gap=30, sort=(APL, "AP Spend (net)", "Descending"))
    pg.add("by_department", MARGIN + 520 + GAP, y2, 440, h2, v, extra=ex)
    tx = MARGIN + 520 + GAP + 440 + GAP
    v, ex = table_visual("Recent invoices", "Newest first • right-click an invoice, Drill through, Invoice detail",
                         [("c", AP, "Invoice Key", "#"), ("c", AP, "Invoice Number", "Invoice"), ("c", AP, "Vendor Name", "Vendor"),
                          ("c", AP, "Posting Date", "Posted"), ("c", AP, "Gross Amount EUR", "Gross EUR"), ("c", AP, "Status", "Status"),
                          ("c", AP, "Extraction Confidence", "Confidence"), ("c", AP, "Source", "Source")],
                         sort=(AP, "Posting Date", "Descending"), widths=[38, 124, 188, 90, 98, 70, 84, 60])
    pg.add("recent", tx, y2, W - MARGIN - tx, h2, v, extra=ex)
    return pg


def int_filter(table, column, value, key):
    f = cat_filter(table, column, [], key)
    f["filter"]["Where"][0]["Condition"]["In"]["Values"] = [[{"Literal": {"Value": f"{value}L"}}]]
    return f


def page_invoice(proof=None):
    """The drill-through page. proof = an invoice key: a normal visible page filtered to that invoice (screenshot builds only, INVOICE_PROOF=9,1)."""
    if proof is None:
        pg = Page("invoice", "Invoice detail", "Drill-through: one invoice with its lines and journal entries", 10, tab="Invoice detail")
        pg.id = INVOICE_ID
        pg.kind = "Drillthrough"
        pg.bound = (AP, "Invoice Key")
    else:
        pg = Page("invoice_p" + proof, "Invoice detail", "Drill-through: one invoice with its lines and journal entries", 12, tab="Invoice proof " + proof)
        pg.filters = [int_filter(AP, "Invoice Key", proof, "proof" + proof)]
    header(pg, back=True)
    pg.add("back", 1768, 20, 120, 48, back_button(), extra={"howCreated": "InsertVisualButton"}, z=2200)
    tiles = [("VENDOR", AP, "AP Detail Vendor", 3.4, 16, BLUE), ("INVOICE NUMBER", AP, "AP Detail Number", 2.2, 16, BLUE),
             ("AMOUNT PAYABLE (EUR, GROSS)", AP, "AP Detail Gross EUR", 2.3, 20, GOLD), ("GROSS, INVOICE CURRENCY", AP, "AP Detail Gross Local", 2.4, 16, TEAL),
             ("STATUS", AP, "AP Detail Status", 1.4, 16, DOWN), ("SOURCE", AP, "AP Detail Source", 1.4, 16, GREY)]
    tw = sum(t[3] for t in tiles)
    avail = CONTENT_W - GAP * (len(tiles) - 1)
    x = MARGIN
    for (label, tbl, m, wt, size, accent) in tiles:
        w = int(avail * wt / tw)
        pg.add("hd_bg_" + m, x, 104, w, 104, shape(CARD, outline=BORDER, radius=8), z=100)
        pg.add("hd_acc_" + m, x, 116, 4, 80, shape(accent), z=150)
        pg.add("hd_val_" + m, x + 12, 110, w - 24, 92,
               card(tbl, m, label, value_size=size, label_size=9, units=(1 if m == "AP Detail Gross EUR" else None), prec=2), z=4000)
        x += w + GAP
    pg.add("hd_dates", MARGIN, 216, 820, 28, card(AP, "AP Detail Dates", label_show=False, value_size=11, value_color=TEXT2), z=4000)
    pg.add("hd_fx", 868, 216, 420, 28, card(AP, "AP Detail FX Rate", label_show=False, value_size=11, value_color=TEXT2), z=4000)
    pg.add("hd_note", 1296, 216, W - MARGIN - 1296, 28, card(AP, "AP Detail Privacy Note", label_show=False, value_size=11, value_color="#9A6A00", align="right",
                                                                              callout_fill=CANVAS), z=4000)  # canvas-coloured pill: an empty note leaves no white box
    v, ex = table_visual("Invoice lines", "AI coding of each line • amounts in EUR, excluding VAT",
                         [("c", APL, "Line Number", "#"), ("c", APL, "Description", "Description"), ("c", APL, "Quantity", "Qty"),
                          ("c", APL, "Net Amount", "Net EUR"), ("c", "Account", "Account", "Account"), ("c", "Department", "Department", "Department"),
                          ("c", "Region", "Region", "Region"), ("c", APL, "Coding Confidence", "AI confidence"), ("c", APL, "Coding Reason", "AI reason"),
                          ("c", APL, "Coding Outcome", "Coding")],
                         sort=(APL, "Line Number", "Ascending"), widths=[40, 300, 50, 100, 190, 150, 110, 96, 330, 110], totals=False)
    pg.add("lines", MARGIN, 260, CONTENT_W, 300, v, extra=ex)
    lw = 1100
    v, ex = table_visual("Journal entry lines", "Every line of the entries posted for this invoice • totals show debit = credit",
                         [("c", APJ, "Journal Entry Key", "Entry #"), ("c", APJ, "Entry Type", "Entry"), ("c", APJ, "Line Number", "Line"),
                          ("c", "Ledger Account", "Ledger Account Code", "Ledger code"), ("c", "Ledger Account", "Ledger Account Name", "Ledger account"),
                          ("m", APJ, "AP Debit Total", "Debit EUR"), ("m", APJ, "AP Credit Total", "Credit EUR")],
                         sort=(APJ, "Journal Entry Key", "Ascending"), widths=[60, 80, 46, 80, 250, 130, 130], totals=True)
    pg.add("journal", MARGIN, 584, lw, 456, v, extra=ex)
    rx = MARGIN + lw + GAP
    rw = W - MARGIN - rx
    cw = int((rw - 2 * 16) / 3)
    for k, (label, m, accent, size) in enumerate((("DEBIT TOTAL", "AP Debit Total", BLUE, 16), ("CREDIT TOTAL", "AP Credit Total", TEAL, 16),
                                                  ("CHECK", "AP Journal Balance Check", UPS, 11))):
        xx = rx + k * (cw + 16)
        pg.add("bal_bg_" + m, xx, 584, cw, 96, shape(CARD, outline=BORDER, radius=8), z=100)
        pg.add("bal_acc_" + m, xx, 596, 4, 72, shape(accent), z=150)
        pg.add("bal_val_" + m, xx + 12, 588, cw - 20, 88,
               card(APJ, m, label, value_size=size, label_size=9, units=(1 if m != "AP Journal Balance Check" else None), prec=2), z=4000)
    v, ex = table_visual("History: post and reversal in time order", "A reversed invoice has both entries • oldest first",
                         [("c", APJ, "Posted At (UTC)", "Posted at (UTC)"), ("c", APJ, "Entry Type", "Entry"), ("c", APJ, "Journal Entry Key", "Entry #"),
                          ("m", APJ, "AP Debit Total", "Debit EUR"), ("m", APJ, "AP Credit Total", "Credit EUR")],
                         sort=(APJ, "Posted At (UTC)", "Ascending"), widths=[150, 70, 60, 110, 110])
    pg.add("history", rx, 704, rw, 336, v, extra=ex)
    return pg


def page_acct_invoices(proof=None):
    if proof is None:
        pg = Page("acctinv", "Account invoices", "Drill-through from Account detail: invoices with lines coded to the selected account", 11, tab="Account invoices")
        pg.id = ACCT_INV_ID
        pg.kind = "Drillthrough"
        pg.bound = ("Account", "Account")
    else:   # screenshot builds only (ACCOUNT_PROOF=<account name>)
        pg = Page("acctinv_p", "Account invoices", "Drill-through from Account detail: invoices with lines coded to the selected account", 13, tab="Account proof")
        pg.filters = [cat_filter("Account", "Account", [proof], "proofacct")]
    header(pg, back=True)
    pg.add("back", 1768, 20, 120, 48, back_button(), extra={"howCreated": "InsertVisualButton"}, z=2200)
    pg.add("note", MARGIN, 104, CONTENT_W, 28, textbox("Right-click an invoice, Drill through, Invoice detail • " + PRIVACY_NOTE, 10, TEXT2), z=3000)
    v, ex = table_visual("Invoices with lines on this account", "Net amount of the lines coded to the account, EUR excluding VAT • posted and reversed invoices",
                         [("c", AP, "Invoice Key", "#"), ("c", AP, "Invoice Number", "Invoice"), ("c", AP, "Vendor Name", "Vendor"),
                          ("c", AP, "Posting Date", "Posted"), ("c", AP, "Status", "Status"), ("c", AP, "Source", "Source"),
                          ("m", APL, "AP Line Net Total", "Net on this account, EUR")],
                         sort=(AP, "Posting Date", "Descending"), widths=[70, 220, 380, 150, 130, 130, 260], totals=True)
    pg.add("invoices", MARGIN, 144, CONTENT_W, 880, v, extra=ex)
    return pg


def page_tooltip():
    pg = Page("tip", "Region tooltip", "", 6, tab="Region tooltip")
    pg.id = TIP_ID
    pg.width, pg.height, pg.kind = 480, 300, "Tooltip"
    pg.bound = ("Region", "Region")
    pg.filters = [actual_filter()]
    pg.add("c1", 8, 8, 224, 72, card("Financials", "Revenue (ytd)", "REVENUE · YTD", value_size=20, units=M, prec=1), z=1000)
    pg.add("c2", 248, 8, 224, 72, card("Financials", "EBITDA Margin (ytd) (%)", "EBITDA MARGIN · YTD", value_size=20), z=1100)
    v, ex = line_chart("Revenue vs budget", None, ("Trend Month", "Month"),
                       [("Financials", "Revenue (trend)", "Actual"), ("Financials", "Revenue (budget) (trend)", "Budget")],
                       {"Revenue (trend)": BLUE, "Revenue (budget) (trend)": GREY}, dashed=("Revenue (budget) (trend)",), units=M, prec=1,
                       filters=[measure_filter("Date", "Trend In Window", 1, "tip-rev")])
    pg.add("trend", 8, 88, 464, 204, v, z=1200)
    return pg


def page_drill():
    pg = Page("acct", "Account detail", "Drill-through: monthly actual vs budget cost and department split for the selected account", 7, tab="Account detail")
    pg.id = DRILL_ID
    pg.kind = "Drillthrough"
    pg.bound = ("Account", "Account")
    pg.filters = [actual_filter()]
    header(pg, back=True)
    pg.add("back", 1768, 20, 120, 48, back_button(), extra={"howCreated": "InsertVisualButton"}, z=2200)
    kpi_row(pg, 112, [
        dict(label="ACCOUNT COST · YTD", table="Financials", measure="Total Costs (ytd)", ctx_table="Financials", ctx_measure="Total Costs (ytd) vs budget label",
             ctx_color=("Financials", "Total Costs (ytd) vs budget color"), accent=BLUE, units=K, prec=0),
        dict(label="BUDGET · YTD", table="Financials", measure="Total Costs (ytd budget)", ctx_table="Financials", ctx_measure="Total Costs (ytd) vs budget label",
             ctx_color=("Financials", "Total Costs (ytd) vs budget color"), accent=GREY, units=K, prec=0),
        dict(label="VARIANCE TO BUDGET · YTD", table="Financials", measure="Total Costs variance to budget (ytd)", ctx_table="Financials",
             ctx_measure="Total Costs (ytd) vs budget label", ctx_color=("Financials", "Total Costs (ytd) vs budget color"), accent=GOLD, units=K, prec=0),
    ], 3)
    v, ex = column_chart("clusteredColumnChart", "Monthly cost: actual vs budget", Dyn("Financials", "Account Monthly Subtitle"), ("Trend Month", "Month"),
                         [("Financials", "Total Costs (trend)", "Actual"), ("Financials", "Total Costs (budget) (trend)", "Budget")],
                         {"Total Costs (trend)": BLUE, "Total Costs (budget) (trend)": GREY}, gap=50, overlap=True, units=K, prec=0,
                         filters=[measure_filter("Date", "Trend In Window", 1, "acct-monthly")])
    pg.add("monthly", MARGIN, 288, 1216, 740, v, extra=ex)
    v, ex = matrix("Spend by department", "Year to date, EUR thousands",
                   [("Department", "Department")],
                   [("Financials", "Total Costs (ytd)", "Actual"), ("Financials", "Total Costs (ytd budget)", "Budget"),
                    ("Financials", "Total Costs variance to budget (ytd)", "Variance")], totals=True, row_pad=8, value_size=10,
                   font_cf={"Total Costs variance to budget (ytd)": ("Financials", "Cost variance color (ytd)")})
    pg.add("by_dept", 1272, 288, 616, 440, v, extra=ex)
    # milestone 2.3: invoices of the AP app coded to this account (the measures ignore the date filter, so invoices posted after the last actual month count too)
    v, ex = table_visual("Invoices from the AP app on this account", "Right-click the row, Drill through, Account invoices • shown only for accounts that have AP lines",
                         [("c", "Account", "Account", "Account"), ("m", "AP Invoice Line", "AP Account Invoices", "Invoices"),
                          ("m", "AP Invoice Line", "AP Account Net Spend", "Net spend EUR")], widths=[250, 80, 120])
    pg.add("ap_on_account", 1272, 752, 616, 276, v, extra=ex)
    return pg


# ----------------------------------------------------------------------------- theme
def theme():
    return {
        "name": THEME_NAME,
        "dataColors": [BLUE, TEAL, GREY, GOLD, "#6C7A92", UPS, NEG, "#8FB8DE", DOWN, "#7B5EA7"],
        "good": POS, "neutral": GOLD, "bad": NEG,
        "maximum": BLUE, "center": "#F6F8FB", "minimum": "#DCE6F4", "null": LGREY,
        "foreground": TEXT, "foregroundNeutralSecondary": TEXT2, "foregroundNeutralTertiary": "#98A2B3",
        "background": "#FFFFFF", "backgroundLight": GRID, "backgroundNeutral": "#E4E9F1", "tableAccent": BLUE,
        "textClasses": {
            "callout": {"fontSize": 28, "fontFace": FONT_SB, "color": INK},
            "title": {"fontSize": 12, "fontFace": FONT_SB, "color": TEXT},
            "header": {"fontSize": 11, "fontFace": FONT_SB, "color": TEXT},
            "label": {"fontSize": 10, "fontFace": FONT, "color": TEXT},
        },
        "visualStyles": {
            "*": {"*": {
                "border": [{"show": True, "color": {"solid": {"color": BORDER}}, "radius": 8, "width": 1}],
                "dropShadow": [{"show": False}],
                "visualHeader": [{"show": False}],
            }},
            "page": {"*": {"background": [{"color": {"solid": {"color": CANVAS}}, "transparency": 0}]}},
        },
    }


# ----------------------------------------------------------------------------- write
def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write("\n")


def main():
    pages = [page_exec(), page_pl(), page_saas(), page_cost(), page_fcst(), page_versions(), page_outlook(), page_drivers(), page_ap(),
             page_tooltip(), page_drill(), page_acct_invoices(), page_invoice()]
    if os.environ.get("PAGE_PROOF"):   # screenshot builds only: pages with slicers pre-selected
        for (builder, suffix, label, sel) in [
                (page_saas, "~p1", "SMB + Nov 2026", {"Customer segment": ["SMB"], "Month": ["Nov 2026"]}),
                (page_saas, "~p2", "Mar 2025", {"Month": ["Mar 2025"]}),
                (page_pl, "~p1", "Jun 2026 chosen", {"Month": ["Jun 2026"]}),
                (page_exec, "~p1", "Jun 2026 chosen", {"Month": ["Jun 2026"]}),
                (page_cost, "~p1", "Jun 2026 chosen", {"Month": ["Jun 2026"]}),
                (page_drivers, "~p2", "metric ARR", {"Metric (phasing and gap charts)": ["ARR"]}),
                (page_versions, "~p1", "FC Oct-26 + EBITDA", {"Version (★ = official)": ["★ FC Oct-26"], "Accuracy metric (error charts)": ["EBITDA"]}),                (page_drivers, "~p1", "source FC Nov-26", {"Forecast source (★ = official)": ["★ FC Nov-26"]})]:
            PROOF.update(suffix=suffix, label=label, sel={k: v for k, v in sel.items() if k != "variant"}, variant=sel.get("variant"))
            pages.append(builder())
        PROOF.update(suffix="", label="", sel={}, variant=None)
    for k in [x for x in os.environ.get("INVOICE_PROOF", "").split(",") if x]:   # screenshot builds only
        pages.append(page_invoice(proof=k))
    if os.environ.get("ACCOUNT_PROOF"):
        pages.append(page_acct_invoices(proof=os.environ["ACCOUNT_PROOF"]))
    pdir = os.path.join(DEFN, "pages")
    if os.path.isdir(pdir):
        shutil.rmtree(pdir)
    for pg in pages:
        kind = getattr(pg, "kind", None)
        bound = getattr(pg, "bound", None)
        if bound:
            bf = cat_filter(bound[0], bound[1], [], "bind-" + pg.key)
            bf.pop("filter", None)
            bf["howCreated"] = "Drillthrough" if kind == "Drillthrough" else "User"
            pg.filters = pg.filters + [bf]
        for k, f in enumerate(pg.filters):
            f["name"] = "Filter" + hid("pf", pg.key, k)[:24]
        for vn, d in pg.visuals:
            for k, f in enumerate(d.get("filterConfig", {}).get("filters", [])):
                f["name"] = "Filter" + hid("vf", pg.key, vn, k)[:24]
        folder = os.path.join(pdir, pg.id)
        page = {
            "$schema": SCHEMA_PAGE, "name": pg.id, "displayName": pg.tab, "displayOption": "FitToPage",
            "height": getattr(pg, "height", H), "width": getattr(pg, "width", W),
            "objects": {"background": [{"properties": {"color": clr(CARD if kind == "Tooltip" else CANVAS), "transparency": n(0)}}]},
        }
        if pg.filters:
            page["filterConfig"] = {"filters": pg.filters}
        if bound:
            bfn = pg.filters[-1]["name"]
            page["pageBinding"] = {"name": "Pod", "type": kind, "parameters": [
                {"name": "Param_" + bfn, "boundFilter": bfn, "fieldExpr": col(bound[0], bound[1])}]}
            page["visibility"] = "HiddenInViewMode"
            if kind == "Tooltip":
                page["type"] = "Tooltip"  # Desktop reads "Allow use as tooltip" from this property, not from pageBinding
        write_json(os.path.join(folder, "page.json"), page)
        for name, d in pg.visuals:
            write_json(os.path.join(folder, "visuals", name, "visual.json"), d)
    write_json(os.path.join(pdir, "pages.json"), {"$schema": SCHEMA_PAGES, "pageOrder": [p.id for p in pages], "activePageName": pages[0].id})
    for f in os.listdir(RES) if os.path.isdir(RES) else []:
        if f.startswith("ExecutiveLedger-") and f != THEME_NAME:
            os.remove(os.path.join(RES, f))
    write_json(os.path.join(RES, THEME_NAME), theme())
    rp = os.path.join(DEFN, "report.json")
    rep = json.load(open(rp, encoding="utf-8"))
    rep["themeCollection"]["customTheme"] = {
        "name": THEME_NAME,
        "reportVersionAtImport": rep["themeCollection"]["baseTheme"]["reportVersionAtImport"],
        "type": "RegisteredResources",
    }
    pk = [p for p in rep["resourcePackages"] if p["name"] != "RegisteredResources"]
    pk.append({"name": "RegisteredResources", "type": "RegisteredResources",
               "items": [{"name": THEME_NAME, "path": THEME_NAME, "type": "CustomTheme"}]})
    rep["resourcePackages"] = pk
    write_json(rp, rep)
    print("pages:", [(p.id, p.title, len(p.visuals)) for p in pages])


if __name__ == "__main__":
    main()
