"""Asks the published model for its figures and compares them with a separate pandas calculation on the generated files.

    from deploy.check import check
    check("/tmp/meridian_stock", "Stock Model", "Meridian Stock Planning")
"""
import re
from concurrent.futures import ThreadPoolExecutor

import pandas as pd


def expected(folder):
    """The same figures, straight from the files: [(what, group column, {group: value}, measure, filters)]."""
    def read(n):
        t = pd.read_parquet(f"{folder}/{n}")
        for c in t:
            if t[c].dtype == object and c.endswith(("_on", "_start", "_end", "date")):
                t[c] = pd.to_datetime(t[c])
        return t
    product, place, date, supplier = (read(n) for n in ("product", "place", "date", "supplier"))
    s = read("stock").merge(date[["date", "year_name", "month"]], on="date").merge(product[["item_id", "category", "subcategory", "supplier_id"]], on="item_id").merge(place[["place_id", "place"]], on="place_id")
    out, now, old = [], s[s["year_name"] == "2025"], s[s["year_name"] == "2024"]
    y = "TREATAS ( { \"2025\" }, 'Date'[year_name] )"

    def add(what, column, values, measure, *filters):
        out.append((what, column, {k: float(v) for k, v in values.dropna().items()}, measure, filters))
    for key, column in (("category", "'Product'[category]"), ("subcategory", "'Product'[subcategory]"), ("place", "'Place'[place]"), ("month", "'Date'[month]")):
        g, before = now.groupby(key), old.groupby(key)
        add("sales", column, g["sales_value"].sum(), "Sales", y)
        add("lost sales", column, g["lost_value"].sum(), "Lost sales", y)
        add("availability", column, (g["sold"].sum() / (g["sold"].sum() + g["lost"].sum())), "Availability", y)
        add("shelves", column, 1 - g["empty"].sum() / g["listed"].sum(), "Shelves filled", y)
        if key == "category":
            add("sales a year before", column, before["sales_value"].sum(), "Sales a year before", y)
            add("lost a year before", column, before["lost_value"].sum(), "Lost sales a year before", y)
            add("stock", column, now[now["date"] == now["date"].max()].groupby(key)["stock_value"].sum(), "Stock value", y)
            add("cover", column, g["stock_value"].sum() / 364 / (g["cost_value"].sum() / 52), "Weeks of cover", y)
            add("cover a year before", column, before["stock_value"].sum() / 364 / (before["cost_value"].sum() / 52), "Weeks of cover a year before", y)
    add("lost to late suppliers", "'Supplier'[supplier]", now[now["cause_id"] == 1].merge(supplier[["supplier_id", "supplier"]]).groupby("supplier")["lost_value"].sum(), "Lost to late suppliers", y)

    o = read("orders").merge(supplier[["supplier_id", "supplier", "origin"]]).merge(date[["date", "year_name"]], left_on="ordered_on", right_on="date")
    o25, name = o[o["year_name"] == "2025"], "'Supplier'[supplier]"
    came = o25[o25["arrived"] == 1].groupby("supplier")
    add("on time", name, came["on_time"].mean(), "On time", y)
    add("in full", name, came["in_full"].mean(), "In full", y)
    add("days late", name, came["days_late"].mean(), "Average days late", y)
    for q, measure in ((0.1, "Fast delivery"), (0.5, "Usual delivery"), (0.9, "Slow delivery")):
        add(measure, name, came["real_days"].quantile(q), measure, y)
    add("bought", name, o25.groupby("supplier")["order_value"].sum(), "Bought", y)
    add("overdue", name, o[o["overdue"] == 1].groupby("supplier")["order_value"].sum(), "Overdue value", y)

    f = read("forecast").merge(product[["item_id", "subcategory"]], on="item_id").merge(date[["date", "year_name"]], left_on="week_start", right_on="date")
    for ahead in (1, 4, 12):
        g = f[(f["ahead"] == ahead) & (f["year_name"] == "2025")].groupby("subcategory")
        only = f"TREATAS ( {{ {ahead} }}, 'Ahead'[ahead] )"
        add(f"error {ahead}", "'Product'[subcategory]", g["error"].sum() / g["wanted"].sum(), "Forecast error", y, only)
        add(f"simple error {ahead}", "'Product'[subcategory]", g["simple_error"].sum() / g["wanted"].sum(), "Eight-week average error", y, only)
        add(f"bias {ahead}", "'Product'[subcategory]", g["forecast"].sum() / g["wanted"].sum() - 1, "Forecast bias", y, only)

    p = read("proposal").merge(product[["item_id", "category", "item"]], on="item_id")
    g, category = p.groupby("category"), "'Product'[category]"
    for measure, column in (("Orders to place", "to_order"), ("Order value", "propose_value"), ("Proposed units", "propose"), ("Current rule value", "todays_value")):
        add(measure, category, g[column].sum(), measure)
    add("risk", category, p[p["to_order"] == 1].groupby("category")["at_risk"].sum(), "Sales at risk")
    add("run out first", category, p[p["days_empty"] > 0].groupby("category").size(), "Items that run out first")
    add("days without stock", "'Product'[item]", p[p["days_empty"] > 0].set_index("item")["days_empty"], "Days without stock")
    add("order size", "'Product'[item]", p[p["propose"] > 0].set_index("item")["propose"], "Proposed units")

    h = read("health").merge(product[["item_id", "category"]], on="item_id").merge(read("band"))
    last = h[h["month_end"] == h["month_end"].max()]
    add("stock by band", "'Band'[band]", last.groupby("band")["band_value"].sum(), "Stock now")
    add("slow stock", category, last[last["band_id"] > 1].groupby("category")["band_value"].sum(), "Slow stock")

    r = read("replay_total").merge(product[["item_id", "category"]], on="item_id")
    for tag, rows in (("Current", r[(r["rule"] == "Today") & (r["chosen"] == 1)]), ("Proposed", r[(r["rule"] == "Proposed") & (r["chosen"] == 1)])):
        g = rows.groupby("category")
        add(f"{tag} lost", category, g["r_lost_value"].sum(), f"{tag}: lost sales")
        add(f"{tag} stock", category, g["r_stock_value"].sum(), f"{tag}: stock")
        add(f"{tag} availability", category, g["r_sold"].sum() / g["r_wanted"].sum(), f"{tag}: availability")
    for setting, name in read("level").itertuples(index=False):
        g = r[(r["rule"] == "Proposed") & (r["setting"] == setting)].groupby("category")
        add(f"level {name}", category, g["r_stock_value"].sum(), "Proposed: stock", f"TREATAS ( {{ \"{name}\" }}, 'Level'[level_name] )")
    x = read("position").merge(read("state"))
    add("shelves by state", "'State'[state]", x.groupby("state").size(), "Shelves")
    full = f[(f["ahead"] == 12) & (f["year_name"] == "2025")]
    return out, abs(full["forecast"].sum() / full["wanted"].sum() - 1)


def check(folder, model, workspace):
    import sempy.fabric as fabric

    from model.build import LINKS
    from model.measures import M
    problems, done = [], 0

    def ask(dax):
        try:
            return fabric.evaluate_dax(model, dax, workspace=workspace)
        except Exception as e:
            return "ERROR " + re.sub(r"^.*?AdomdCommandActivityId: '[^']*'", "", " ".join(str(e).split()))[:400]
    first = "'Product'[item] = MINX ( FILTER ( ALL ( 'Proposal' ), 'Proposal'[urgency] = 1 ), RELATED ( 'Product'[item] ) )"
    wants, lean = expected(folder)
    if lean > 0.03:
        problems.append(f"the forecast leans {lean:.1%} twelve weeks ahead")
    with ThreadPoolExecutor(6) as pool:                  # does every measure calculate at all, for everything and for one item?
        jobs = [(n, d) for n in M for d in (f'EVALUATE ROW ( "v", [{n}] )', f'EVALUATE CALCULATETABLE ( ROW ( "v", [{n}] ), {first}, \'Date\'[year_name] = "2025", \'Step\'[step_sort] = 5 )')]
        for (n, _), got in zip(jobs, pool.map(lambda j: ask(j[1]), jobs)):
            if isinstance(got, str):
                problems.append(f"{n}: {got[:300]}")
        links = [x for x in LINKS if x[2] != "Cause"]        # most shelf days lost nothing, so they have no cause
        for (a, b, c, d), got in zip(links, pool.map(ask, [f"EVALUATE ROW ( \"v\", COUNTROWS ( EXCEPT ( DISTINCT ( '{a}'[{b}] ), DISTINCT ( '{c}'[{d}] ) ) ) + 0 )" for a, b, c, d in links])):
            if isinstance(got, str) or got.iloc[0, 0] != 0:
                problems.append(f"{a}[{b}] has values that {c}[{d}] does not know: {got if isinstance(got, str) else got.iloc[0, 0]}")
        queries = [f"EVALUATE SUMMARIZECOLUMNS ( {column}, {''.join(x + ', ' for x in filters)}\"v\", [{measure}] )" for _, column, _, measure, filters in wants]
        for (what, column, values, _, _), got in zip(wants, pool.map(ask, queries)):
            if isinstance(got, str):
                problems.append(f"{what}: {got}")
                continue
            have = {row[0]: row[1] for row in got.itertuples(index=False)}
            for k, v in values.items():
                done += 1
                g = have.get(k)
                g = 0.0 if g is None or g != g else float(g)
                if abs(g - v) > max(1e-6 * abs(v), 0.02 if abs(v) > 50 else 1e-4):
                    problems.append(f"{what} by {column} {k}: {g} should be {v}")
    print("\n".join(problems[:30]))
    print(len(M), "measures,", len(links), "links,", done, "figures checked,", len(problems), "problems")
    return problems
