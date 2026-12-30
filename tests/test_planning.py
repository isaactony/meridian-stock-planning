"""The planning layer: it never looks ahead, it beats the simple method, and its orders can really be placed."""
import numpy as np
import pandas as pd
import pytest

from planning.planner import Planner, beyond
from planning.rule import GRID, shelf_levels
from planning.tables import HORIZONS, SETTINGS, YEAR, stock, tables
from sim.world import DAYS, DC, WEEKS


@pytest.fixture(scope="module")
def made():
    return tables(items=160)


def feed(w, sold, close, weeks):
    p = Planner(w.items, w.ranged, w.sells, w.promo)
    for k in range(weeks):
        p.update(sold[:, :, k * 7:k * 7 + 7], close[:, :, k * 7:k * 7 + 7])
    return p.forecast()


def test_a_forecast_does_not_change_when_the_future_does(made):
    h, _ = made
    sold, close = h.out["sold"], h.out["stock"][:, :16]
    other, promo = sold.copy(), h.world.promo.copy()
    other[:, :, 90 * 7:] = 7
    promo[:, (90 + 8) * 7:] = 0.3                        # promotions further than eight weeks away are not planned yet
    a = feed(h.world, sold, close, 90)
    b = feed(type("W", (), {**vars(h.world), "promo": promo}), other, close, 90)
    assert np.allclose(a, b) and np.allclose(a, h.made[89])


def test_the_forecast_beats_the_average_of_eight_weeks(made):
    f = made[1]["forecast"]
    for ahead in HORIZONS:
        t = f[f["ahead"] == ahead]
        assert t["error"].sum() < 0.9 * t["simple_error"].sum()
        assert abs(t["forecast"].sum() / t["wanted"].sum() - 1) < 0.10          # 160 products give a rough season. deploy/check.py holds the full company to 3 percent


def test_lost_sales_are_estimated_with_care(made):
    """The estimate stays below the truth, because losses behind a wrong stock record cannot be seen."""
    h, _ = made
    truth = (h.world.demand - h.out["sold"])[:, :, 364:].sum()
    assert 0.5 * truth < h.lost[:, :, 364:].sum() < 1.05 * truth


def test_customers_missed_after_selling_out():
    r = np.random.default_rng(1)
    want = r.poisson(4 * r.gamma(2, 1 / 2, 400_000))
    for shelf in (1, 3, 6):
        missed = (want[want >= shelf] - shelf).mean()
        assert abs(beyond(np.array([4.0]), np.array([shelf]), 2.0)[0] - missed) < 0.05


def test_shelf_levels_reach_their_target():
    levels = shelf_levels(0.97, 2.0)
    r = np.random.default_rng(2)
    for at in (60, 90, 120):
        want = r.poisson(GRID[at] * r.gamma(2, 1 / 2, 300_000))
        assert np.minimum(want, levels[at]).sum() / want.sum() > 0.965
        assert np.minimum(want, levels[at] - 1).sum() / want.sum() < 0.975
    assert (np.diff(levels) >= 0).all()


def test_proposed_orders_can_be_placed(made):
    h, t = made
    p, items = t["proposal"], h.world.items
    o = p[p["propose"] > 0]
    pack, least = items["pack_size"].to_numpy()[o["item_id"]], items["minimum_order"].to_numpy()[o["item_id"]]
    assert len(o) and (o["propose"] % pack == 0).all() and (o["propose"] >= least).all()
    stock_now = o["warehouse"] + o["in_shops"] + o["on_order"]
    assert (stock_now <= o["reorder_point"] + 1).all()
    assert not o["item_id"].isin(np.flatnonzero(~h.world.sells[:, -1])).any()          # nothing is bought that is no longer sold
    assert (p["reorder_point"] - p[["until_delivery", "safety", "shelf_stock"]].sum(axis=1)).abs().max() <= 2 or (p["until_delivery"] == 0).any()


def test_a_delivery_on_its_way_ends_a_gap(made):
    """Days without stock are the days on which nothing is there, not all the days from the first empty one to the new order."""
    p = made[1]["proposal"]
    parts = p["gaps"].str.split().map(lambda g: [tuple(map(int, x.split("-"))) for x in g])
    assert (parts.map(lambda g: sum(b - a for a, b in g)) == p["days_empty"]).all()
    assert all(b <= lead for g, lead in zip(parts, p["lead_days"]) for _, b in g)
    first = (p["runs_out_on"] - pd.Timestamp("2025-12-29")).dt.days
    whole = (p["lead_days"] - first).clip(lower=0).where(p["propose"] > 0, 0).fillna(0)
    assert (p["days_empty"] <= whole).all() and ((p["days_empty"] > 0) == (whole > 0)).all()
    assert (p.loc[p["days_empty"] == 0, "gaps"] == "").all()


def test_open_orders_do_not_give_away_their_arrival(made):
    o = made[1]["orders"]
    assert o.loc[o["arrived"] == 0, ["arrived_on", "real_days"]].isna().all().all()
    assert (o.loc[o["arrived"] == 0, "received"] == 0).all() and o["arrived_on"].max() <= pd.Timestamp("2025-12-28")


def test_daily_stock_equals_the_simulation(made):
    h, _ = made
    parts = pd.concat([stock(h, slice(a, a + 364)) for a in range(0, DAYS, 364)])
    assert not parts.duplicated(["date", "item_id", "place_id"]).any()
    assert parts["sold"].sum() == h.out["sold"].sum() and parts["stock"].sum() == h.out["stock"].sum() and parts["received"].sum() == h.out["received"].sum()
    assert abs(parts["lost"].sum() / h.lost.sum() - 1) < 0.002
    assert (parts.loc[parts["place_id"] == DC, "sold"] == 0).all()
    assert ((parts["lost"] > 0) == (parts["cause_id"] > 0)).all()


def test_both_rules_meet_the_same_customers(made):
    h, t = made
    r = t["replay_total"]
    want = h.world.demand[:, :, YEAR:].sum()
    assert len(r) == len(h.world.items) * sum(map(len, SETTINGS.values()))
    assert (r.groupby(["rule", "setting"])["r_wanted"].sum() == want).all()
    assert (t["replay"].groupby("rule")["w_wanted"].sum() == want).all() and t["replay"]["week_start"].nunique() == 52


def test_more_stock_sells_more(made):
    r = made[1]["replay_total"].groupby(["rule", "setting"])[["r_stock_value", "r_sold"]].sum()
    for rule in SETTINGS:
        assert r.loc[rule, "r_stock_value"].is_monotonic_increasing and r.loc[rule, "r_sold"].iloc[-1] > r.loc[rule, "r_sold"].iloc[0]


def test_stock_by_age_adds_up(made):
    h, t = made
    last = t["health"][t["health"]["month_end"] == t["health"]["month_end"].max()]
    cost = h.world.items["cost"].to_numpy()
    assert abs(last["band_value"].sum() - (h.out["stock"][:, :, -1].sum(1) * cost).sum()) < 5
    assert WEEKS * 7 == DAYS


def test_every_table_has_its_keys(made):
    t = made[1]
    for n, d in t.items():
        assert len(d) or n == "transfer", n
        if "item_id" in d:
            assert d["item_id"].isin(t["product"]["item_id"]).all(), n
    for n in ("date", "product", "place", "supplier"):
        assert not t[n].iloc[:, 0].duplicated().any()


def test_every_year_has_twelve_months_of_whole_weeks(made):
    d = made[1]["date"]
    past = d[d["past"] == 1]
    assert (past.groupby("year_name")["month_sort"].nunique() == 12).all() and (past.groupby("year_name").size() == 364).all()
    assert (past.groupby("month_sort").size() % 7 == 0).all() and (d.groupby("week_start")["month_sort"].nunique() == 1).all()
    assert not made[1]["health"].merge(d, left_on="month_end", right_on="date").groupby("month_sort")["month_end"].nunique().gt(1).any()


def test_about_nine_of_ten_weeks_fall_in_the_forecast_range(made):
    """The range on the item page is made like this one. Here it is held against four weeks ahead in the last year."""
    h, _ = made
    w, n = h.world, len(h.world.items)
    p = Planner(w.items, w.ranged, w.sells, w.promo)
    wanted = (h.out["sold"].sum(1) + h.lost.sum(1)).reshape(n, WEEKS, 7).sum(2)
    live, inside, total = w.sells.reshape(n, WEEKS, 7).all(2), 0, 0
    for k in range(WEEKS - 4):
        p.update(h.out["sold"][:, :, k * 7:k * 7 + 7], h.out["stock"][:, :16, k * 7:k * 7 + 7])
        if k >= 104:
            band = 1.28 * 1.25 * np.nan_to_num(p.miss) * 4 ** 0.22
            ok, real, guess = live[:, k + 4], wanted[:, k + 4], h.made[k][:, 3]
            inside += ((real >= np.floor(guess - band)) & (real <= np.ceil(guess + band)))[ok].sum()
            total += ok.sum()
    assert 0.82 < inside / total < 0.96
