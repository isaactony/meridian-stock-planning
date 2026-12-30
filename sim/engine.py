"""Runs the company day by day: deliveries, customers, counts, lorries to the shops and orders to suppliers.

A rule decides what the shops are filled up to, when and how much the warehouse buys, and which shelves are counted out of turn.
It sees the stock record, never the real stock on the shelf.
"""
from copy import deepcopy
from dataclasses import dataclass, field

import numpy as np

from sim.world import DAYS, DC, ONLINE

TRANSIT = np.array([2] * 15 + [1])                       # days on the road
LORRY = np.array([[0, 3], [1, 4]])                       # weekdays on which the two groups of shops are supplied. Online is supplied every weekday


@dataclass
class State:
    real: np.ndarray                                     # item, place 0-16: what is really there
    record: np.ndarray                                   # the same according to the system
    road: np.ndarray                                     # item, place, day of arrival
    due: dict = field(default_factory=dict)              # day -> [(item, quantity that arrives, quantity ordered, order line)]
    on_order: np.ndarray = None
    lines: list = field(default_factory=list)            # order lines: item, week, ordered day, promised day, arrival day, ordered, received


def first(world):
    speed = world.items["launch_plan"].to_numpy() * world.sells[:, 0]
    promised = world.suppliers["promised_days"].to_numpy()[world.items["supplier_id"]] / 7
    share = world.ranged / world.ranged.sum(1, keepdims=True)
    shops = np.ceil(speed[:, None] * share * 2 + world.ranged * (speed[:, None] > 0))
    stock = np.column_stack([shops, np.ceil(speed * (promised + 3))]).astype("i4")
    return State(stock.copy(), stock.copy(), np.zeros((len(speed), 16, DAYS + 8), "i2"), {}, np.zeros(len(speed), "i4"))


def run(world, rule, start=0, end=DAYS, state=None, sold=None):
    """sold holds the sales before the start, so that a rule can look back. Returns the daily tables and the state at the end."""
    s = deepcopy(state) if state else first(world)
    n, items, sup = len(world.items), world.items, world.suppliers
    supplier, pack, least = (items[c].to_numpy() for c in ("supplier_id", "pack_size", "minimum_order"))
    promised, weekday = sup["promised_days"].to_numpy(), sup["order_weekday"].to_numpy()
    out = {k: np.zeros((n, p, DAYS), t) for k, p, t in (("sold", 16, "i2"), ("stock", 17, "i4"), ("real", 17, "i4"), ("received", 17, "i4"))}
    out["on_order"], out["want"] = np.zeros((n, DAYS), "i4"), np.zeros((n, 16, DAYS), "i2")
    if sold is not None:
        out["sold"][:, :, :start] = sold[:, :, :start]
    index, every = np.arange(n), np.arange(16)
    for d in range(start, end):
        w, dow = divmod(d, 7)
        rule.morning(d, out, s)
        # suppliers deliver to the warehouse and lorries reach the shops
        for i, got, asked, line in s.due.pop(d, []):
            s.real[i, DC] += got
            s.record[i, DC] += got
            s.on_order[i] -= asked
            out["received"][i, DC, d] += got
            s.lines[line][5:] = [asked, got]
        came = s.road[:, :, d]
        s.real[:, :16] += came
        s.record[:, :16] += came
        out["received"][:, :16, d] = came
        # goods disappear without a record, and every item is counted once in 13 weeks
        if dow == 2:
            s.real[:, :16] = np.maximum(0, s.real[:, :16] - world.shrink[:, :, w])
        counted = ((index[:, None] + every * 7) % 91 == d % 91) | rule.count(d)
        s.record[:, :16] = np.where(counted, s.real[:, :16], s.record[:, :16])
        # customers
        sold_now = np.minimum(world.demand[:, :, d], s.real[:, :16])
        s.real[:, :16] -= sold_now
        s.record[:, :16] -= sold_now
        out["sold"][:, :, d] = sold_now
        # evening: fill up the shops. When the warehouse has too little, everybody gets the same share of what was asked
        if dow < 5:
            low, high = rule.shops(d, out, s)
            today = np.append(np.isin(dow, LORRY[0]) * (every[:15] % 2 == 0) + np.isin(dow, LORRY[1]) * (every[:15] % 2 == 1), True).astype(bool)
            coming = s.record[:, :16] + s.road[:, :, d + 1:d + 4].sum(2)
            want = np.where(today & world.ranged & world.sells[:, d, None] & (coming <= low), np.maximum(0, high - coming), 0)
            asked, there = want.sum(1), s.real[:, DC]
            ship = np.where((asked > there)[:, None], np.floor(want * (there / np.maximum(asked, 1))[:, None]), want).astype("i4")
            left = np.where(asked > there, there - ship.sum(1), 0)                    # single units go to the places that asked for most
            rank = np.argsort(np.argsort(-want, 1), 1)
            ship += (rank < left[:, None]) & (want > ship)
            s.real[:, DC] -= ship.sum(1)
            s.record[:, DC] -= ship.sum(1)
            for t in (1, 2):
                s.road[:, TRANSIT == t, d + t] += ship[:, TRANSIT == t].astype("i2")
            out["want"][:, :, d] = want
        # orders to suppliers, each on its own weekday
        buying = weekday[supplier] == dow
        if buying.any():
            point, upto = rule.buy(d, out, s)
            have = s.record[:, DC] + s.on_order
            need = buying & (have <= point) & (upto > have)
            amount = np.maximum(least, np.ceil((upto - have) / pack) * pack).astype("i4")
            for i in np.flatnonzero(need):
                u = supplier[i]
                late = d + int(world.lead[u, w])
                got = amount[i] if world.short[i, w] == 1 else int(amount[i] * world.short[i, w])
                s.lines.append([int(i), w, d, d + int(promised[u]), late, int(amount[i]), -1])
                s.due.setdefault(late, []).append((i, got, int(amount[i]), len(s.lines) - 1))
                s.on_order[i] += amount[i]
        out["stock"][:, :, d], out["real"][:, :, d], out["on_order"][:, d] = s.record, s.real, s.on_order
    return out, s


assert ONLINE == 15
