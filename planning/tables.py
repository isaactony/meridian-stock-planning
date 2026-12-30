"""Turns three years of the simulated company into the tables of the lakehouse.

The report shows what a planner could know on Monday 29 December 2025: sales, the stock record, orders and estimates. What customers really wanted
is used in one place only, to replay 2025 under two rules.
"""
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import numpy as np
import pandas as pd

from planning.planner import AHEAD, Planner
from planning.rule import TARGET, Planned
from sim.engine import run
from sim.today import Today
from sim.world import DAYS, DC, START, WEEKS, build

VAT, YEAR = 1.2, 728                                     # the last year starts on day 728, Monday 30 December 2024
HORIZONS = (1, 4, 12)
CAUSES = ["Supplier was late", "Ordered too late or too little", "Shelf not refilled in time"]
BANDS = ["Sells within 13 weeks", "13 to 26 weeks", "More than 26 weeks", "No longer sold"]
STATES = ["Empty", "Low", "Healthy", "Too much", "No longer sold"]
SETTINGS = {"Today": [1.5, 2, 3, 4, 5, 6.5], "Proposed": [0.90, 0.93, 0.955, 0.97, 0.985, 0.993]}


def day(d):
    return START + pd.to_timedelta(np.asarray(d), unit="D")


def history(world):
    """The three years as they happened, under the rule in use, and what the planner made of them week by week."""
    out, state = run(world, Today(world))
    planner = Planner(world.items, world.ranged, world.sells, world.promo)
    lost, made = np.zeros(out["sold"].shape, "f4"), np.zeros((WEEKS, len(world.items), AHEAD), "f4")
    for w in range(WEEKS):
        k = slice(w * 7, w * 7 + 7)
        lost[:, :, k] = planner.update(out["sold"][:, :, k], out["stock"][:, :16, k])
        made[w] = planner.forecast()
    rule = Planned(world, planner=planner)
    rule.morning(DAYS, out, state)
    rule.shops(DAYS, out, state)
    return SimpleNamespace(world=world, out=out, state=state, planner=planner, lost=lost, made=made, rule=rule)


def orders(h):
    """One row for every order line. A line that has not arrived shows no arrival, because nobody knows it yet."""
    a = np.array(h.state.lines)
    items = h.world.items
    came = a[:, 4] < DAYS
    t = pd.DataFrame({"order_line": np.arange(len(a)), "item_id": a[:, 0], "supplier_id": items["supplier_id"].to_numpy()[a[:, 0]], "ordered_on": day(a[:, 2]), "promised_on": day(a[:, 3]),
                      "arrived_on": pd.Series(day(a[:, 4])).where(came), "ordered": a[:, 5], "received": np.where(came, a[:, 6], 0), "cost": items["cost"].to_numpy()[a[:, 0]]})
    t["order_value"] = (t["ordered"] * t["cost"]).round(2)
    t["days_late"] = np.where(came, a[:, 4] - a[:, 3], np.maximum(0, DAYS - a[:, 3]))
    t["promised_days"], t["real_days"] = a[:, 3] - a[:, 2], np.where(came, a[:, 4] - a[:, 2], np.nan)
    t["arrived"], t["overdue"] = came.astype(int), (~came & (a[:, 3] < DAYS)).astype(int)
    t["on_time"], t["in_full"] = (came & (a[:, 4] <= a[:, 3] + 2)).astype(int), (came & (a[:, 6] >= a[:, 5])).astype(int)          # two days of grace
    t["otif"] = t["on_time"] * t["in_full"]
    return t.drop(columns="cost")


def causes(h):
    """Why a sale was lost: 1 the supplier was late, 2 the warehouse had ordered too late or too little, 3 the warehouse had stock and the shelf did not."""
    late = np.zeros((len(h.world.items), DAYS + 1), "i2")
    for i, _, _, promised, arrives, _, _ in h.state.lines:
        if arrives > promised + 1:
            late[i, min(promised + 1, DAYS)] += 1
            late[i, min(arrives, DAYS)] -= 1
    late = np.cumsum(late, 1)[:, :DAYS] > 0
    empty = np.zeros(late.shape, bool)                   # was the warehouse empty on this evening or on one of the four before?
    for back in range(5):
        empty[:, back:] |= h.out["stock"][:, DC, :DAYS - back] == 0
    return np.where(~empty, 3, np.where(late, 1, 2)).astype("i1")


def stock(h, days):
    """Daily stock of every item in every place, for a range of days."""
    w, o = h.world, h.out
    on = np.concatenate([w.ranged[:, :, None] & w.sells[:, None, days], np.zeros((len(w.items), 1, days.stop - days.start), bool)], 1)
    level, sold = o["stock"][:, :, days], np.concatenate([o["sold"][:, :, days], np.zeros((len(w.items), 1, days.stop - days.start), "i2")], 1)
    came = o["received"][:, :, days]
    i, p, d = np.nonzero(on | (level > 0) | (sold > 0) | (came > 0))
    price, cost = w.items["price"].to_numpy() / VAT, w.items["cost"].to_numpy()
    lost = np.where(p < 16, h.lost[i, np.minimum(p, 15), d + days.start], 0).round(2)
    cause = h.causes[i, d + days.start]
    s, q = sold[i, p, d], level[i, p, d]
    off = 1 - w.promo[i, d + days.start]
    return pd.DataFrame({"date": day(d + days.start), "item_id": i.astype("i4"), "place_id": p.astype("i4"), "sold": s.astype("i4"), "received": came[i, p, d].astype("i4"), "stock": q.astype("i4"),
                         "sales_value": (s * price[i] * off).round(2), "cost_value": (s * cost[i]).round(2), "stock_value": (q * cost[i]).round(2), "lost": lost.astype("f8"), "lost_value": (lost * price[i] * off).round(2),
                         "lost_margin": (lost * (price[i] * off - cost[i])).round(2), "cause_id": np.where(lost > 0, cause, 0).astype("i4"), "listed": on[i, p, d].astype("i4"), "empty": (on[i, p, d] & (q == 0)).astype("i4")})


def forecasts(h):
    """Forecasts of 2024 and 2025 that were made 1, 4 and 12 weeks before, next to the average of the last eight weeks and to what was wanted."""
    n = len(h.world.items)
    sold = h.out["sold"].sum(1).reshape(n, WEEKS, 7).sum(2)
    wanted = sold + h.lost.sum(1).reshape(n, WEEKS, 7).sum(2)
    live = h.world.sells.reshape(n, WEEKS, 7).all(2)
    rows = []
    for ahead in HORIZONS:
        for k in range(52, WEEKS):
            i = np.flatnonzero(live[:, k])
            made = k - ahead
            simple = sold[:, max(0, made - 7):made + 1].mean(1)
            rows.append(pd.DataFrame({"week_start": START + pd.Timedelta(weeks=k), "item_id": i, "ahead": ahead, "forecast": h.made[made][i, ahead - 1].round(2), "simple": simple[i].round(2), "wanted": wanted[i, k].round(2)}))
    t = pd.concat(rows, ignore_index=True)
    t["error"], t["simple_error"] = (t["forecast"] - t["wanted"]).abs().round(2), (t["simple"] - t["wanted"]).abs().round(2)
    return t


def daily(weekly, weekday):
    return (weekly[:, :, None] / 7 * weekday).reshape(len(weekly), -1)


def proposals(h):
    """What to order this week, with everything that leads to the number. Returns the list and the outlook of every item by week."""
    w, r, s = h.world, h.rule, h.state
    items = w.items
    n, supplier = len(items), items["supplier_id"].to_numpy()
    price, cost = items["price"].to_numpy() / VAT, items["cost"].to_numpy()
    room, wish = r.buy(DAYS, h.out, s)
    k = r.last
    dc, shops, road = s.record[:, DC], s.record[:, :16].sum(1), s.road[:, :, DAYS:].sum((1, 2))
    have, need = dc + s.on_order, (dc + s.on_order <= room)
    pack, least = items["pack_size"].to_numpy(), items["minimum_order"].to_numpy()
    order = np.where(need & (wish > have), np.maximum(least, np.ceil((wish - have) / pack) * pack), 0).astype(int)
    lead = np.rint(k["lead"]).astype(int)

    # open orders are expected after the usual delay of the supplier. One that is already overdue is expected in a week.
    length = AHEAD * 7
    coming, first = np.zeros((n, length)), np.full(n, 9999)
    promised = w.suppliers["promised_days"].to_numpy()
    for i, _, ordered, _, arrives, asked, _ in s.lines:
        if arrives >= DAYS:
            t = ordered + int(round(promised[supplier[i]] * r.ratio[supplier[i]])) - DAYS
            t = 7 if t < 1 else min(t, length - 1)
            coming[i, t] += asked * r.filled[supplier[i]]
            first[i] = min(first[i], t)
    mix = h.planner.weekday[0] * 0.74 + h.planner.weekday[1] * 0.26
    leaves = daily(r.next, mix)

    def play(extra):
        level, path, short = (dc + shops + road).astype(float), np.empty((n, length)), np.zeros((n, length))
        for t in range(length):
            level = level + coming[:, t] + extra[:, t]
            short[:, t] = np.maximum(0, leaves[:, t] - level)
            level = np.maximum(0, level - leaves[:, t])
            path[:, t] = level
        return path, short
    nothing, short = play(np.zeros((n, length)))
    extra = np.zeros((n, length))
    extra[np.arange(n), np.minimum(lead, length - 1)] += order * r.filled[supplier]
    ordered, _ = play(extra)
    out = short > 0.3 * leaves + 1e-9
    runs_out = np.where(out.any(1), out.argmax(1), 9999)
    before = out & (np.arange(length) < lead[:, None]) & (order > 0)[:, None]         # days without stock until the new order arrives. An open order may end the gap for a while
    gap = before.sum(1)
    edge = np.diff(np.pad(before.astype("i1"), ((0, 0), (1, 1))), axis=1)
    gaps = [" ".join(f"{a}-{b}" for a, b in zip(np.flatnonzero(e == 1), np.flatnonzero(e == -1))) for e in edge]
    risk = np.array([short[i, :min(lead[i], length)].sum() for i in range(n)])
    saved = np.array([short[i, min(lead[i], length - 1):].sum() for i in range(n)])             # from the first delivery on, this is what the order prevents

    # the main reason, in the words of a buyer
    span = np.minimum(np.ceil(lead / 7).astype(int) + 1, AHEAD)
    promo = h.planner.promo[:, DAYS:DAYS + 56].any(1)
    recent = np.stack([h.planner.season[h.planner.sub, WEEKS - 1 - b] for b in range(8)]).mean(0)
    coming_season = np.array([h.planner.season[h.planner.sub[i], WEEKS:WEEKS + span[i]].mean() for i in range(n)])
    reason = np.select([gap > 0, promo & (order > 0), coming_season > 1.12 * recent], ["Runs out before a new order can arrive", "Promotion ahead", "Season is starting"], "Down to its reorder point")
    today = Today(w)
    t_room, t_wish = today.buy(DAYS - 1, h.out, s)
    t_order = np.where((have <= t_room) & (t_wish > have), np.maximum(least, np.ceil((t_wish - have) / pack) * pack), 0).astype(int)
    names = np.array(["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"])
    weekday = w.suppliers["order_weekday"].to_numpy()[supplier]
    t = pd.DataFrame({"item_id": np.arange(n), "supplier_id": supplier, "order_on": day(DAYS + weekday), "order_day": names[weekday], "warehouse": dc, "in_shops": shops + road, "on_order": s.on_order,
                      "next_delivery": pd.Series(day(DAYS + np.minimum(first, 5000))).where(first < 9999), "lead_days": lead, "weekly_forecast": k["rate"].round(1), "until_delivery": k["until"].round(0), "safety": k["safety"].round(0),
                      "shelf_stock": (r.shelf.sum(1) * 0.6).round(0), "reorder_point": k["point"].round(0), "propose": order, "propose_value": (order * cost).round(2), "arrives_on": day(DAYS + lead),
                      "runs_out_on": pd.Series(day(DAYS + np.minimum(runs_out, 5000))).where(runs_out < 9999), "days_empty": gap, "gaps": gaps, "at_risk": (risk * price).round(2), "prevents": np.where(order > 0, saved * price, 0).round(2),
                      "todays_order": t_order, "todays_value": (t_order * cost).round(2), "reason": np.where(order > 0, reason, "Nothing to order"), "to_order": (order > 0).astype(int)})
    order_rank = np.lexsort((-t["at_risk"], -t["days_empty"].clip(upper=1), -t["to_order"]))
    t.loc[order_rank, "urgency"] = np.arange(1, n + 1)
    t["urgency"] = t["urgency"].astype(int)
    sigma = np.nan_to_num(h.planner.miss) * 1.25
    look = []
    for a in range(AHEAD):
        e = a * 7 + 6
        band = 1.28 * sigma * (a + 1) ** 0.22
        look.append(pd.DataFrame({"week_start": day(DAYS + a * 7), "item_id": np.arange(n), "expected": r.next[:, a].round(2), "low": np.maximum(0, r.next[:, a] - band).round(2), "high": (r.next[:, a] + band).round(2),
                                  "stock_without": nothing[:, e].round(1), "stock_with": ordered[:, e].round(1)}))
    return t, pd.concat(look, ignore_index=True)


def position(h):
    """Every item in every place this morning: what is there, what should be there, and what is too much."""
    w, r, s = h.world, h.rule, h.state
    n = len(w.items)
    weeks8 = r.next[:, :8].sum(1)[:, None] * r.share
    have, road = s.record[:, :16], s.road[:, :, DAYS:].sum(2)
    live = w.ranged & h.planner.sells[:, DAYS][:, None]
    over = np.where(live, np.maximum(0, have - np.maximum(np.ceil(weeks8), r.shelf)), have)
    state = np.select([~live, have == 0, have + road < np.ceil(0.5 * r.shelf), over > np.maximum(1, 0.25 * r.shelf)], [4, 0, 1, 3], 2)
    i, p = np.nonzero(live | (have > 0))
    cost = w.items["cost"].to_numpy()
    a_day = (weeks8 / 56)[i, p]
    return pd.DataFrame({"item_id": i, "place_id": p, "on_shelf": have[i, p], "on_the_road": road[i, p], "should_have": r.shelf[i, p].astype(int), "a_week": (a_day * 7).round(2), "too_much": over[i, p].astype(int), "too_much_value": (over[i, p] * cost[i]).round(2),
                         "state_id": state[i, p] + 1, "days_left": np.where(a_day > 0, np.minimum(have[i, p] / np.maximum(a_day, 1e-9), 999), 999).round(1), "shelf_value": (have[i, p] * cost[i]).round(2), "one": np.ones(len(i), int)}), n


def transfers(h):
    """Moves from a shop that has more than eight weeks of sales to a shop that is short, when the warehouse cannot help."""
    w, r, s = h.world, h.rule, h.state
    weeks8 = np.ceil(r.next[:, :8].sum(1)[:, None] * r.share)
    have, road = s.record[:, :15], s.road[:, :15, DAYS:].sum(2)
    price, cost = w.items["price"].to_numpy() / VAT, w.items["cost"].to_numpy()
    rows = []
    for i in np.flatnonzero(h.planner.sells[:, DAYS]):
        spare = np.where(w.ranged[i, :15], np.maximum(0, have[i] - np.maximum(weeks8[i, :15], r.shelf[i, :15])), have[i]).astype(int)
        wants = np.where(w.ranged[i, :15], np.maximum(0, np.maximum(r.shelf[i, :15], np.minimum(weeks8[i, :15], r.shelf[i, :15] * 2)) - have[i] - road[i]), 0).astype(int)
        if s.record[i, DC] >= np.maximum(0, r.shelf[i, :15] - have[i] - road[i]).sum():
            continue
        for to in np.argsort(-wants, kind="stable"):
            while wants[to] > 0 and spare.max() > 0:
                a = int(spare.argmax())
                q = min(wants[to], spare[a])
                rows.append((i, a, int(to), int(q), have[i, a], have[i, to], round(q * cost[i], 2), round(q * price[i], 2), round(q * (price[i] - cost[i]), 2)))
                wants[to] -= q
                spare[a] -= q
    t = pd.DataFrame(rows, columns=["item_id", "from_place_id", "to_place_id", "move", "there_from", "there_to", "move_cost_value", "move_sales_value", "move_margin"])
    t = t[t["move_margin"] >= 8].sort_values("move_margin", ascending=False, ignore_index=True)     # below that the handling costs more than it brings
    t.insert(0, "move_rank", np.arange(1, len(t) + 1))
    names = w.places["place"].to_numpy()
    t["from_place"], t["to_place"] = names[t.pop("from_place_id").to_numpy(int)], names[t.pop("to_place_id").to_numpy(int)]
    return t


def health(h):
    """Stock of the whole company at the end of every month, split by how long it takes to sell it."""
    w, cost = h.world, h.world.items["cost"].to_numpy()
    rows = []
    calendar = dates()
    ends = calendar[calendar["past"] == 1].groupby("month_sort")["date"].max().loc[202312:]
    for end in ends:
        d = (end - START).days
        k = (d + 1) // 7 - 1                             # the forecast that was made on that evening
        weekly = h.made[k]
        level = np.maximum(weekly.mean(1), 0)
        run13, run26 = weekly[:, :13].sum(1), weekly.sum(1) + level * 6
        have = h.out["stock"][:, :, d].sum(1).astype(float)
        gone = ~w.sells[:, d]
        a = np.where(gone, 0, np.minimum(have, run13))
        b = np.where(gone, 0, np.minimum(have, run26) - a)
        c = np.where(gone, 0, have - a - b)
        for band, units in enumerate((a, b, c, np.where(gone, have, 0)), 1):
            i = np.flatnonzero(units > 0.005)
            rows.append(pd.DataFrame({"month_end": end, "item_id": i, "band_id": band, "band_units": units[i].round(2), "band_value": (units[i] * cost[i]).round(2)}))
    return pd.concat(rows, ignore_index=True)


def replay(h):
    """2025 again, from the same stock on the same first morning, with the same customers and the same late deliveries, under several settings of both rules."""
    w = h.world
    cut = run(w, Today(w), 0, YEAR)
    past, start = cut
    n = len(w.items)
    price, cost = w.items["price"].to_numpy() / VAT, w.items["cost"].to_numpy()
    want = w.demand[:, :, YEAR:].sum(1)
    off = 1 - w.promo[:, YEAR:]

    def one(job):
        name, setting = job
        if name == "Today":
            rule = Today(w)
            rule.BUY = (setting, setting * 2)
        else:
            p = Planner(w.items, w.ranged, w.sells, w.promo)
            for k in range(YEAR // 7):
                p.update(past["sold"][:, :, k * 7:k * 7 + 7], past["stock"][:, :16, k * 7:k * 7 + 7])
            rule = Planned(w, 1 - (1 - TARGET) * (1 - setting) / 0.03, p)
        o, s = run(w, rule, YEAR, DAYS, start, past["sold"])
        return name, setting, o["sold"][:, :, YEAR:].sum(1), o["stock"][:, :, YEAR:].sum(1), np.array([x[0] for x in s.lines[len(start.lines):]])
    jobs = [(name, v) for name, values in SETTINGS.items() for v in values]
    with ThreadPoolExecutor(4) as pool:
        done = list(pool.map(one, jobs))
    weekly, total = [], []
    for name, setting, sold, level, lines in done:
        lost = (want - sold) * off
        chosen = setting == (3 if name == "Today" else 0.97)
        total.append(pd.DataFrame({"rule": name, "setting": float(setting), "chosen": int(chosen), "item_id": np.arange(n), "r_wanted": want.sum(1), "r_sold": sold.sum(1), "r_lost_value": (lost.sum(1) * price).round(2),
                                   "r_lost_margin": (lost.sum(1) * price - (want - sold).sum(1) * cost).round(2), "r_stock_value": (level.mean(1) * cost).round(2), "r_lines": np.bincount(lines, minlength=n)}))
        if chosen:
            k = np.arange(52)
            i, j = np.meshgrid(np.arange(n), k, indexing="ij")
            weekly.append(pd.DataFrame({"rule": name, "week_start": day(YEAR + j.ravel() * 7), "item_id": i.ravel(), "w_wanted": want.reshape(n, 52, 7).sum(2).ravel(), "w_sold": sold.reshape(n, 52, 7).sum(2).ravel(),
                                        "w_lost_value": (lost.reshape(n, 52, 7).sum(2) * price[:, None]).round(2).ravel(), "w_stock_value": (level.reshape(n, 52, 7).mean(2) * cost[:, None]).round(2).ravel()}))
    return pd.concat(weekly, ignore_index=True), pd.concat(total, ignore_index=True)


def products(h, plan, forecast):
    """The product list with its supplier and two classes: ABC by margin of the last year, XYZ by how hard it is to forecast."""
    w = h.world
    p = w.items.merge(w.suppliers[["supplier_id", "supplier"]], on="supplier_id")
    price, cost = p["price"].to_numpy() / VAT, p["cost"].to_numpy()
    margin = h.out["sold"][:, :, YEAR:].sum((1, 2)) * (price - cost)
    order = np.argsort(-margin, kind="stable")
    share = np.empty(len(p))
    share[order] = (np.cumsum(margin[order]) - margin[order]) / margin.sum()
    p["abc"] = np.select([share < 0.70, share < 0.90], ["A", "B"], "C")
    f = forecast[(forecast["ahead"] == 4) & (forecast["week_start"] >= day(YEAR))].groupby("item_id")[["error", "wanted"]].sum()
    wape = (f["error"] / f["wanted"].clip(lower=1)).reindex(p["item_id"]).fillna(9).to_numpy()
    p["xyz"] = np.select([wape < 0.25, wape < 0.40], ["X", "Y"], "Z")
    p["sold_now"] = h.planner.sells[:, DAYS].astype(int)
    p["status"] = np.where(p["sold_now"] == 1, np.where(p["launched_on"] > day(YEAR), "New in 2025", "In the range"), "No longer sold")
    return p.drop(columns=["launch_plan"])


def dates():
    """Months of whole weeks: a week belongs to the month of its Thursday. Every year then has 52 weeks and starts with January."""
    d = pd.date_range(START, day(DAYS + AHEAD * 7 - 1))
    k = np.arange(len(d))
    first = pd.DatetimeIndex(day(k // 7 * 7 + 3)).to_period("M").to_timestamp()
    t = pd.DataFrame({"date": d, "week_start": day(k // 7 * 7), "month_start": first, "month": first.strftime("%b %Y"), "month_sort": first.year * 100 + first.month, "weekday": d.strftime("%a"), "weekday_sort": d.day_of_week + 1,
                      "past": (k < DAYS).astype(int), "last_year": ((k >= YEAR) & (k < DAYS)).astype(int)})
    t["year_name"] = np.select([k < 364, k < 728, k < DAYS], ["2023", "2024", "2025"], "2026")   # years of 52 weeks. 2025 runs from 30 December 2024 to 28 December 2025
    return t


def tables(items=None):
    """Everything except the daily stock, which is large and is made in parts by stock()."""
    w = build(items=items) if items else build()
    h = history(w)
    h.causes = causes(h)
    f = forecasts(h)
    plan, look = proposals(h)
    week, total = replay(h)
    where, _ = position(h)
    places = w.places.copy()
    places["place_sort"] = places["place_id"]
    s = w.suppliers.copy()
    s["learned_ratio"], s["learned_spread"] = h.rule.ratio.round(4), h.rule.wobble.round(4)
    return h, {
        "date": dates(), "product": products(h, plan, f), "place": places, "supplier": s.drop(columns="order_weekday"), "orders": orders(h), "forecast": f, "proposal": plan, "outlook": look, "position": where, "transfer": transfers(h),
        "health": health(h), "replay": week, "replay_total": total, "promotion": w.promotions, "cause": pd.DataFrame({"cause_id": [1, 2, 3], "cause": CAUSES}), "band": pd.DataFrame({"band_id": [1, 2, 3, 4], "band": BANDS}),
        "state": pd.DataFrame({"state_id": range(1, 6), "state": STATES}), "ahead": pd.DataFrame({"ahead": HORIZONS, "ahead_name": ["1 week ahead", "4 weeks ahead", "12 weeks ahead"]}),
        "level": pd.DataFrame({"setting": SETTINGS["Proposed"], "level_name": ["Lean", "Low", "Medium", "Proposed", "High", "Very high"]}),
        "step": pd.DataFrame({"step_sort": range(1, 8), "step": ["Sales until delivery", "Safety stock", "Stock on shelves", "Reorder point", "In stock and on order", "Order size", "Order"]})}
