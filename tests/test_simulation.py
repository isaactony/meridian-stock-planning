"""The simulated company obeys the laws of a warehouse: nothing appears or disappears without a reason."""
import numpy as np
import pytest

from sim.engine import run
from sim.today import Today
from sim.world import DC, ONLINE, WEEKS, build


@pytest.fixture(scope="module")
def world():
    return build(items=160)


@pytest.fixture(scope="module")
def result(world):
    return run(world, Today(world))


def test_same_seed_same_company(world):
    again = build(items=160)
    assert (again.demand == world.demand).all() and again.items.equals(world.items)


def test_nobody_buys_what_is_not_there(world, result):
    o, _ = result
    assert (o["sold"] <= world.demand).all() and (o["real"] >= 0).all() and (o["stock"] >= 0).all()


def test_every_unit_in_a_shop_is_accounted_for(world, result):
    """Stock tonight = stock last night + received - sold - goods that disappeared (never more than there were)."""
    o, _ = result
    real, change = o["real"][:, :16], o["received"][:, :16] - o["sold"]
    gone = real[:, :, :-1] + change[:, :, 1:] - real[:, :, 1:]
    assert (gone >= 0).all()
    wednesday = np.arange(1, real.shape[2]) % 7 == 2
    assert gone[:, :, ~wednesday].sum() == 0 and gone.sum() <= world.shrink.sum()


def test_the_warehouse_sends_what_the_shops_receive(result):
    o, s = result
    left = o["received"][:, DC, 1:] - np.diff(o["real"][:, DC])
    assert (left >= 0).all()
    arrived, on_road = o["received"][:, :16].sum(), s.road[:, :, o["sold"].shape[2]:].sum()
    first_day = left.sum() - arrived - on_road           # what left on the very first evening is not in the differences
    assert first_day <= 0 and abs(first_day) < 0.01 * arrived


def test_order_lines_arrive_as_the_supplier_delivers(world, result):
    _, s = result
    a = np.array(s.lines)
    came = a[a[:, 6] >= 0]
    assert (came[:, 6] <= came[:, 5]).all() and (a[:, 4] > a[:, 2]).all()
    pack, least = (world.items[c].to_numpy()[a[:, 0]] for c in ("pack_size", "minimum_order"))
    assert (a[:, 5] % pack == 0).all() and (a[:, 5] >= least).all()


def test_products_sell_only_where_and_when_they_are_offered(world):
    assert world.demand[~world.ranged].sum() == 0 and world.ranged[:, ONLINE].all()
    assert (world.demand.sum(1) * ~world.sells).sum() == 0


def test_a_run_can_stop_and_continue(world, result):
    """The replay of the last year depends on this."""
    past, state = run(world, Today(world), 0, 728)
    rest, _ = run(world, Today(world), 728, 756, state, past["sold"])
    whole, _ = result
    assert (past["sold"][:, :, :728] == whole["sold"][:, :, :728]).all()
    assert abs(rest["sold"][:, :, 728:756].sum() / whole["sold"][:, :, 728:756].sum() - 1) < 0.02


def test_the_shipping_delay_is_in_the_data(world):
    far = (world.suppliers["origin"] == "East Asia").to_numpy()
    assert world.lead.shape == (len(far), WEEKS)
    assert world.lead[far, 134:144].mean() - world.lead[far, 100:134].mean() > 15
