"""The rule this project proposes: stock follows the forecast, and safety stock follows the errors that were really made.

A shop gets the smallest level that keeps the target share of sales until the next lorry. The warehouse buys when the stock of the whole
company, together with what is on order, no longer covers the delivery time.
"""
import numpy as np

from planning.planner import AHEAD, Planner

LINE_COST, HOLDING = 18.0, 0.22                          # pounds to handle one order line, and the yearly cost of stock as a share of its value
TARGET = np.array([0.985, 0.97, 0.94])                   # share of the wanted units that classes A, B and C should be able to sell
GRID = np.exp(np.linspace(np.log(0.005), np.log(400), 160))


def normal_loss():
    z = np.linspace(-3, 4, 701)
    pdf = np.exp(-z * z / 2) / np.sqrt(2 * np.pi)
    cdf = np.concatenate([[0], np.cumsum((pdf[1:] + pdf[:-1]) / 2 * 0.01)]) + 0.00135
    return z, pdf - z * (1 - cdf)


Z, LOSS = normal_loss()


def shelf_levels(target, spread):
    """For every average demand in GRID: the smallest stock from which at least the target share of it can be sold."""
    out, p = np.zeros(len(GRID)), spread / (spread + GRID)
    chance, below, sold = p ** spread, np.zeros(len(GRID)), np.zeros(len(GRID))
    for s in range(1, 2000):
        below = below + chance
        sold = sold + (1 - below)                        # the s-th unit is sold when at least s customers come
        out = np.where((out == 0) & (sold >= target * GRID), s, out)
        chance = chance * (s - 1 + spread) / s * (1 - p)
        if (out > 0).all():
            break
    return out


class Planned:
    def __init__(self, world, target=TARGET, planner=None):
        self.items, self.sup = world.items, world.suppliers
        self.supplier = self.items["supplier_id"].to_numpy()
        self.promised = self.sup["promised_days"].to_numpy()
        self.cost, self.margin = self.items["cost"].to_numpy(), (self.items["price"] / 1.2 - self.items["cost"]).to_numpy()
        self.ranged, self.target = world.ranged, np.asarray(target, float)
        self.p = planner or Planner(world.items, world.ranged, world.sells, world.promo)
        self.ratio, self.wobble, self.filled = np.full(len(self.sup), 1.1), np.full(len(self.sup), 0.2), np.full(len(self.sup), 0.97)
        self.levels = [shelf_levels(t, 2.0) for t in self.target]
        self.odd = np.zeros(self.ranged.shape, bool)
        self.quiet = np.zeros(self.ranged.shape)

    # ---- what was learned by Monday morning
    def morning(self, d, out, state):
        if d % 7 or d < 7:
            return
        week = slice(d - 7, d)
        while self.p.week < d // 7:
            k = self.p.week
            self.p.update(out["sold"][:, :, k * 7:k * 7 + 7], out["stock"][:, :16, k * 7:k * 7 + 7])
        self.next = self.p.forecast()
        self.share = self.p.shares()
        self.learn_deliveries(d, state.lines)
        self.classes()
        # a shelf that should have sold several units by now, and did not, is counted even though the record shows stock
        expected = self.p.rate * self.p.season[self.p.sub, d // 7 - 1][:, None] * 7 * self.p.open[:, d // 7 - 1][:, None]
        self.quiet = np.where(out["sold"][:, :, week].sum(2) > 0, 0, self.quiet + expected)
        self.odd = (self.quiet > 4.5) & (out["stock"][:, :16, d - 1] > 0)
        self.asked_on = d

    def count(self, d):
        if d % 7 == 0 and self.odd.any():
            self.quiet = np.where(self.odd, 0, self.quiet)
            return self.odd
        return False

    def learn_deliveries(self, d, lines):
        """Real against promised delivery time and quantity of every supplier. New orders count more: the weight halves every ten weeks.

        An order that is already overdue counts with its age so far. Waiting for it to arrive would hide a delay until it is over.
        """
        a = np.array(lines[-14000:]) if lines else np.empty((0, 7), int)
        a = a[a[:, 2] >= d - 280]
        came = a[:, 4] < d
        a = a[came | (d > a[:, 3])]
        if not len(a):
            return
        came = a[:, 4] < d
        s = self.supplier[a[:, 0]]
        _, one = np.unique(np.column_stack([s, a[:, 1]]), axis=0, return_index=True)          # one delivery counts once, however many lines it has
        n = len(self.sup)
        r = (np.where(came, a[:, 4], d) - a[:, 2])[one] / np.maximum(a[one, 3] - a[one, 2], 1)
        weight = 0.5 ** ((d - a[one, 2] - self.promised[s[one]]).clip(0) / 70)
        total = np.bincount(s[one], weight, n)
        mean = (np.bincount(s[one], weight * r, n) + 1.5 * 1.1) / (total + 1.5)
        var = (np.bincount(s[one], weight * (r - mean[s[one]]) ** 2, n) + 1.5 * 0.2 ** 2) / (total + 1.5)
        self.ratio, self.wobble = mean, np.sqrt(var)
        self.filled = (np.bincount(s, a[:, 6] * came, n) + 97) / (np.bincount(s, a[:, 5] * came, n) + 100)

    def classes(self):
        """A products earn the first 70 percent of the expected margin, B the next 20, C the rest."""
        value = self.next[:, :13].sum(1) * self.margin
        order = np.argsort(-value)
        run = np.cumsum(value[order]) / value.sum()
        self.abc = np.empty(len(value), int)
        self.abc[order] = np.searchsorted([0.70, 0.90], run - value[order] / value.sum(), side="right")

    # ---- decisions
    def days_ahead(self, d, first, last):
        """Units a day for every place, summed over the days d + first to d + last."""
        total = np.zeros(self.ranged.shape)
        week = d // 7
        for k in range(d + first, d + last + 1):
            kind = np.append(np.repeat(self.p.weekday[0, k % 7], 15), self.p.weekday[1, k % 7])
            total += self.next[:, k // 7 - week][:, None] / 7 * self.share * kind
        return total

    def shops(self, d, out, state):
        dow = d % 7
        shop = 5 if dow in (0, 1) else 6                 # until the lorry after the next one: 3 or 4 days to it and 2 on the road
        mean = self.days_ahead(d, 1, shop)
        mean[:, 15] = self.days_ahead(d, 1, 4 if dow == 4 else 2)[:, 15]
        at = np.searchsorted(GRID, mean).clip(0, len(GRID) - 1)
        level = np.stack(self.levels)[self.abc[:, None], at]
        level = np.where(self.ranged & (mean > 0), np.maximum(level, 1), 0)
        self.shelf = level
        return level - 1, level

    def cover(self, d, weeks):
        """Expected sales of the company from tomorrow over a number of weeks, which may be a fraction."""
        run = np.column_stack([np.zeros(len(self.next)), np.cumsum(self.next, 1)])
        a = (d % 7 + 1) / 7

        def upto(t):
            t = np.clip(t, 0, AHEAD - 0.001)
            k = t.astype(int)
            i = np.arange(len(run))
            return run[i, k] + (run[i, k + 1] - run[i, k]) * (t - k)
        return upto(np.full(len(run), a) + weeks) - upto(np.full(len(run), a))

    def numbers(self, d):
        """Everything behind an order: expected sales until the next chance to act, safety stock and order size."""
        lead = self.promised * self.ratio
        weeks = lead[self.supplier] / 7
        span = weeks + 1                                 # an order placed now has to last until the one of next week arrives
        until = self.cover(d, span)
        rate = until / span
        year = self.cover(d, np.full(len(rate), 13.0)) * 4
        size = np.sqrt(2 * year * LINE_COST / (HOLDING * self.cost))
        size = np.clip(size, rate * 1, rate * 6)
        miss = np.nan_to_num(self.p.miss) * 1.25 * span ** 0.72
        wait = rate * self.promised[self.supplier] / 7 * self.wobble[self.supplier]
        sigma = np.sqrt(miss ** 2 + wait ** 2) + 1e-6
        allowed = (1 - self.target[self.abc]) * np.maximum(size, rate) / sigma
        z = np.interp(-allowed, -LOSS, Z).clip(0, 3.2)
        return {"lead": weeks * 7, "until": until, "safety": z * sigma, "size": size, "rate": rate, "sigma": sigma, "z": z}

    def buy(self, d, out, state):
        k = self.numbers(d)
        shelf = self.shelf.sum(1) if hasattr(self, "shelf") else 0
        point = np.where(k["until"] > 0, k["until"] + k["safety"] + shelf * 0.6, 0)
        later = self.cover(d, k["lead"] / 7 + 8)         # nothing is bought beyond the end of a product
        upto = np.minimum(point + k["size"], later + k["safety"] + shelf * 0.6)
        around = state.record[:, :16].sum(1) + state.road[:, :, d + 1:d + 4].sum((1, 2))
        self.last = {**k, "point": point, "upto": upto}
        return point - around, np.where(later > k["until"], (upto - around) / self.filled[self.supplier], -1)
