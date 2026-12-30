"""What a planner can know at the end of a week: how much was probably lost to empty shelves, and what will be asked for next.

The planner sees sales, the stock record, the promotion calendar and the deliveries so far. It never sees what customers wanted.
Every figure for a week uses that week and earlier ones only, so the forecasts can be judged fairly afterwards.
"""
import numpy as np

AHEAD, KNOWN = 20, 8                                     # weeks a forecast reaches, and weeks a promotion is planned in advance
BANDS = np.array([0.15, 0.20, 0.25, 0.30])


def beyond(mean, sold, spread):
    """A shelf that sold out had at least `sold` customers. How many more are to be expected? Days vary more than chance alone (negative binomial)."""
    p = spread / (spread + mean)
    chance = p ** spread
    below, below_units = np.zeros(len(mean)), np.zeros(len(mean))
    for c in range(int(sold.max(initial=0))):
        use = c < sold
        below += np.where(use, chance, 0)
        below_units += np.where(use, c * chance, 0)
        chance = chance * (c + spread) / (c + 1) * (1 - p)
    left = 1 - below
    return np.where(left > 1e-6, (mean - below_units) / np.maximum(left, 1e-6) - sold, 0.35 * sold).clip(0)


class Planner:
    LOOK, ALPHA = 8, 0.22                                # weeks behind the rate of a place, and the weight of the newest week in the level

    def __init__(self, items, ranged, sells, promo):
        n = len(items)
        self.sub = items["subcategory"].astype("category").cat.codes.to_numpy()
        self.groups = self.sub.max() + 1
        self.ranged, self.plan = ranged, items["launch_plan"].to_numpy()
        weeks = sells.shape[1] // 7
        self.weeks = weeks
        extra = np.repeat(sells[:, -1:], AHEAD * 7, 1)
        self.sells = np.concatenate([sells, extra], 1)
        self.promo = np.concatenate([promo, np.zeros((n, AHEAD * 7), "f4")], 1)
        self.open = self.sells.reshape(n, -1, 7).mean(2)                             # share of the week on which an item is on sale
        self.band = np.where(self.promo > 0, np.abs(self.promo[..., None] - BANDS).argmin(-1), -1).astype("i1")
        self.season = np.ones((self.groups, weeks + AHEAD))
        self.weekday = np.ones((2, 7))
        self.day_sum = np.zeros((2, 7))
        self.lift_top, self.lift_base = 200 * np.exp(BANDS * 3), np.full(4, 200.0)   # a cautious first guess, which the first promotions correct
        self.sold8, self.need8 = np.zeros((self.LOOK, n, 16)), np.zeros((self.LOOK, n, 16))
        self.level, self.seen = np.full(n, np.nan), np.zeros(n)
        self.miss = np.full(n, np.nan)                                               # usual size of the error, one week ahead
        self.wanted = np.zeros((self.groups, weeks))                                 # sales with lost sales added and promotions taken out, by product group
        self.place = np.ones((self.groups, 16)) / 16
        self.place_sum = np.zeros((self.groups, 16))
        self.swing_top, self.swing_base = 5.0, 15.0                                  # how much days vary beyond chance: 1 / spread
        self.usual_lift = 1.0
        self.week = 0

    # ---- how a week is expected to differ from a normal one
    def lift(self, w, known=None):
        """Days of week w: how much a promotion multiplies sales. Promotions that are not planned yet count as an average."""
        b = self.band[:, w * 7:w * 7 + 7]
        if known is not None and w - known >= KNOWN:
            return np.full(b.shape, self.usual_lift)                                 # nobody knows which products will be promoted, only that some will
        return np.where(b >= 0, (self.lift_top / self.lift_base)[b], 1.0)

    def learn_season(self):
        """At the end of a year: the usual shape of a year for each product group, from the years so far."""
        w = self.week
        if w % 52 or not w:
            return
        years = self.wanted[:, :w].reshape(self.groups, -1, 52)
        s = (years / years.mean(2, keepdims=True)).mean(1)
        s = 0.2 * np.roll(s, 1, 1) + 0.6 * s + 0.2 * np.roll(s, -1, 1)
        s = 1 + (s - 1) * 0.95
        self.season[:, w:] = s[:, np.arange(w, self.season.shape[1]) % 52]
        if w == 52:                                                                  # the first year had no season yet, so its levels carry one
            now = np.arange(44, 52)
            self.level /= (s[:, now].mean(1) / 1)[self.sub]
            self.need8 *= s[:, now].T[:, self.sub][:, :, None]

    # ---- one week
    def update(self, sold, close):
        """sold is item x 16 places x 7 days, close the stock record at the end of each day. Returns the estimated lost units."""
        w, n = self.week, len(self.sub)
        self.learn_season()
        kind = np.array([0] * 15 + [1])
        lift = self.lift(w)
        normal = self.season[self.sub, w][:, None, None] * self.weekday[kind][None] * lift[:, None, :]
        on = self.ranged[:, :, None] & self.sells[:, None, w * 7:w * 7 + 7]
        full = on & (close > 0)                                                      # days on which the shelf was not empty in the evening
        need = normal * full
        # units a normal day for every item and place: the last eight weeks, pulled towards the usual share of the place when there is little to go on
        top, base = self.sold8.sum(0), self.need8.sum(0)
        share = self.place[self.sub] * self.ranged
        share /= np.maximum(share.sum(1, keepdims=True), 1e-9)
        company = (top.sum(1) + 1e-9) / np.maximum((base * share).sum(1), 1e-9)
        company = np.where((base * share).sum(1) > 3, company, self.plan / 7)
        rate = (top + 14 * company[:, None] * share) / (base + 14)
        self.rate = rate
        expected = rate[:, :, None] * normal * on
        lost = np.where(on & ~full & (sold == 0), expected, 0.0)
        out = on & ~full & (sold > 0)                                                # it sold out during the day
        lost[out] = beyond(np.maximum(expected[out], 1e-3), sold[out], self.swing_base / self.swing_top)
        self.swing_top += (((sold - expected) ** 2 - expected) * full)[expected > 1].sum()
        self.swing_base += ((expected ** 2) * full)[expected > 1].sum()
        # lift of promotions, weekdays and shares of places keep learning
        b = self.band[:, w * 7:w * 7 + 7]
        for k in range(4):
            days = (b == k)[:, None, :] & full
            self.lift_top[k] += (sold * days).sum()
            self.lift_base[k] += ((expected / lift[:, None, :]) * days).sum()
        self.day_sum[0] += sold[:, :15].sum((0, 1))
        self.day_sum[1] += sold[:, 15].sum(0)
        self.weekday = self.day_sum / self.day_sum.mean(1, keepdims=True)
        np.add.at(self.place_sum, self.sub, sold.sum(2))
        self.place = self.place_sum / self.place_sum.sum(1, keepdims=True)
        wanted = (sold + lost).sum((1, 2))
        usual = self.season[self.sub, w] * (lift * self.sells[:, w * 7:w * 7 + 7]).mean(1)       # this week against a normal one, for the whole company
        clean = np.divide(wanted, usual, out=np.zeros(n), where=usual > 0)
        np.add.at(self.wanted[:, w], self.sub, clean * self.season[self.sub, w])
        # level: units in a normal week, for the whole company
        live = usual > 0
        start = live & np.isnan(self.level)
        self.level[start] = self.plan[start]
        self.miss[start] = 0.6 * self.plan[start] + 1
        self.miss = np.where(live & (self.seen > 0), 0.92 * self.miss + 0.08 * abs(wanted - self.level * usual), self.miss)
        step = np.maximum(self.ALPHA, 1 / (self.seen + 2))
        self.level = np.where(live, self.level + step * (clean - self.level), self.level)
        self.seen += live
        self.sold8, self.need8 = np.roll(self.sold8, -1, 0), np.roll(self.need8, -1, 0)
        self.sold8[-1], self.need8[-1] = (sold * full).sum(2), need.sum(2)
        self.usual_lift += 0.04 * (min(lift[self.sells[:, w * 7]].mean(), 1.2) - self.usual_lift)
        self.week += 1
        self.learn_season()
        return lost

    # ---- what comes next
    def forecast(self, ahead=AHEAD):
        """Units a week for the whole company in each of the coming weeks: item x week."""
        w = self.week
        level = np.where(np.isnan(self.level), self.plan, self.level)
        out = np.empty((len(level), ahead))
        for h in range(ahead):
            on = self.sells[:, (w + h) * 7:(w + h) * 7 + 7]
            out[:, h] = level * self.season[self.sub, w + h] * (self.lift(w + h, w) * on).mean(1)
        return out

    def shares(self):
        """How the sales of an item are spread over the places."""
        s = self.rate * self.ranged
        return s / np.maximum(s.sum(1, keepdims=True), 1e-9)
