"""The company that is simulated: products, places, suppliers, promotions and what customers want each day.

Everything is drawn once from a fixed seed. Two stock rules can then be compared on the same customers and the same late deliveries.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

SEED, DAYS, WEEKS = 20260104, 1092, 156
START = pd.Timestamp("2023-01-02")                       # a Monday. 156 weeks end on Sunday 28 December 2025
ITEMS, SHOPS, ONLINE, DC = 1200, 15, 15, 16              # places 0-14 are shops, 15 is online, 16 is the warehouse
PLACES = [("Leeds", "North"), ("Manchester", "North"), ("Newcastle", "North"), ("York", "North"), ("Brighton", "South"), ("Southampton", "South"), ("Portsmouth", "South"),
          ("Norwich", "East"), ("Cambridge", "East"), ("Colchester", "East"), ("Bristol", "West"), ("Exeter", "West"), ("Birmingham", "Central"), ("Leicester", "Central"),
          ("Coventry", "Central"), ("Online", "Online"), ("Warehouse", "Warehouse")]
# subcategory: (category, share of products, usual price, margin, shape of the year)
RANGE = {
    "Laptops": ("Electronics", 4, 620, 0.24, "gifts"), "Monitors": ("Electronics", 4, 210, 0.27, "flat"), "Headphones": ("Electronics", 6, 75, 0.38, "gifts"),
    "Smartphones": ("Electronics", 3, 480, 0.20, "gifts"), "Cables and chargers": ("Electronics", 8, 16, 0.58, "flat"),
    "Cookware": ("Home & Kitchen", 7, 38, 0.46, "gifts"), "Decor": ("Home & Kitchen", 8, 24, 0.55, "gifts"), "Small appliances": ("Home & Kitchen", 6, 68, 0.36, "gifts"), "Furniture": ("Home & Kitchen", 4, 190, 0.42, "flat"),
    "Skincare": ("Health & Beauty", 8, 17, 0.56, "flat"), "Supplements": ("Health & Beauty", 7, 19, 0.52, "january"), "Personal care devices": ("Health & Beauty", 5, 58, 0.40, "gifts"),
    "Office chairs": ("Office Supplies", 3, 165, 0.41, "autumn"), "Desk accessories": ("Office Supplies", 7, 18, 0.54, "autumn"), "Paper and notebooks": ("Office Supplies", 7, 8, 0.50, "autumn"), "Printers and ink": ("Office Supplies", 5, 46, 0.31, "autumn"),
    "Camping": ("Sports & Outdoors", 6, 56, 0.44, "summer"), "Cycling": ("Sports & Outdoors", 5, 49, 0.43, "summer"), "Fitness equipment": ("Sports & Outdoors", 5, 72, 0.42, "january"),
}
BRANDS = ["Vantage", "Novapeak", "Orbit", "Kestrel", "Halden", "Lumora", "Fernway", "Brightwell", "Tarn", "Corvo", "Elmstead", "Quill"]
STYLES = ["Lite", "Classic", "Pro", "Max", "Compact", "Plus", "Essential", "Studio", "Select", "Everyday"]
NAMES = ["Ashdown", "Bellweather", "Calder", "Dunmore", "Eastgate", "Fairholt", "Greystone", "Harrow", "Inverleith", "Jessop", "Kilburn", "Langley", "Marlow", "Northway", "Oakridge", "Penrose", "Quayside", "Redfern", "Stanhope", "Thornbury",
         "Upton", "Verity", "Wexcombe", "Yarrow", "Alder", "Brook", "Cobham", "Denby", "Elwood", "Foxley", "Garnet", "Hollis", "Ivory", "Juniper", "Keswick", "Linden", "Mercer", "Nettle", "Orchard", "Pembury", "Rowan", "Selby", "Tilbury", "Wren"]
# origin: (suppliers, promised days from, to, how late on average, spread, chance that a line comes short)
ORIGINS = {"United Kingdom": (16, 5, 12, 0.05, 0.18, 0.05), "European Union": (14, 14, 28, 0.10, 0.22, 0.06), "East Asia": (14, 49, 70, 0.12, 0.17, 0.08)}


@dataclass
class World:
    items: pd.DataFrame
    places: pd.DataFrame
    suppliers: pd.DataFrame
    promotions: pd.DataFrame
    demand: np.ndarray                                   # item, place, day: what customers want to buy
    ranged: np.ndarray                                   # item, place: does this place sell the item?
    sells: np.ndarray                                    # item, day: is the item on sale?
    promo: np.ndarray                                    # item, day: discount of a promotion, or 0
    lead: np.ndarray                                     # supplier, week: days until an order placed in that week arrives
    short: np.ndarray                                    # item, week: share of the ordered quantity that arrives
    shrink: np.ndarray                                   # item, place, week: units that disappear without a record
    day_factor: np.ndarray                               # place, weekday


def shape(kind):
    """How sales of a product group move over the 52 weeks of a year. The average is 1."""
    w = np.arange(52)

    def hill(centre, width, height):
        d = np.minimum(abs(w - centre), 52 - abs(w - centre))
        return height * np.exp(-0.5 * (d / width) ** 2)
    s = {"flat": 1 + hill(47, 1.2, 0.35), "gifts": 1 + hill(48.5, 2.4, 1.35) - hill(5, 5, 0.18), "summer": 0.62 + hill(25, 7, 1.15), "january": 0.86 + hill(1.5, 2.6, 1.15) + hill(35, 3, 0.18), "autumn": 0.9 + hill(35, 3.2, 0.75) + hill(1, 2, 0.2)}[kind]
    return s / s.mean()


def build(seed=SEED, items=ITEMS):
    r = np.random.default_rng(seed)
    groups = list(RANGE)
    share = np.array([RANGE[g][1] for g in groups], float)
    sub = np.sort(r.choice(len(groups), items, p=share / share.sum()))

    # ---- suppliers, each with one or two product groups
    rows = []
    for origin, (n, lo, hi, late, spread, short) in ORIGINS.items():
        for _ in range(n):
            rows.append((origin, int(r.integers(lo, hi + 1)), late * r.uniform(0.2, 2.0), spread * r.uniform(0.6, 1.5), short * r.uniform(0.3, 2.0)))
    suppliers = pd.DataFrame(rows, columns=["origin", "promised_days", "late", "spread", "short_chance"])
    suppliers.insert(0, "supplier_id", np.arange(len(suppliers)))
    suppliers.insert(1, "supplier", [f"{n} {t}" for n, t in zip(r.permutation(NAMES)[:len(suppliers)], r.choice(["Trading", "Supply", "Goods", "Imports", "& Co", "Wholesale"], len(suppliers)))])
    suppliers["order_weekday"] = r.integers(0, 5, len(suppliers))
    far = np.isin(np.array(groups)[sub], ["Laptops", "Monitors", "Headphones", "Smartphones", "Cables and chargers", "Decor", "Small appliances", "Personal care devices", "Fitness equipment", "Camping"])
    near = np.isin(np.array(groups)[sub], ["Paper and notebooks", "Skincare", "Supplements", "Printers and ink"])
    origin = np.where(far, r.choice(3, items, p=[0.15, 0.25, 0.60]), np.where(near, r.choice(3, items, p=[0.62, 0.33, 0.05]), r.choice(3, items, p=[0.35, 0.40, 0.25])))
    supplier = np.empty(items, int)
    for g in range(len(groups)):                         # a product group buys from a few suppliers of each origin
        for k, name in enumerate(ORIGINS):
            here = np.flatnonzero((sub == g) & (origin == k))
            if len(here):
                supplier[here] = r.choice(r.choice(suppliers.index[suppliers["origin"] == name], 3, replace=False), len(here))

    # ---- products
    usual = np.array([RANGE[g][2] for g in groups], float)[sub]
    price = np.round(usual * r.lognormal(0, 0.45, items), 0).clip(4) - 0.01
    margin = (np.array([RANGE[g][3] for g in groups])[sub] + r.normal(0, 0.04, items)).clip(0.12, 0.7)
    cost = np.round(price / 1.2 * (1 - margin), 2)       # the price has 20% VAT in it
    speed = r.lognormal(0, 1.15, items) * (price / 40) ** -0.45
    speed *= 2.6 / speed.mean()                          # units a day over the whole company
    launch = np.where(r.random(items) < 0.16, r.integers(180, 1000, items), -1)
    end = np.where((r.random(items) < 0.11) & (launch < 0), r.integers(500, 1070, items), DAYS)
    pack = np.select([price < 12, price < 30, price < 90, price < 250], [24, 12, 6, 2], 1)
    minimum = np.where(origin == 2, 8, np.where(origin == 1, 4, 2)) * pack
    word = {g: g.rstrip("s").replace("and charger", "and Charger") for g in groups}
    word.update({"Decor": "Decor Piece", "Skincare": "Skin Cream", "Paper and notebooks": "Notebook", "Printers and ink": "Ink Set", "Cookware": "Cook Pan", "Camping": "Camping Kit", "Cycling": "Cycling Kit", "Cables and chargers": "Charging Cable",
                 "Small appliances": "Kitchen Appliance", "Personal care devices": "Care Device", "Desk accessories": "Desk Organiser", "Office chairs": "Office Chair", "Fitness equipment": "Fitness Set", "Furniture": "Side Table"})
    product = pd.DataFrame({
        "item_id": np.arange(items), "sku": [f"M{10001 + i}" for i in range(items)],
        "item": [f"{BRANDS[b]} {word[groups[s]].title()} {STYLES[t]} {n}" for b, s, t, n in zip(r.integers(0, len(BRANDS), items), sub, r.integers(0, len(STYLES), items), r.permutation(items) + 100)],
        "category": [RANGE[groups[s]][0] for s in sub], "subcategory": [groups[s] for s in sub], "supplier_id": supplier, "price": price, "cost": cost, "pack_size": pack, "minimum_order": minimum,
        "launch_plan": np.round(speed * 7 * r.lognormal(0, 0.45, items), 1),          # units a week the buyer expects from a new product
        "launched_on": [START + pd.Timedelta(days=int(max(v, 0))) for v in launch], "ends_on": [START + pd.Timedelta(days=int(v)) if v < DAYS else pd.NaT for v in end]})

    # ---- places and what they sell
    size = np.append(r.lognormal(0, 0.32, SHOPS), 0)
    size[:SHOPS] *= 0.74 / size[:SHOPS].sum()
    size[ONLINE] = 0.26
    places = pd.DataFrame({"place_id": np.arange(17), "place": [p for p, _ in PLACES], "region": [g for _, g in PLACES], "kind": ["Shop"] * SHOPS + ["Online", "Warehouse"]})
    popular = speed.argsort().argsort() / items
    chance = 0.42 + 0.75 * popular[:, None] + 1.2 * (size[None, :SHOPS] - size[:SHOPS].mean()) / size[:SHOPS].mean() * 0.18
    ranged = np.column_stack([r.random((items, SHOPS)) < chance, np.ones(items, bool)])
    taste = r.lognormal(0, 0.35, (items, 16)) * size * ranged
    taste /= taste.sum(1, keepdims=True)

    # ---- what customers want: level x trend x season x weekday x promotion x luck
    d = np.arange(DAYS)
    week, sells = d // 7, (d >= launch[:, None]) & (d < end[:, None])
    season = np.stack([shape(RANGE[g][4]) for g in groups])[sub][:, week % 52]
    trend = np.exp(r.normal(0.03, 0.16, items)[:, None] * (d / 364))
    luck = np.empty((items, WEEKS))
    luck[:, 0] = r.normal(0, 0.18, items)
    for w in range(1, WEEKS):
        luck[:, w] = 0.8 * luck[:, w - 1] + r.normal(0, 0.18 * 0.6, items)
    weekday = np.array([[0.80, 0.78, 0.84, 0.92, 1.10, 1.42, 1.14]] * SHOPS + [[1.16, 1.06, 1.0, 0.98, 0.94, 0.86, 1.0]])
    promo, lift = np.zeros((items, DAYS), "f4"), np.ones((items, DAYS), "f4")
    rows = []
    for w in range(4, WEEKS - 1, 2):                     # a new promotion of two weeks starts every second Monday
        chosen = r.choice(items, 42, replace=False)
        for i in chosen[sells[chosen, w * 7] & sells[chosen, min(w * 7 + 13, DAYS - 1)]]:
            off = r.choice([0.15, 0.20, 0.25, 0.30])
            days = slice(w * 7, w * 7 + 14)
            promo[i, days], lift[i, days] = off, np.exp(off * 3.4 + r.normal(0, 0.22))
            rows.append((len(rows), i, START + pd.Timedelta(weeks=w), START + pd.Timedelta(days=w * 7 + 13), off))
    promotions = pd.DataFrame(rows, columns=["promotion_id", "item_id", "starts_on", "ends_on", "discount"])
    company = speed[:, None] * trend * season * np.exp(luck[:, week]) * lift * sells
    demand = np.empty((items, 16, DAYS), "i2")
    for p in range(16):
        mean = company * taste[:, p, None] * weekday[p, d % 7]
        demand[:, p] = r.poisson(mean * r.gamma(3.0, 1 / 3.0, mean.shape))

    # ---- deliveries and mistakes that no rule can choose
    s = suppliers
    lead = s["promised_days"].to_numpy()[:, None] * (1 + s["late"].to_numpy()[:, None]) * np.exp(r.normal(0, 1, (len(s), WEEKS)) * s["spread"].to_numpy()[:, None])
    asia = (s["origin"] == "East Asia").to_numpy()
    lead[asia, 134:144] += 21                            # ships take a longer route for orders placed from 28 July to 5 October 2025
    worst = int(s.index[s["origin"] == "European Union"][np.argmax([(supplier == i).sum() for i in s.index[s["origin"] == "European Union"]])])
    lead[worst, 124:] *= 1.6                             # one large supplier gets slower from May 2025
    short = np.where(r.random((items, WEEKS)) < s["short_chance"].to_numpy()[supplier][:, None], r.uniform(0.3, 0.9, (items, WEEKS)), 1.0)
    shrink = np.where(r.random((items, 16, WEEKS)) < 0.0022 * np.sqrt(speed)[:, None, None] * ranged[:, :, None], r.integers(2, 9, (items, 16, WEEKS)), 0).astype("i2")
    shrink[:, ONLINE] = 0
    return World(product, places, suppliers.drop(columns=["late", "spread", "short_chance"]), promotions, demand, ranged, sells, promo, np.maximum(2, np.rint(lead)).astype(int), short, shrink, weekday)
