"""The rule Meridian uses today: fixed weeks of stock, based on the sales of the last eight weeks.

Buyers add a third to every order placed between August and early November, for Christmas. Apart from that the rule looks backwards only.
It does not know the season of a product, planned promotions, or sales that were lost because the shelf was empty.
"""
import numpy as np


class Today:
    SHOP, BUY, CHRISTMAS = (1.5, 3.5), (3, 6), 1.33      # weeks at which a place is filled up and to what, and the same for the warehouse on top of the delivery time

    def __init__(self, world):
        self.w = world
        self.promised = world.suppliers["promised_days"].to_numpy()[world.items["supplier_id"]] / 7
        self.plan = world.items["launch_plan"].to_numpy()
        self.share = world.ranged / world.ranged.sum(1, keepdims=True)
        self.age = (world.items["launched_on"] - world.items["launched_on"].min()).dt.days.to_numpy()
        self.end = np.where(world.items["ends_on"].isna(), 9999, (world.items["ends_on"] - world.items["launched_on"].min()).dt.days.fillna(0)).astype(int)
        self.set_on = -99

    def weekly(self, d, sold):
        """Units a week in every place over the last eight weeks. A new product starts with the plan of the buyer."""
        days = np.clip(d - self.age, 0, 56)
        seen = sold[:, :, max(0, d - 56):d].sum(2) / np.maximum(days, 1)[:, None] * 7
        return np.where((days < 28)[:, None], self.plan[:, None] * self.share, seen)

    def morning(self, d, out, state):
        pass

    def count(self, d):
        return False

    def shops(self, d, out, state):
        if d - self.set_on >= 28 or d < self.set_on:     # somebody updates the numbers every four weeks
            rate = self.weekly(d, out["sold"])
            self.low, self.high, self.set_on = np.maximum(1, np.ceil(rate * self.SHOP[0])), np.maximum(2, np.ceil(rate * self.SHOP[1])), d
        return self.low, self.high

    def buy(self, d, out, state):
        rate = self.weekly(d, out["sold"]).sum(1) * ((self.age <= d + self.promised * 7 + 7) & (d < self.end - 28))
        rate = rate * (self.CHRISTMAS if 30 <= (d // 7) % 52 <= 44 else 1)
        point = rate * (self.promised + self.BUY[0])
        return point, np.where(rate > 0, point + rate * (self.BUY[1] - self.BUY[0]), 0)
