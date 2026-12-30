"""Every name a measure uses exists. A typo would otherwise show up only once the model is published."""
import json
import re

import pytest

from model.build import LINKS, SORT, TABLES, model
from model.measures import M

NO_TEXT = {n: re.sub(r'"[^"]*"', '""', m["dax"]) for n, m in M.items()}


@pytest.mark.parametrize("name", M)
def test_names_exist(name):
    for quoted, plain, column in re.findall(r"(?:'([^']+)'|\b([A-Za-z]\w*))?\[([^\]]+)\]", NO_TEXT[name]):
        t = quoted or plain
        if t:
            assert column in TABLES[t][1], f"{t}[{column}]"
        elif not column.startswith("@"):
            assert column in M, column


@pytest.mark.parametrize("name", M)
def test_table_names_are_quoted(name):
    """DAX takes some plain names for its own words, and says so only once the model is published."""
    dax = re.sub(r"'[^']*'", "", NO_TEXT[name])
    for t in TABLES:
        assert not re.search(rf"\b{t}\s*(\[|,|\))", re.sub(r"\[[^\]]*\]", "[]", dax)), t


@pytest.mark.parametrize("name", M)
def test_brackets_and_variables(name):
    dax = NO_TEXT[name]
    assert dax.count("(") == dax.count(")") and dax.count("{") == dax.count("}")
    clash = {"months", "top", "moves", "points", "before", "earlier", "date", "month", "year", "day", "now", "line", "version", "volume", "rate", "below", "above", "settings"}
    used = {v.lower() for v in re.findall(r"\bVAR\s+(\w+)", dax)}
    assert not clash & used


def test_no_measure_shares_a_name_with_a_column():
    assert not {n.lower() for n in M} & {c.lower() for c in TABLES["Stock"][1]}


def test_measures_do_not_depend_on_themselves():
    needs = {n: {c for c in re.findall(r"(?<![\w'])\[([^\]@]+)\]", dax)} for n, dax in NO_TEXT.items()}

    def walk(n, path):
        assert n not in path, path
        for k in needs[n]:
            walk(k, path + [n])
    for n in M:
        walk(n, [])


def test_links_and_sorting_use_real_columns():
    for a, b, c, d in LINKS:
        assert b in TABLES[a][1] and d in TABLES[c][1] and TABLES[a][1][b] == TABLES[c][1][d]
    for (t, c), by in SORT.items():
        assert {c, by} <= set(TABLES[t][1])


def test_the_definition_is_plain_json():
    tables = json.loads(json.dumps(model("https://example")))["model"]["tables"]
    assert len({t["name"] for t in tables}) == len(TABLES)
