"""The semantic model as one definition: Direct Lake tables, relationships and measures."""
import base64
import json

from model.measures import M

S, D, I, N = "string", "dateTime", "int64", "double"
HOME = "Stock"
TABLES = {  # model table: (delta table, {column: type})
    "Date": ("date", {"date": D, "week_start": D, "month_start": D, "month": S, "month_sort": I, "weekday": S, "weekday_sort": I, "past": I, "last_year": I, "year_name": S}),
    "Product": ("product", {"item_id": I, "sku": S, "item": S, "category": S, "subcategory": S, "supplier_id": I, "price": N, "cost": N, "pack_size": I, "minimum_order": I, "launched_on": D, "ends_on": D, "supplier": S, "abc": S, "xyz": S, "sold_now": I, "status": S}),
    "Place": ("place", {"place_id": I, "place": S, "region": S, "kind": S, "place_sort": I}),
    "Supplier": ("supplier", {"supplier_id": I, "supplier": S, "origin": S, "promised_days": I, "learned_ratio": N, "learned_spread": N}),
    "Cause": ("cause", {"cause_id": I, "cause": S}),
    "Stock": ("stock", {"date": D, "item_id": I, "place_id": I, "sold": I, "received": I, "stock": I, "sales_value": N, "cost_value": N, "stock_value": N, "lost": N, "lost_value": N, "lost_margin": N, "cause_id": I, "listed": I, "empty": I}),
    "Orders": ("orders", {"order_line": I, "item_id": I, "supplier_id": I, "ordered_on": D, "promised_on": D, "arrived_on": D, "ordered": I, "received": I, "order_value": N, "days_late": I, "promised_days": I, "real_days": N, "arrived": I, "overdue": I, "on_time": I, "in_full": I, "otif": I}),
    "Forecast": ("forecast", {"week_start": D, "item_id": I, "ahead": I, "forecast": N, "simple": N, "wanted": N, "error": N, "simple_error": N}),
    "Ahead": ("ahead", {"ahead": I, "ahead_name": S}),
    "Proposal": ("proposal", {"item_id": I, "supplier_id": I, "order_on": D, "order_day": S, "warehouse": I, "in_shops": I, "on_order": I, "next_delivery": D, "lead_days": I, "weekly_forecast": N, "until_delivery": N, "safety": N, "shelf_stock": N, "reorder_point": N, "propose": I,
                              "propose_value": N, "arrives_on": D, "runs_out_on": D, "days_empty": I, "gaps": S, "at_risk": N, "prevents": N, "todays_order": I, "todays_value": N, "reason": S, "to_order": I, "urgency": I}),
    "Outlook": ("outlook", {"week_start": D, "item_id": I, "expected": N, "low": N, "high": N, "stock_without": N, "stock_with": N}),
    "Position": ("position", {"item_id": I, "place_id": I, "on_shelf": I, "on_the_road": I, "should_have": I, "a_week": N, "too_much": I, "too_much_value": N, "state_id": I, "days_left": N, "shelf_value": N, "one": I}),
    "State": ("state", {"state_id": I, "state": S}),
    "Transfer": ("transfer", {"move_rank": I, "item_id": I, "move": I, "there_from": I, "there_to": I, "move_cost_value": N, "move_sales_value": N, "move_margin": N, "from_place": S, "to_place": S}),
    "Health": ("health", {"month_end": D, "item_id": I, "band_id": I, "band_units": N, "band_value": N}),
    "Band": ("band", {"band_id": I, "band": S}),
    "Replay": ("replay", {"rule": S, "week_start": D, "item_id": I, "w_wanted": I, "w_sold": I, "w_lost_value": N, "w_stock_value": N}),
    "Replay total": ("replay_total", {"rule": S, "setting": N, "chosen": I, "item_id": I, "r_wanted": I, "r_sold": I, "r_lost_value": N, "r_lost_margin": N, "r_stock_value": N, "r_lines": I}),
    "Level": ("level", {"setting": N, "level_name": S}),
    "Step": ("step", {"step_sort": I, "step": S}),
}
SORT = {("Date", "month"): "month_sort", ("Date", "weekday"): "weekday_sort", ("Place", "place"): "place_sort", ("Cause", "cause"): "cause_id", ("Ahead", "ahead_name"): "ahead", ("State", "state"): "state_id", ("Band", "band"): "band_id",
        ("Level", "level_name"): "setting", ("Step", "step"): "step_sort"}
KEYS = {"item_id", "place_id", "supplier_id", "cause_id", "state_id", "band_id", "month_sort", "weekday_sort", "place_sort", "step_sort", "past", "last_year", "sold_now", "one", "order_line"}
FACTS = {"Stock", "Orders", "Forecast", "Health", "Replay", "Replay total", "Outlook"}                # their numbers are read through measures only
LINKS = [("Stock", "date", "Date", "date"), ("Stock", "item_id", "Product", "item_id"), ("Stock", "place_id", "Place", "place_id"), ("Stock", "cause_id", "Cause", "cause_id"),
         ("Product", "supplier_id", "Supplier", "supplier_id"), ("Orders", "item_id", "Product", "item_id"), ("Orders", "ordered_on", "Date", "date"),
         ("Forecast", "item_id", "Product", "item_id"), ("Forecast", "week_start", "Date", "date"), ("Forecast", "ahead", "Ahead", "ahead"), ("Proposal", "item_id", "Product", "item_id"),
         ("Outlook", "item_id", "Product", "item_id"), ("Outlook", "week_start", "Date", "date"), ("Position", "item_id", "Product", "item_id"), ("Position", "place_id", "Place", "place_id"), ("Position", "state_id", "State", "state_id"),
         ("Transfer", "item_id", "Product", "item_id"), ("Health", "item_id", "Product", "item_id"), ("Health", "month_end", "Date", "date"), ("Health", "band_id", "Band", "band_id"),
         ("Replay", "item_id", "Product", "item_id"), ("Replay", "week_start", "Date", "date"), ("Replay total", "item_id", "Product", "item_id")]


def measure(name, m):
    out = {"name": name, "expression": m["dax"].splitlines(), "displayFolder": m["folder"]}
    if m["format"]:
        out["formatString"] = m["format"]
    if m["image"]:
        out["dataCategory"] = "ImageUrl"
    return out


def table(name):
    source, columns = TABLES[name]
    out = {"name": name, "columns": [], "partitions": [{"name": name, "mode": "directLake", "source": {"type": "entity", "entityName": source, "expressionSource": "Lake"}}]}
    for c, kind in columns.items():
        col = {"name": c, "dataType": kind, "sourceColumn": c, "summarizeBy": "none"}
        if kind == D:
            col["formatString"] = "dd mmm yyyy"
        elif kind == I:
            col["formatString"] = "#,0"
        elif kind == N:
            col["formatString"] = "£#,0.00" if c in ("price", "cost") else "#,0"
        if (name, c) in SORT:
            col["sortByColumn"] = SORT[name, c]
        if c in KEYS or (name in FACTS and kind in (I, N)):
            col["isHidden"] = True
        out["columns"].append(col)
    if name == HOME:
        out["measures"] = [measure(n, m) for n, m in M.items()]
    return out


def model(lake):
    """lake is the OneLake address of the lakehouse, https://onelake.dfs.fabric.microsoft.com/<workspace>/<lakehouse>."""
    return {"compatibilityLevel": 1604, "model": {
        "culture": "en-GB", "defaultPowerBIDataSourceVersion": "powerBI_V3", "discourageImplicitMeasures": True,
        "expressions": [{"name": "Lake", "kind": "m", "expression": f'let Source = AzureStorage.DataLake("{lake}", [HierarchicalNavigation=true]) in Source'}],
        "tables": [table(t) for t in TABLES],
        "relationships": [{"name": f"{a}_{b}_{c}".replace(" ", ""), "fromTable": a, "fromColumn": b, "toTable": c, "toColumn": d} for a, b, c, d in LINKS]}}


def parts(files):
    return [{"path": p, "payloadType": "InlineBase64", "payload": base64.b64encode(v if isinstance(v, bytes) else json.dumps(v).encode()).decode()} for p, v in files.items()]


def definition(lake):
    return {"format": "TMSL", "parts": parts({"model.bim": model(lake), "definition.pbism": {"version": "4.0", "settings": {}}})}
