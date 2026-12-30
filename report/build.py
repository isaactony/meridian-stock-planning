"""Writes the report as Power BI's own file format (PBIR): seven pages, an item page to drill to, a tooltip and phone layouts."""
import json
from pathlib import Path

from model.build import parts
from model.measures import M
from report import specs

BASE = "https://developer.microsoft.com/json-schemas/fabric/item/report"
DENEB = "deneb7E15AEF80B9E4D4F8E12924291ECE89A"
INK, MUTED = "#1b2733", "#5d6b78"
HERE = Path(__file__).parent


def lit(v):
    if isinstance(v, bool):
        v = str(v).lower()
    elif isinstance(v, (int, float)):
        v = f"{v}D"
    else:
        v = "'" + v.replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": v}}}


def colour(v):
    return {"solid": {"color": lit(v) if isinstance(v, str) else v}}


NOTHING = {"fill": [{"properties": {"show": lit(False)}}], "outline": [{"properties": {"show": lit(False)}}]}         # a shape that only carries its title


CATEGORIES = ["Electronics", "Health & Beauty", "Home & Kitchen", "Office Supplies", "Sports & Outdoors"]             # a Direct Lake slicer would offer an empty choice as well


def field(ref):
    """'Place.region' is a column, 'Lost sales' is a measure."""
    if ref in M:
        return {"Measure": {"Expression": {"SourceRef": {"Entity": "Stock"}}, "Property": ref}}
    t, c = ref.split(".")
    return {"Column": {"Expression": {"SourceRef": {"Entity": t}}, "Property": c}}


def bound(measure):
    return {"expr": field(measure)}


def projection(ref, name=None):
    p = {"field": field(ref), "queryRef": f"Stock.{ref}" if ref in M else ref, "nativeQueryRef": ref if ref in M else ref.split(".")[1]}
    if name:
        p["displayName"] = name
    return p


def one_of(ref, values, number=False):
    """A filter: this column is one of these values."""
    t, c = ref.split(".")
    return {"Version": 2, "From": [{"Name": "t", "Entity": t, "Type": 0}], "Where": [{"Condition": {"In": {
        "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": c}}],
        "Values": [[{"Literal": {"Value": f"{v}L" if number else f"'{v}'"}}] for v in values]}}}]}


def keep(name, ref, values, number=False):
    return {"name": name, "field": field(ref), "type": "Categorical", "filter": one_of(ref, values, number), "howCreated": "User"}


def frame(title=None, sub=None, alt="", size=11, pad=0, bold=True):
    """Title, subtitle and alt text of a visual. A title can be fixed text or the name of a measure."""
    text = bound(title) if title in M else lit(title or "")
    out = {"title": [{"properties": {"show": lit(bool(title)), "text": text, "fontSize": lit(size), "bold": lit(bold), "fontColor": colour(INK), "titleWrap": lit(True)}}],
           "background": [{"properties": {"show": lit(False)}}], "border": [{"properties": {"show": lit(False)}}], "visualHeader": [{"properties": {"show": lit(False)}}],
           "padding": [{"properties": {k: lit(pad) for k in ("top", "bottom", "left", "right")}}], "general": [{"properties": {"altText": bound(alt) if alt in M else lit(alt)}}]}
    if sub:
        out["subTitle"] = [{"properties": {"show": lit(True), "text": bound(sub) if sub in M else lit(sub), "fontSize": lit(9), "fontColor": colour(MUTED), "titleWrap": lit(True)}}]
    return out


class Page:
    def __init__(self, name, title, width=1280, height=720, **more):
        self.name, self.visuals, self.mobile = name, {}, {}
        self.page = {"$schema": f"{BASE}/definition/page/2.1.0/schema.json", "name": name, "displayName": title, "displayOption": "FitToPage", "height": height, "width": width,
                     "objects": {"background": [{"properties": {"color": colour("#ffffff"), "transparency": lit(0)}}], "outspace": [{"properties": {"color": colour("#f4f6f7"), "transparency": lit(0)}}]}, **more}

    def add(self, name, kind, box, query=None, objects=None, container=None, filters=None, phone=None, sync=None, sort=None):
        x, y, w, h = box
        n = len(self.visuals)
        v = {"visualType": kind, "drillFilterOtherVisuals": True, "objects": objects or {}, "visualContainerObjects": container or frame()}
        if query:
            v["query"] = {"queryState": {role: {"projections": ps} for role, ps in query.items()}}
            if sort:
                v["query"]["sortDefinition"] = {"sort": [{"field": field(sort[0]), "direction": sort[1]}]}
        if sync:
            v["syncGroup"] = {"groupName": sync, "fieldChanges": True, "filterChanges": True}
        full = f"{self.name}_{name}"
        out = {"$schema": f"{BASE}/definition/visualContainer/2.15.0/schema.json", "name": full,
               "position": {"x": x, "y": y, "z": n, "width": w, "height": h, "tabOrder": n}, "visual": v}
        if filters:
            out["filterConfig"] = {"filters": filters}
        self.visuals[full] = out
        if phone:
            px, py, pw, ph = phone
            self.mobile[full] = {"$schema": f"{BASE}/definition/visualContainerMobileState/2.8.0/schema.json", "position": {"x": px, "y": py, "z": n, "width": pw, "height": ph, "tabOrder": n}}
        return full

    def deneb(self, name, box, fields, spec, title, sub, alt, **k):
        objects = {"vega": [{"properties": {"provider": lit("vegaLite"), "jsonSpec": lit(json.dumps(spec, ensure_ascii=False)), "jsonConfig": lit(json.dumps(specs.CONFIG)), "version": lit("6.4.1"),
                                            "enableTooltips": lit(True), "enableContextMenu": lit(True), "enableSelection": lit(False), "enableHighlight": lit(False)}}]}
        return self.add(name, DENEB, box, {"dataset": [projection(f) for f in fields]}, objects, frame(title, sub, alt), **k)

    def slicer(self, name, box, ref, values=None, label="", mode="Dropdown", sync=None, single=True, filters=None, phone=None, number=False):
        general = [{"properties": {"filter": {"filter": one_of(ref, values, number)}}}] if values else []
        objects = {"data": [{"properties": {"mode": lit(mode)}}], "selection": [{"properties": {"singleSelect": lit(single), "strictSingleSelect": lit(single and bool(values))}}],
                   "header": [{"properties": {"show": lit(False)}}], "items": [{"properties": {"textSize": lit(10), "fontColor": colour(INK)}}]}
        if general:
            objects["general"] = general
        return self.add(name, "slicer", box, {"Values": [{**projection(ref), "active": True}]}, objects, frame(alt=label), sync=sync, filters=filters, phone=phone)

    def top(self, headline, sub, year=True, phone=False):
        """What every page starts with: page tabs, slicers and a headline written by a measure."""
        on = {"id": "selected"}
        self.add("tabs", "pageNavigator", (22, 8, 880, 34), objects={
            "pages": [{"properties": {"showHiddenPages": lit(False), "showTooltipPages": lit(False)}}],
            "layout": [{"properties": {"cellPadding": lit(4)}}],
            "text": [{"properties": {"fontColor": colour(MUTED), "fontSize": lit(10)}, "selector": {"id": "default"}}, {"properties": {"fontColor": colour(INK), "bold": lit(True), "fontSize": lit(10)}, "selector": on}],
            "fill": [{"properties": {"show": lit(False)}}], "outline": [{"properties": {"show": lit(False)}}],
            "accentBar": [{"properties": {"show": lit(False)}}, {"properties": {"show": lit(True), "color": colour(INK), "position": lit("Bottom"), "width": lit(3)}, "selector": on}]},
            container=frame(alt="Page tabs"))
        self.add("headline", "shape", (28, 48, 1224, 66), objects=NOTHING, container=frame(headline, sub, headline, size=16), phone=(0, 0, 324, 142) if phone else None)
        self.category = self.slicer("category", (926, 6, 176, 38), "Product.category", None, "Product category", sync="category", single=False, filters=[keep("groups", "Product.category", CATEGORIES)], phone=(0, 146, 324 if not year else 158, 44) if phone else None)
        if year:
            self.year = self.slicer("year", (1112, 6, 140, 38), "Date.year_name", ["2025"], "Year of 52 weeks", sync="year", filters=[keep("history", "Date.year_name", ["2023", "2024", "2025"])], phone=(166, 146, 158, 44) if phone else None)

    def label(self, name, box, text, size=10, bold=True):
        self.add(name, "shape", box, objects=NOTHING, container=frame(text, alt=text, size=size, bold=bold))

    def table(self, name, box, columns, title=None, sub=None, alt="", sort=None, row=3, image=(20, 140), text=10, colours=(), bars=(), wrap=False, filters=None, phone=None, tip=None):
        """columns is [(field, heading, width)]. colours maps a column to the measure that gives its text colour."""
        ref = {c: (f"Stock.{c}" if c in M else c) for c, _, _ in columns}
        rows = {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}
        values = [{"properties": {"backColorPrimary": colour("#ffffff"), "backColorSecondary": colour("#ffffff"), "fontColorPrimary": colour(INK), "fontColorSecondary": colour(INK), "wordWrap": lit(wrap)}}]
        for c in ref:
            more = {}
            if c in dict(colours):
                more["fontColor"] = colour(bound(dict(colours)[c]))
            if more:
                values.append({"properties": more, "selector": {**rows, "metadata": ref[c]}})
        objects = {"grid": [{"properties": {"imageHeight": lit(image[0]), "imageWidth": lit(image[1]), "rowPadding": lit(row), "gridVertical": lit(False), "gridHorizontal": lit(True), "gridHorizontalColor": colour("#e9edf0"),
                                            "outlineColor": colour("#dfe4e8"), "textSize": lit(text)}}],
                   "columnHeaders": [{"properties": {"fontColor": colour(MUTED), "backColor": colour("#ffffff"), "fontSize": lit(9), "autoSizeColumnWidth": lit(False), "wordWrap": lit(True)}}],
                   "values": values, "total": [{"properties": {"totals": lit(False)}}],
                   "columnWidth": [{"properties": {"value": lit(w)}, "selector": {"metadata": ref[c]}} for c, _, w in columns]}
        if bars:
            objects["columnFormatting"] = [{"properties": {"dataBars": {"positiveColor": colour("#c5ced5"), "negativeColor": colour("#c2410c"), "axisColor": colour("#ffffff"), "reverseDirection": lit(False), "hideText": lit(False)}}, "selector": {"metadata": ref[c]}} for c in bars]
        look = frame(title, sub, alt or title)
        if tip:
            look["visualTooltip"] = [{"properties": {"show": lit(True), "type": lit("Canvas"), "section": lit(tip)}}]
        return self.add(name, "tableEx", box, {"Values": [projection(c, n) for c, n, _ in columns]}, objects, look, sort=sort, filters=filters, phone=phone)

    def ignore(self, source, target):
        self.page.setdefault("visualInteractions", []).append({"source": source, "target": target, "type": "NoFilter"})

    def files(self):
        out = {f"definition/pages/{self.name}/page.json": self.page}
        for n, v in self.visuals.items():
            out[f"definition/pages/{self.name}/visuals/{n}/visual.json"] = v
            if n in self.mobile:
                out[f"definition/pages/{self.name}/visuals/{n}/mobile.json"] = self.mobile[n]
        return out


def at_least(name, measure, value=0):
    """Keeps the rows where a measure is larger than a value."""
    return {"name": name, "field": field(measure), "type": "Advanced", "howCreated": "User", "filter": {"Version": 2, "From": [{"Name": "l", "Entity": "Stock", "Type": 0}], "Where": [{"Condition": {"Comparison": {
        "ComparisonKind": 1, "Left": {"Measure": {"Expression": {"SourceRef": {"Source": "l"}}, "Property": measure}}, "Right": {"Literal": {"Value": f"{value}D"}}}}}]}}


def cards(p, names, y=122, phone=None):
    w = 1224 // len(names)
    for i, name in enumerate(names):
        spot = (0, phone + i * 84, 324, 80) if phone else None
        p.add(f"card{i}", "shape", (28 + i * w, y, w - 16, 74), objects=NOTHING, container=frame(name, f"{name} note", name, size=20), phone=spot)


def overview():
    p = Page("overview", "Overview")
    p.top("Headline 1", "Headline 1 note", phone=True)
    cards(p, ["Card availability", "Card lost", "Card stock", "Card cover", "Card orders"], phone=198)
    c = p.deneb("weeks", (28, 208, 720, 236), ["Date.week_start", "Availability of every week", "Availability target"], specs.availability(), "Share of demand that could be sold, week by week", "Orange is below the target of 97%",
                "Weekly availability over three years against the target of 97 percent", phone=(0, 624, 324, 240))
    p.ignore(p.year, c)
    p.deneb("causes", (776, 208, 476, 236), ["Date.month_start", "Cause.cause", "Cause.cause_id", "Lost sales"], specs.causes(), "Lost sales by month and reason", None, "Lost sales of each month, split by reason", phone=(0, 872, 324, 260), filters=[keep("known", "Cause.cause_id", [1, 2, 3], True)])
    p.table("categories", (28, 456, 1224, 254), [("Product.category", "Category", 150), ("Sales", "Sales", 100), ("Availability", "Availability", 84), ("Availability line", "Month by month since 2023", 178), ("Lost sales", "Lost sales", 190), ("Lost to late suppliers in percent", "Of which by late suppliers", 150), ("Stock value", "Stock", 110),
                                                 ("Weeks of cover", "Weeks of cover", 100), ("Orders to place", "Orders due", 100)], None, None, "Sales, availability, lost sales, stock and orders for each product category", sort=("Lost sales", "Descending"), row=5, image=(24, 150), bars=["Lost sales"])
    return p


def orders():
    p = Page("orders", "Order now")
    p.top("Headline 2", "Headline 2 note", year=False, phone=True)
    p.slicer("weekday", (1112, 6, 140, 38), "Proposal.order_day", None, "Weekday on which the supplier takes orders", single=False)
    p.deneb("queue", (28, 122, 532, 586), ["Product.item", "Product.supplier", "Place in the queue", "Days of stock left", "Days to delivery", "Days to the open order", "Order value", "Sales at risk", "Days without stock", "Times without stock"], specs.queue(), "The most urgent items",
            "Until an order of today arrives. Grey is time with stock, orange is time without", "Timeline of the most urgent items with the days of stock left and the arrival of a new order", phone=(0, 200, 324, 660), filters=[at_least("due", "Orders to place")])
    p.table("orders", (580, 122, 672, 586), [("Place in the queue", "No.", 34), ("Product.item", "Item", 186), ("Product.supplier", "Supplier", 110), ("Proposal.order_day", "Order on", 76), ("Proposed units", "Units", 44), ("Order value", "Value", 56), ("Days without stock", "Days out", 42), ("Reason in short", "Why", 98)],
            "Every order that is due", "Hover over an item to see its stock. Right-click it and choose Drill through for the calculation", "All proposed orders with units, value and reason", sort=("Place in the queue", "Ascending"), row=3, text=9,
            colours=[("Days without stock", "Colour of days without stock")], filters=[at_least("due", "Orders to place")], tip="itemtip", phone=(0, 868, 324, 480))
    return p


def availability():
    p = Page("availability", "Lost sales")
    p.top("Headline 3", "Lost sales are an estimate, made from the days on which a shelf was empty and the usual sales of that shelf.")
    p.deneb("months", (28, 122, 700, 586), ["Product.subcategory", "Date.month_start", "Lost share", "Lost sales"], specs.months(), "Share of demand lost, by product group and month", "Largest loss at the top, darker is worse. The last column is the year in pounds",
            "Heatmap of the share of demand that was lost for each product group and month")
    p.deneb("places", (756, 122, 496, 250), ["Place.place", "Lost share", "Lost sales"], specs.places(), "Share of demand lost, by place", "The line is the average. Orange is more than 15% above it", "Share of demand that was lost in each shop and online", filters=[keep("selling", "Place.kind", ["Shop", "Online"])])
    p.table("items", (756, 384, 496, 324), [("Product.item", "Item", 190), ("Lost sales", "Lost sales", 110), ("Lost share", "Of demand", 58), ("Largest cause", "Main reason", 112)], "Items that lost the most", None,
            "Items with the largest lost sales and the main reason", sort=("Lost sales", "Descending"), row=2, text=9, bars=["Lost sales"], wrap=True, filters=[at_least("large", "Lost sales", 3000)], tip="itemtip")
    return p


def stock():
    p = Page("stock", "Slow stock")
    p.top("Headline 4", "Headline 4 note", year=False)
    p.deneb("bands", (28, 122, 640, 286), ["Date.month_start", "Band.band", "Band.band_id", "Stock by time to sell"], specs.bands(), "Stock at the end of each month, by how long it takes to sell", None, "Stock value at the end of each month, split by the time it takes to sell")
    p.deneb("classes", (28, 420, 640, 288), ["Product.abc", "Product.xyz", "Stock now", "Slow stock", "Items"], specs.classes(), "Where the slow stock sits", "A items earn most of the profit, X items are easy to forecast. Darker means a larger share is slow",
            "Stock and share of slow stock for each combination of profit class and forecast class")
    p.table("clear", (696, 122, 556, 356), [("Product.item", "Item", 212), ("Slow stock", "Slow stock", 120), ("Weeks to sell", "Weeks to sell", 60), ("What to do with it", "What to do", 140)], "What to clear and what to stop buying", "Items to clear are no longer in the range",
            "Items with the most slow stock and what to do with them", sort=("Slow stock", "Descending"), row=2, text=9, bars=["Slow stock"], colours=[("What to do with it", "Colour of what to do")], filters=[at_least("slow", "Slow stock", 2000)], tip="itemtip")
    p.table("moves", (696, 490, 556, 218), [("Product.item", "Item", 212), ("Transfer.from_place", "From", 84), ("Transfer.to_place", "To", 84), ("Transfer.move", "Units", 50), ("Transfer.move_margin", "Profit, £", 64)], "Moves between shops that pay",
            "Only where the warehouse cannot help and the profit is at least £8", "Useful moves of stock between shops", sort=("Transfer.move_margin", "Descending"), row=2, text=9)
    return p


def suppliers():
    p = Page("suppliers", "Suppliers")
    p.top("Headline 5", "Headline 5 note")
    p.deneb("days", (28, 122, 660, 586), ["Supplier.supplier", "Supplier.origin", "Average promised days", "Fast delivery", "Usual delivery", "Slow delivery", "Lost to late suppliers", "On time"], specs.deliveries(), "Days from order to delivery, for the suppliers that cost the most",
            "The black mark is the promise, the dot the usual delivery, and the bar covers 8 of 10 deliveries. On the right, the sales lost while an order was late", "Promised and real delivery days of the suppliers with the largest effect on lost sales", filters=[at_least("costly", "Lost to late suppliers")])
    p.deneb("late", (716, 122, 536, 226), ["Date.month_start", "Supplier.origin", "Days late when nearly all arrived"], specs.late(), "Average days late, by month of the order", "A month is shown once 90% of its orders have arrived", "Average days late of orders by month and origin")
    p.table("list", (716, 360, 536, 348), [("Supplier.supplier", "Supplier", 142), ("Supplier.origin", "From", 104), ("Bought", "Bought", 76), ("On time", "On time", 46), ("In full", "In full", 42), ("Overdue value", "Overdue now", 66), ("Longest overdue days", "Days", 36)], "All suppliers", None,
            "Every supplier with purchases, punctuality and overdue orders", sort=("Bought", "Descending"), row=2, text=9)
    return p


def forecast():
    p = Page("forecast", "Forecast")
    p.top("Headline 6", "Headline 6 note")
    p.slicer("ahead", (1084, 116, 168, 34), "Ahead.ahead_name", ["4 weeks ahead"], "How far ahead the forecast was made")
    p.deneb("weeks", (28, 122, 700, 300), ["Date.week_start", "Wanted", "Forecast units", "Eight-week average units"], specs.forecast(), "Demand and what was forecast for it, units a week", "Demand is sales plus estimated lost sales", "Weekly demand with the forecast and the average of the last eight weeks")
    p.deneb("groups", (756, 152, 496, 556), ["Product.subcategory", "Forecast error", "Eight-week average error"], specs.errors(), "Error by product group", "The dark dot is the forecast, the light one the average of the last eight weeks", "Forecast error of each product group for both methods")
    p.table("items", (28, 434, 700, 274), [("Product.item", "Item", 236), ("Product.abc", "Class", 50), ("Product.xyz", "Forecast class", 72), ("Wanted", "Demand", 72), ("Forecast units", "Forecast", 72), ("Units off", "Units off", 72), ("Forecast error", "Error", 54), ("Forecast bias", "Bias", 54)],
            "Items with the most units off", None, "Items with the largest forecast error in units", sort=("Units off", "Descending"), row=2, text=9, filters=[at_least("off", "Units off", 400)], tip="itemtip")
    return p


def rule():
    p = Page("rule", "New rule")
    p.top("Headline 7", "Headline 7 note", year=False)
    p.slicer("level", (1112, 6, 140, 38), "Level.level_name", ["Proposed"], "How much stock the proposed rule holds")
    cards(p, ["Card less lost", "Card less stock", "Card profit"])
    p.deneb("frontier", (28, 208, 590, 500), ["Replay total.rule", "Replay total.setting", "Replay availability", "Replay stock", "Replay lost sales", "Is the picked setting"], specs.frontier(), "What each rule sells for the stock it holds",
            "Every dot is the whole year 2025 with another setting. Higher and further left is better", "Availability against average stock for six settings of each rule")
    p.deneb("weeks", (646, 208, 606, 250), ["Date.week_start", "Current: availability by week", "Proposed: availability by week"], specs.rules(), "Share of demand sold in each week of 2025", "At the setting Proposed. Counted against true demand, so lower than the estimate on the first page", "Weekly availability in 2025 under both rules")
    p.table("groups", (646, 466, 606, 246), [("Product.category", "Category", 142), ("Current: availability", "Sold, current", 76), ("Proposed: availability", "Sold, proposed", 80), ("Less lost sales", "Extra sales", 90), ("Current: stock", "Stock, current", 98), ("Proposed: stock", "Stock, proposed", 100)],
            "By category", "Sold is the share of units. Extra sales are in pounds, so dear items weigh more", "Availability, lost sales and stock of each category under both rules", sort=("Less lost sales", "Descending"), row=4)
    return p


def item():
    f = {"name": "drillitem", "field": field("Product.item"), "type": "Categorical", "howCreated": "Drillthrough"}
    p = Page("item", "Item", type="Drillthrough", filterConfig={"filters": [f]}, visibility="HiddenInViewMode",
             pageBinding={"name": "itembinding", "type": "Drillthrough", "acceptsFilterContext": "None", "parameters": [{"name": "Param_drillitem", "boundFilter": "drillitem", "fieldExpr": field("Product.item")}]})
    p.add("back", "actionButton", (28, 8, 90, 32), objects={"icon": [{"properties": {"shapeType": lit("back"), "lineColor": colour(INK)}, "selector": {"id": "default"}}], "fill": [{"properties": {"show": lit(False)}}], "outline": [{"properties": {"show": lit(False)}}]},
          container={**frame(alt="Back to the page you came from"), "visualLink": [{"properties": {"show": lit(True), "type": lit("Back")}}]})
    p.add("headline", "shape", (28, 48, 1224, 66), objects=NOTHING, container=frame("Headline 8", "Headline 8 note", "Headline 8", size=16))
    p.deneb("story", (28, 122, 760, 586), WEEKS, specs.story(), "Stock and sales, the last six months and the next five", "Units of the whole company. Triangles are deliveries to the warehouse", "Weekly stock and sales of the item with the forecast and the stock with and without a new order")
    p.deneb("sum", (816, 122, 436, 262), ["Step.step_sort", "Step.step", "Step units"], specs.steps(), "How the order was calculated", "Units", "Steps from expected sales and safety stock to the size of the order")
    p.table("places", (816, 396, 436, 312), [("Place.place", "Place", 104), ("On the shelf", "There", 56), ("Should be there", "Should be", 60), ("On its way", "On the way", 60), ("Sells a week", "Sells a week", 66), ("State.state", "State", 86)], "This morning in every place", None,
            "Stock of the item in every shop and online", sort=("Sells a week", "Descending"), row=1, text=9, colours=[("State.state", "Colour of state")])
    return p


WEEKS = ["Date.week_start", "Stock at the end of the week", "Sold in the week", "Delivered to the warehouse", "Expected sales", "Low sales", "High sales", "Stock without an order", "Stock with the order"]


def tip():
    p = Page("itemtip", "Item tooltip", 440, 300, type="Tooltip", visibility="HiddenInViewMode", pageBinding={"name": "itemtipbinding", "type": "Tooltip", "parameters": []})
    p.page["displayOption"] = "ActualSize"
    p.deneb("story", (10, 8, 420, 284), WEEKS, specs.story(small=True), "Headline 8", None, "Headline 8")
    return p


def files(model_id):
    pages = [overview(), orders(), availability(), stock(), suppliers(), forecast(), rule(), item(), tip()]
    at = {"visual": "2.15.0", "report": "3.4.0", "page": "2.3.1"}
    out = {
        "definition.pbir": {"$schema": f"{BASE}/definitionProperties/2.0.0/schema.json", "version": "4.0", "datasetReference": {"byConnection": {"connectionString": f"semanticmodelid={model_id}"}}},
        "definition/version.json": {"$schema": f"{BASE}/definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"},
        "definition/report.json": {
            "$schema": f"{BASE}/definition/report/3.4.0/schema.json", "publicCustomVisuals": [DENEB],
            "themeCollection": {"baseTheme": {"name": "Fluent2-CY26SU11", "reportVersionAtImport": at, "type": "SharedResources"}, "customTheme": {"name": "Meridian.json", "reportVersionAtImport": at, "type": "RegisteredResources"}},
            "resourcePackages": [{"name": "SharedResources", "type": "SharedResources", "items": [{"name": "Fluent2-CY26SU11", "path": "BaseThemes/Fluent2-CY26SU11.json", "type": "BaseTheme"}]},
                                 {"name": "RegisteredResources", "type": "RegisteredResources", "items": [{"name": "Meridian.json", "path": "Meridian.json", "type": "CustomTheme"}]}],
            "objects": {"outspacePane": [{"properties": {"expanded": lit(False), "visible": lit(False)}}]},
            "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized", "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True, "useEnhancedTooltips": True}},
        "definition/pages/pages.json": {"$schema": f"{BASE}/definition/pagesMetadata/1.1.0/schema.json", "pageOrder": [p.name for p in pages], "activePageName": pages[0].name},
        "StaticResources/SharedResources/BaseThemes/Fluent2-CY26SU11.json": (HERE / "Fluent2-CY26SU11.json").read_bytes(),
        "StaticResources/RegisteredResources/Meridian.json": (HERE / "theme.json").read_bytes()}
    for p in pages:
        out.update(p.files())
    return out


def definition(model_id):
    return {"format": "PBIR", "parts": parts(files(model_id))}
