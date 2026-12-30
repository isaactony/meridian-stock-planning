"""The report reads only fields that exist, and its visuals fit their page."""
import pytest

from model.build import TABLES
from model.measures import M
from report import specs
from report.build import files

FILES = {k: v for k, v in files("model").items() if isinstance(v, dict)}
VISUALS = {v["name"]: v for k, v in FILES.items() if k.endswith("/visual.json")}
PAGES = {v["name"]: v for k, v in FILES.items() if k.endswith("/page.json")}


def page_of(name):
    return name.split("_")[0]


def fields(x):
    if isinstance(x, dict):
        for kind in ("Column", "Measure"):
            if kind in x and "Property" in x[kind]:
                source = x[kind]["Expression"]["SourceRef"]
                if "Entity" in source:
                    yield kind, source["Entity"], x[kind]["Property"]
        for v in x.values():
            yield from fields(v)
    elif isinstance(x, list):
        for v in x:
            yield from fields(v)


@pytest.mark.parametrize("name", [*VISUALS, *PAGES])
def test_fields_exist(name):
    for kind, table, field in fields(VISUALS.get(name) or PAGES[name]):
        assert field in M if kind == "Measure" else field in TABLES[table][1], (table, field)


@pytest.mark.parametrize("name", VISUALS)
def test_alt_text(name):
    text = VISUALS[name]["visual"]["visualContainerObjects"]["general"][0]["properties"]["altText"]["expr"]
    assert "Measure" in text or len(text["Literal"]["Value"].strip("'")) > 3


@pytest.mark.parametrize("page", PAGES)
def test_visuals_fit_and_do_not_overlap(page):
    boxes = [(n, v["position"]) for n, v in VISUALS.items() if page_of(n) == page]
    for i, (n, a) in enumerate(boxes):
        assert a["x"] >= 0 and a["x"] + a["width"] <= PAGES[page]["width"] and a["y"] + a["height"] <= PAGES[page]["height"], n
        for m, b in boxes[i + 1:]:
            assert a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"] or a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"], (n, m)


def test_phone_layouts_do_not_overlap():
    for page in ("overview", "orders"):
        boxes = [v["position"] for k, v in FILES.items() if k.endswith("/mobile.json") and f"/{page}/" in k]
        assert len(boxes) >= 4
        for i, a in enumerate(boxes):
            assert a["x"] + a["width"] <= 324
            for b in boxes[i + 1:]:
                assert a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"] or a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"]


@pytest.mark.parametrize("name", [n for n, v in VISUALS.items() if v["visual"]["visualType"] == "tableEx"])
def test_columns_fit_their_table(name):
    v = VISUALS[name]
    assert sum(float(w["properties"]["value"]["expr"]["Literal"]["Value"].rstrip("D")) for w in v["visual"]["objects"]["columnWidth"]) <= v["position"]["width"]


def test_the_category_slicer_offers_exactly_the_categories_of_the_products():
    from report.build import CATEGORIES
    from sim.world import RANGE
    assert CATEGORIES == sorted({r[0] for r in RANGE.values()})


def heights(part):
    """Every vertical scale in a chart."""
    if isinstance(part, dict):
        yield from ([part["y"].get("scale", {})] if isinstance(part.get("y"), dict) else [])
    for p in part.values() if isinstance(part, dict) else part if isinstance(part, list) else []:
        yield from heights(p)


@pytest.mark.parametrize("name", ["availability", "rules", "forecast", "frontier"])
def test_lines_are_never_cut_off_by_a_fixed_axis(name):
    """One category can fall far below the company as a whole."""
    found = list(heights(getattr(specs, name)()))
    assert found
    assert not [x for x in found if x.get("clamp") or isinstance(x.get("domain"), list)]


def test_every_order_has_room_for_its_name_on_a_phone():
    """The timeline writes a name above each of 15 bars, below about 110 pixels of title and axis."""
    height = next(v for k, v in FILES.items() if k.endswith("orders_queue/mobile.json"))["position"]["height"]
    assert (height - 110) / 15 >= 34
