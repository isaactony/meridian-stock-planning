"""The Vega-Lite charts that Deneb draws. Field names are the names in the model."""
HOT, INK, DARK, BAR, MUTED, GRID = "#c2410c", "#1b2733", "#3d4f5f", "#8fa1b0", "#5d6b78", "#dfe4e8"
FONT = "Segoe UI, wf_segoe-ui_normal, Helvetica Neue, Helvetica, Arial, sans-serif"
CONFIG = {"view": {"stroke": None}, "font": FONT, "background": None, "text": {"font": FONT, "fontSize": 12, "color": INK}, "title": {"font": FONT},
          "axis": {"labelFont": FONT, "titleFont": FONT, "labelFontSize": 12, "labelColor": MUTED, "titleFontSize": 12, "titleColor": MUTED, "titleFontWeight": "normal", "grid": False, "domain": False, "ticks": False}}


def money(v, plus=False):
    """A Vega expression that writes -55465 as −£55k."""
    a = f"abs({v})"
    sign = f"({v} <= -0.5 ? '−' : {v} < 0.5 ? '' : '{'+' if plus else ''}')"
    return f"{sign} + '£' + ({a} >= 1e6 ? format({a} / 1e6, '.2f') + 'm' : {a} >= 1e3 ? format({a} / 1e3, {a} < 1e4 ? '.1f' : '.0f') + 'k' : format({a}, '.0f'))"


def calc(**k):
    return [{"calculate": v, "as": n} for n, v in k.items()]


def chart(**k):
    return {"data": {"name": "dataset"}, "width": "container", "height": "container", "autosize": {"type": "fit", "contains": "padding"}, **k}


def q(field, **k):
    return {"field": field, "type": "quantitative", **k}


def o(field, **k):
    return {"field": field, "type": "ordinal", **k}


def when(test, yes, no):
    return {"condition": {"test": test, "value": yes}, "value": no}


def tip(field, title, **k):
    return {"field": field, "title": title, **k}


MONTHS = {"field": "month_start", "type": "ordinal", "timeUnit": "yearmonth", "axis": {"labelAngle": 0, "title": None, "labelPadding": 5, "labelOverlap": True, "labelExpr": "month(datum.value) == 0 ? [timeFormat(datum.value, '%b'), timeFormat(datum.value, '%Y')] : timeFormat(datum.value, '%b')"}}
WEEK = {"field": "week_start", "type": "temporal", "title": None, "axis": {"format": "%b %Y", "tickCount": 6, "labelOverlap": True, "labelFlush": True, "labelPadding": 8}}
SHARE = {"title": None, "axis": {"format": ".0%", "grid": True, "gridColor": GRID, "tickCount": 4}}


def legend(words):
    return {"title": None, "orient": "top", "labelFontSize": 12, "labelColor": INK, "symbolType": "square", "symbolSize": 90, "columnPadding": 14, "offset": 4, "labelLimit": 260, "columns": 0, "values": words}


def availability():
    y = {**SHARE, "scale": {"domain": {"unionWith": [0.86, 1]}, "zero": False, "nice": False, "padding": 12}}
    v = "datum['Availability of every week']"
    return chart(transform=[{"filter": f"isValid({v})"}, {"window": [{"op": "rank", "as": "place"}], "sort": [{"field": "Availability of every week"}]}] + calc(goal="datum['Availability target']") + calc(short=f"min({v}, datum.goal)"), layer=[
        {"mark": {"type": "area", "color": HOT, "opacity": 0.18, "interpolate": "monotone"}, "encoding": {"x": WEEK, "y": q("short", **y), "y2": {"field": "goal"}}},
        {"mark": {"type": "line", "color": DARK, "strokeWidth": 1.6, "interpolate": "monotone"}, "encoding": {"x": WEEK, "y": q("Availability of every week", **y)}},
        {"transform": [{"aggregate": [{"op": "max", "field": "goal", "as": "goal"}]}], "mark": {"type": "rule", "color": INK, "strokeDash": [3, 3]}, "encoding": {"y": q("goal", **y)}},
        {"transform": [{"filter": "datum.place == 1"}] + calc(words=f"format({v}, '.0%') + ' in the week of ' + timeFormat(datum.week_start, '%e %b %Y')"), "layer": [
            {"mark": {"type": "point", "filled": True, "size": 60, "color": HOT, "opacity": 1}, "encoding": {"x": WEEK, "y": q("Availability of every week", **y)}},
            *({"transform": [{"filter": f"{side}(year(datum.week_start) < 2024)"}], "mark": {"type": "text", "align": align, "dx": dx, "dy": 3, "color": HOT, "fontWeight": 600},
               "encoding": {"x": WEEK, "y": q("Availability of every week", **y), "text": {"field": "words"}}} for side, align, dx in (("", "left", 9), ("!", "right", -9)))]},
        {"mark": {"type": "point", "size": 120, "opacity": 0}, "encoding": {"x": WEEK, "y": q("Availability of every week", **y), "tooltip": [tip("week_start", "Week of", type="temporal", format="%d %b %Y"), q("Availability of every week", title="Availability", format=".1%")]}}])


def causes():
    names = ["Supplier was late", "Ordered too late or too little", "Shelf not refilled in time"]
    return chart(transform=calc(words=money("datum['Lost sales']")), mark={"type": "bar", "stroke": "#ffffff", "strokeWidth": 1}, encoding={
        "x": {**MONTHS, "scale": {"paddingInner": 0.25}}, "y": q("Lost sales", title=None, axis={"grid": True, "gridColor": GRID, "tickCount": 4, "labelExpr": "'£' + format(datum.value / 1000, ',.0f') + 'k'"}),
        "color": {"field": "cause", "type": "nominal", "scale": {"domain": names, "range": [HOT, DARK, "#b4c0c9"]}, "legend": {**legend(names), "columns": {"expr": "width < 350 ? 1 : 2"}, "labelFontSize": 11}}, "order": {"field": "cause_id", "type": "quantitative"},
        "tooltip": [tip("month_start", "Month", type="temporal", format="%b %Y"), tip("cause", "Reason"), tip("words", "Lost sales")]})


def queue():
    """The days until an order of today arrives, with and without stock. Day 0 is Monday 29 December 2025."""
    x = {"axis": {"title": None, "orient": "top", "offset": 12, "values": [0, 14, 28, 42, 56, 70, 84, 98], "grid": True, "gridColor": GRID, "labelExpr": "timeFormat(datetime(2025, 11, 29 + datum.value), '%e %b')", "labelFlush": True}, "scale": {"nice": False, "domainMin": 0}}
    y = {"field": "item", "type": "nominal", "sort": {"field": "n", "op": "min"}, "title": None, "scale": {"paddingInner": 0.52, "paddingOuter": 0.3}, "axis": None}
    tips = [tip("item", "Item"), tip("supplier", "Supplier"), tip("Days without stock", "Days without stock"), tip("Days to delivery", "Days until a new order arrives"), tip("Days to the open order", "Days until the next open order"), tip("cost", "Order"), tip("risk", "Sales at risk")]
    return chart(transform=[{"filter": "datum['Order value'] > 0"}, {"window": [{"op": "row_number", "as": "n"}], "sort": [{"field": "Place in the queue"}]}, {"filter": "datum.n <= 15"}] + calc(
        come="datum['Days to delivery']", gaps="split(datum['Times without stock'] || '', ' ')", cost=money("datum['Order value']"), risk=money("datum['Sales at risk']")) + calc(
        zero="0", note="datum['Days without stock'] > 0 ? datum['Days without stock'] + ' days, ' + datum.risk + ' at risk' : 'in time'"), layer=[
        {"mark": {"type": "bar", "color": "#b4c0c9", "height": {"band": 1}}, "encoding": {"y": y, "x": q("zero", **x), "x2": {"field": "come"}, "tooltip": tips}},
        {"transform": [{"filter": "datum['Days without stock'] > 0"}, {"flatten": ["gaps"], "as": ["gap"]}] + calc(a="toNumber(split(datum.gap, '-')[0])", b="toNumber(split(datum.gap, '-')[1])"), "mark": {"type": "bar", "color": HOT, "height": {"band": 1}}, "encoding": {"y": y, "x": q("a", **x), "x2": {"field": "b"}, "tooltip": tips}},
        {"mark": {"type": "point", "shape": "diamond", "filled": True, "size": 90, "color": INK, "opacity": 1}, "encoding": {"y": y, "x": q("come", **x), "tooltip": tips}},
        {"mark": {"type": "text", "align": "left", "dy": -16, "fontSize": 11.5, "limit": 330}, "encoding": {"y": y, "x": q("zero", **x), "text": {"field": "item"}}},
        {"mark": {"type": "text", "align": "right", "dx": 6, "dy": -16, "fontSize": 11}, "encoding": {"y": y, "x": {"value": {"expr": "width"}}, "text": {"field": "note"}, "color": when("datum['Days without stock'] > 0", HOT, MUTED)}}])


def months():
    y = {"field": "subcategory", "type": "nominal", "sort": {"field": "total", "op": "max", "order": "descending"}, "title": None}
    return {"data": {"name": "dataset"}, "transform": [{"joinaggregate": [{"op": "sum", "field": "Lost sales", "as": "total"}], "groupby": ["subcategory"]}], "spacing": 8, "resolve": {"scale": {"y": "shared"}}, "hconcat": [
        {"width": 460, "height": 495, "transform": [{"filter": "isValid(datum['Lost share'])"}] + calc(words="datum['Lost share'] >= 0.06 ? format(datum['Lost share'] * 100, '.0f') : ''"), "layer": [
            {"mark": {"type": "rect"}, "encoding": {"x": {**MONTHS, "scale": {"padding": 0.05}, "axis": {**MONTHS["axis"], "orient": "top", "labelExpr": "timeFormat(datum.value, '%b')"}}, "y": {**y, "scale": {"padding": 0.07}, "axis": {"labelColor": INK, "labelPadding": 8, "labelLimit": 150}},
                                                    "color": q("Lost share", legend=None, scale={"domain": [0, 0.05, 0.2], "range": ["#f6f7f8", "#f0cdbd", HOT], "clamp": True, "interpolate": "rgb"}),
                                                    "tooltip": [tip("subcategory", "Product group"), tip("month_start", "Month", type="temporal", format="%b %Y"), q("Lost share", title="Share lost", format=".1%"), q("Lost sales", title="Lost sales, £", format=",.0f")]}},
            {"mark": {"type": "text", "fontSize": 11}, "encoding": {"x": {k: v for k, v in MONTHS.items() if k != "axis"}, "y": y, "text": {"field": "words"}, "color": when("datum['Lost share'] > 0.12", "#ffffff", INK)}}]},
        {"width": 60, "height": 495, "transform": [{"aggregate": [{"op": "max", "field": "total", "as": "total"}], "groupby": ["subcategory"]}] + calc(words=money("datum.total")),
         "mark": {"type": "text", "align": "right", "dx": 28, "fontWeight": 600}, "encoding": {"y": {**y, "axis": None}, "text": {"field": "words"}}}]}


def places():
    x = {"field": "place", "type": "nominal", "sort": {"field": "Lost share", "order": "descending"}, "axis": {"title": None, "labelAngle": -40, "labelColor": INK, "labelFontSize": 11}, "scale": {"paddingInner": 0.3}}
    y = {**SHARE, "scale": {"zero": True}}
    return chart(transform=[{"filter": "isValid(datum['Lost share'])"}, {"joinaggregate": [{"op": "mean", "field": "Lost share", "as": "usual"}]}] + calc(words=money("datum['Lost sales']")), layer=[
        {"mark": {"type": "bar"}, "encoding": {"x": x, "y": q("Lost share", **y), "color": when("datum['Lost share'] > datum.usual * 1.15", HOT, BAR), "tooltip": [tip("place", "Place"), q("Lost share", title="Share lost", format=".1%"), tip("words", "Lost sales")]}},
        {"mark": {"type": "rule", "color": INK, "strokeDash": [3, 3]}, "encoding": {"y": q("usual", aggregate="mean", **y)}}])


def bands():
    names = ["Sells within 13 weeks", "13 to 26 weeks", "More than 26 weeks", "No longer sold"]
    return chart(transform=calc(words=money("datum['Stock by time to sell']")), mark={"type": "bar", "stroke": "#ffffff", "strokeWidth": 1}, encoding={
        "x": {**MONTHS, "scale": {"paddingInner": 0.22}}, "y": q("Stock by time to sell", title=None, axis={"grid": True, "gridColor": GRID, "tickCount": 4, "labelExpr": "'£' + format(datum.value / 1e6, '.0f') + 'm'"}),
        "color": {"field": "band", "type": "nominal", "scale": {"domain": names, "range": ["#c9d2d9", "#8fa1b0", DARK, HOT]}, "legend": legend(names)}, "order": {"field": "band_id", "type": "quantitative"},
        "tooltip": [tip("month_start", "Month", type="temporal", format="%b %Y"), tip("band", "Time to sell"), tip("words", "Stock")]})


def classes():
    x = {"field": "xyz", "type": "ordinal", "axis": {"orient": "top", "title": None, "labelAngle": 0, "labelColor": INK, "labelExpr": "{'X': 'X, easy to forecast', 'Y': 'Y', 'Z': 'Z, hard to forecast'}[datum.value]"}, "scale": {"padding": 0.025}}
    y = {"field": "abc", "type": "ordinal", "axis": {"title": None, "labelColor": INK, "labelPadding": 8, "labelExpr": "{'A': 'A, 70% of profit', 'B': 'B, next 20%', 'C': 'C, last 10%'}[datum.value]"}, "scale": {"padding": 0.04}}
    pale = when("datum.share > 0.22", "#ffffff", INK)
    return chart(transform=[{"filter": "datum['Stock now'] > 0"}] + calc(share="(isValid(datum['Slow stock']) ? datum['Slow stock'] : 0) / datum['Stock now']") + calc(big=money("datum['Stock now']"), small="format(datum.share, '.0%') + ' slow, ' + datum.Items + ' items'"), layer=[
        {"mark": "rect", "encoding": {"x": x, "y": y, "color": q("share", legend=None, scale={"domain": [0, 0.4], "range": ["#f1f4f6", "#3d4f5f"], "clamp": True}), "tooltip": [tip("abc", "Profit class"), tip("xyz", "Forecast class"), tip("big", "Stock"), tip("small", "Of which")]}},
        {"mark": {"type": "text", "dy": -9, "fontSize": 17, "fontWeight": 600}, "encoding": {"x": x, "y": y, "text": {"field": "big"}, "color": pale}},
        {"mark": {"type": "text", "dy": 11, "fontSize": 11.5}, "encoding": {"x": x, "y": y, "text": {"field": "small"}, "color": pale}}])


def deliveries():
    y = {"field": "supplier", "type": "nominal", "sort": {"field": "n", "op": "min"}, "title": None, "axis": {"labelColor": INK, "labelPadding": 8, "labelLimit": 170}}
    x = {"title": None, "scale": {"zero": True, "nice": False}, "axis": {"grid": True, "gridColor": GRID, "tickCount": 6, "orient": "top", "labelExpr": "datum.value + ' days'"}}
    late = "datum['Usual delivery'] > datum['Average promised days'] * 1.1 + 1"
    tips = [tip("supplier", "Supplier"), tip("origin", "From"), q("Average promised days", title="Promised, days", format=".0f"), q("Usual delivery", title="Usual, days", format=".0f"), q("Slow delivery", title="1 in 10 takes longer than", format=".0f"), q("On time", title="On time", format=".0%"), tip("words", "Lost sales")]
    return {**chart(transform=[{"filter": "datum['Lost to late suppliers'] > 0 && isValid(datum['Usual delivery'])"}, {"window": [{"op": "row_number", "as": "n"}], "sort": [{"field": "Lost to late suppliers", "order": "descending"}]}, {"filter": "datum.n <= 20"}] + calc(words=money("datum['Lost to late suppliers']")), layer=[
        {"mark": {"type": "bar", "height": 9, "color": "#d5dce1"}, "encoding": {"y": y, "x": q("Fast delivery", **x), "x2": {"field": "Slow delivery"}, "tooltip": tips}},
        {"mark": {"type": "tick", "color": INK, "thickness": 2.5, "height": 18}, "encoding": {"y": y, "x": q("Average promised days", **x), "tooltip": tips}},
        {"mark": {"type": "point", "filled": True, "size": 80, "opacity": 1}, "encoding": {"y": y, "x": q("Usual delivery", **x), "color": when(late, HOT, "#5b7488"), "tooltip": tips}},
        {"mark": {"type": "text", "align": "left", "dx": 10, "fontWeight": 600}, "encoding": {"y": y, "x": {"value": {"expr": "width"}}, "text": {"field": "words"}}}]), "padding": {"right": 6, "left": 0, "top": 0, "bottom": 0}}


def late():
    y = q("Days late when nearly all arrived", title=None, axis={"grid": True, "gridColor": GRID, "tickCount": 4, "labelExpr": "datum.value + ' days'"})
    names = ["East Asia", "European Union", "United Kingdom"]
    colours = {"field": "origin", "type": "nominal", "scale": {"domain": names, "range": [HOT, DARK, BAR]}, "legend": {**legend(names), "symbolType": "stroke", "symbolStrokeWidth": 3}}
    return chart(transform=[{"filter": "isValid(datum['Days late when nearly all arrived'])"}], layer=[
        {"mark": {"type": "line", "strokeWidth": 2}, "encoding": {"x": {**MONTHS, "scale": {"padding": 0.2}}, "y": y, "color": colours}},
        {"mark": {"type": "point", "filled": True, "size": 36, "opacity": 1}, "encoding": {"x": MONTHS, "y": y, "color": colours, "tooltip": [tip("month_start", "Ordered in", type="temporal", format="%b %Y"), tip("origin", "From"), q("Days late when nearly all arrived", title="Days late", format=".1f")]}}])


def forecast():
    names = ["Demand", "Forecast", "Eight-week average"]
    y = {"title": None, "scale": {"zero": True}, "axis": {"grid": True, "gridColor": GRID, "tickCount": 4, "format": ",.0f"}}
    colours = {"type": "nominal", "scale": {"domain": names, "range": ["#ccd5db", INK, HOT]}, "legend": {**legend(names)}}
    tips = [tip("week_start", "Week of", type="temporal", format="%d %b %Y"), q("Wanted", title="Demand", format=",.0f"), q("Forecast units", title="Forecast", format=",.0f"), q("Eight-week average units", title="Eight-week average", format=",.0f")]
    return chart(transform=[{"filter": "isValid(datum.Wanted)"}] + calc(a="'Demand'", b="'Forecast'", c="'Eight-week average'"), layer=[
        {"mark": {"type": "area", "interpolate": "monotone"}, "encoding": {"x": WEEK, "y": q("Wanted", **y), "color": {"field": "a", **colours}}},
        {"mark": {"type": "line", "strokeWidth": 1.5, "strokeDash": [4, 3], "interpolate": "monotone"}, "encoding": {"x": WEEK, "y": q("Eight-week average units", **y), "color": {"field": "c", **colours}}},
        {"mark": {"type": "line", "strokeWidth": 2, "interpolate": "monotone"}, "encoding": {"x": WEEK, "y": q("Forecast units", **y), "color": {"field": "b", **colours}}},
        {"mark": {"type": "bar", "opacity": 0, "width": 12}, "encoding": {"x": WEEK, "y": q("Wanted", **y), "tooltip": tips}}])


def errors():
    y = {"field": "subcategory", "type": "nominal", "sort": {"field": "Forecast error", "order": "ascending"}, "title": None, "axis": {"labelColor": INK, "labelPadding": 8, "labelLimit": 160}}
    x = {"title": None, "scale": {"zero": True}, "axis": {"format": ".0%", "grid": True, "gridColor": GRID, "tickCount": 5, "orient": "top"}}
    tips = [tip("subcategory", "Product group"), q("Forecast error", format=".1%"), q("Eight-week average error", format=".1%")]
    return chart(transform=[{"filter": "isValid(datum['Forecast error'])"}], layer=[
        {"mark": {"type": "rule", "color": "#c5ced5", "strokeWidth": 3}, "encoding": {"y": y, "x": q("Forecast error", **x), "x2": {"field": "Eight-week average error"}, "tooltip": tips}},
        {"mark": {"type": "point", "filled": True, "size": 90, "color": BAR, "opacity": 1}, "encoding": {"y": y, "x": q("Eight-week average error", **x), "tooltip": tips}},
        {"mark": {"type": "point", "filled": True, "size": 110, "color": INK, "opacity": 1}, "encoding": {"y": y, "x": q("Forecast error", **x), "tooltip": tips}},
        {"transform": calc(words="format(datum['Forecast error'], '.0%')"), "mark": {"type": "text", "align": "right", "dx": -10}, "encoding": {"y": y, "x": q("Forecast error", **x), "text": {"field": "words"}}}])


def frontier():
    x = {"title": "Average stock at cost", "scale": {"zero": False, "nice": True}, "axis": {"grid": True, "gridColor": GRID, "tickCount": 5, "titleAnchor": "end", "labelExpr": "'£' + format(datum.value / 1e6, datum.value < 3e6 ? '.1f' : '.0f') + 'm'"}}
    y = {"title": None, "scale": {"zero": False, "nice": True}, "axis": {"grid": True, "gridColor": GRID, "tickCount": 5, "format": ".0%"}}
    colours = {"field": "rule", "type": "nominal", "legend": None, "scale": {"domain": ["Today", "Proposed"], "range": [BAR, INK]}}
    s, a = q("Replay stock", **x), q("Replay availability", **y)
    picked = [{"filter": "datum['Is the picked setting'] == 1"}]
    tips = [tip("name", "Rule"), q("Replay availability", title="Demand sold", format=".1%"), tip("held", "Average stock"), tip("gone", "Lost sales")]
    return chart(transform=calc(name="datum.rule == 'Today' ? 'Current rule' : 'Proposed rule'", held=money("datum['Replay stock']"), gone=money("datum['Replay lost sales']")) + [
        {"window": [{"op": "row_number", "as": "last"}], "groupby": ["rule"], "sort": [{"field": "setting", "order": "descending"}]}], layer=[
        {"mark": {"type": "line", "strokeWidth": 2}, "encoding": {"x": s, "y": a, "color": colours, "order": {"field": "setting", "type": "quantitative"}}},
        {"mark": {"type": "point", "filled": True, "size": 60, "opacity": 1}, "encoding": {"x": s, "y": a, "color": colours, "tooltip": tips}},
        {"transform": picked, "mark": {"type": "point", "filled": True, "size": 230, "opacity": 1}, "encoding": {"x": s, "y": a, "color": colours, "tooltip": tips}},
        {"transform": picked + calc(words="[format(datum['Replay availability'], '.1%') + ' sold', datum.held + ' of stock']"), "mark": {"type": "text", "align": "left", "dx": 14, "dy": 12, "baseline": "top", "lineHeight": 15}, "encoding": {"x": s, "y": a, "text": {"field": "words"}}},
        {"transform": [{"filter": "datum.last == 1"}], "mark": {"type": "text", "align": "right", "dy": -14, "fontWeight": 600, "fontSize": 13}, "encoding": {"x": s, "y": a, "text": {"field": "name"}, "color": {"value": INK}}}])


def rules():
    names = ["Current rule", "Proposed rule"]
    y = {**SHARE, "scale": {"zero": False}}
    colours = {"type": "nominal", "scale": {"domain": names, "range": [BAR, INK]}, "legend": {**legend(names), "symbolType": "stroke", "symbolStrokeWidth": 3}}
    old, new = "Current: availability by week", "Proposed: availability by week"
    return chart(transform=[{"filter": f"isValid(datum['{old}'])"}] + calc(a="'Current rule'", b="'Proposed rule'"), layer=[
        {"mark": {"type": "area", "color": "#e4e9ed", "interpolate": "monotone"}, "encoding": {"x": WEEK, "y": q(old, **y), "y2": {"field": new}}},
        {"mark": {"type": "line", "strokeWidth": 2, "interpolate": "monotone"}, "encoding": {"x": WEEK, "y": q(old, **y), "color": {"field": "a", **colours}}},
        {"mark": {"type": "line", "strokeWidth": 2, "interpolate": "monotone"}, "encoding": {"x": WEEK, "y": q(new, **y), "color": {"field": "b", **colours}}},
        {"mark": {"type": "point", "size": 150, "opacity": 0}, "encoding": {"x": WEEK, "y": q(new, **y), "tooltip": [tip("week_start", "Week of", type="temporal", format="%d %b %Y"), q(old, title="Current rule", format=".1%"), q(new, title="Proposed rule", format=".1%")]}}])


def story(small=False):
    """Stock and sales of one item before and after today."""
    x = {"field": "week_start", "type": "temporal", "title": None, "scale": {"domain": [{"year": 2025, "month": 7, "date": 1}, {"year": 2026, "month": 5, "date": 18}]}, "axis": {"format": "%b", "tickCount": {"interval": "month", "step": 1}, "labelFlush": True}}
    axis = {"grid": True, "gridColor": GRID, "tickCount": 3 if small else 4, "format": ",.0f"}
    today = {"data": {"values": [{"week_start": "2025-12-29T00:00:00"}]}, "mark": {"type": "rule", "color": INK, "strokeDash": [3, 3]}, "encoding": {"x": x}}
    text = {"data": {"values": [{"week_start": "2025-12-29T00:00:00"}]}, "mark": {"type": "text", "align": "left", "baseline": "top", "dx": 5, "fontSize": 11, "color": MUTED, "text": "Today"}, "encoding": {"x": x, "y": {"value": 0}}}
    ordered = "isValid(datum['Stock with the order']) && datum.adds > 0.5"
    y = {"title": None, "scale": {"zero": True}, "axis": axis}
    names = ["Stock", "With the new order", "Without it"]
    colours = {"type": "nominal", "scale": {"domain": names, "range": ["#b4c0c9", INK, HOT]}, "legend": {**legend(names), "labelFontSize": 11 if small else 12}}
    top = {"width": 340 if small else 690, "height": 172 if small else 285, "layer": [
        {"transform": [{"filter": "isValid(datum['Stock at the end of the week'])"}] + calc(a="'Stock'"), "mark": {"type": "area", "interpolate": "step-after"}, "encoding": {"x": x, "y": q("Stock at the end of the week", **y), "color": {"field": "a", **colours}, "tooltip": [tip("week_start", "Week of", type="temporal", format="%d %b %Y"), q("Stock at the end of the week", title="Stock", format=",.0f")]}},
        {"transform": [{"filter": ordered}] + calc(a="'With the new order'"), "mark": {"type": "line", "strokeWidth": 2}, "encoding": {"x": x, "y": q("Stock with the order", **y), "color": {"field": "a", **colours}}},
        {"transform": [{"filter": "isValid(datum['Stock without an order'])"}] + calc(a="'Without it'"), "mark": {"type": "line", "strokeWidth": 2}, "encoding": {"x": x, "y": q("Stock without an order", **y), "color": {"field": "a", **colours}}},
        {"transform": [{"filter": "datum['Delivered to the warehouse'] > 0"}], "mark": {"type": "point", "shape": "triangle-down", "filled": True, "size": 60, "color": DARK, "opacity": 1, "yOffset": -6}, "encoding": {
            "x": x, "y": q("Stock at the end of the week", **y), "tooltip": [tip("week_start", "Week of", type="temporal", format="%d %b %Y"), q("Delivered to the warehouse", title="Delivered", format=",.0f")]}}, today, text]}
    recent = [{"filter": "time(datum.week_start) >= time(datetime(2025, 5, 28))"}, {"calculate": "datum['Stock with the order'] - datum['Stock without an order']", "as": "more"}, {"joinaggregate": [{"op": "max", "field": "more", "as": "adds"}]}]
    if small:
        return {"data": {"name": "dataset"}, "transform": recent, **top}
    low = {"width": 690, "height": 135, "title": {"text": "Sales a week, and the forecast with the range that about 9 of 10 weeks fall in", "anchor": "start", "fontSize": 12, "fontWeight": 600, "color": INK, "offset": 8}, "layer": [
        {"transform": [{"filter": "isValid(datum['Expected sales'])"}], "mark": {"type": "area", "color": "#e1e7eb", "interpolate": "monotone"}, "encoding": {"x": x, "y": q("Low sales", **y), "y2": {"field": "High sales"}}},
        {"transform": [{"filter": "datum['Sold in the week'] > 0 || isValid(datum['Stock at the end of the week'])"}], "mark": {"type": "bar", "color": BAR, "width": 11, "xOffset": 7}, "encoding": {"x": x, "y": q("Sold in the week", **y), "tooltip": [tip("week_start", "Week of", type="temporal", format="%d %b %Y"), q("Sold in the week", title="Sold", format=",.0f")]}},
        {"transform": [{"filter": "isValid(datum['Expected sales'])"}], "mark": {"type": "line", "color": INK, "strokeWidth": 2, "interpolate": "monotone"}, "encoding": {"x": x, "y": q("Expected sales", **y)}}, today]}
    return {"data": {"name": "dataset"}, "transform": recent, "vconcat": [top, low], "spacing": 22, "resolve": {"scale": {"color": "independent"}}}


def steps():
    """From expected sales and safety stock to the reorder point, less what is there, to the order."""
    y = {"field": "step", "type": "nominal", "sort": {"field": "step_sort", "op": "min"}, "title": None, "axis": {"labelColor": INK, "labelPadding": 8, "labelLimit": 160}, "scale": {"paddingInner": 0.3}}
    x = {"axis": None, "scale": {"nice": False}}
    whole = "datum.step_sort == 4 || datum.step_sort == 7"
    return chart(transform=[{"filter": "isValid(datum['Step units'])"}] + calc(v="datum['Step units']", whole=whole, move=f"{whole} ? 0 : datum['Step units']") + [{"window": [{"op": "sum", "field": "move", "as": "run"}], "sort": [{"field": "step_sort"}]}] + calc(
        a="datum.whole ? datum.v : datum.run", b="datum.whole ? 0 : datum.run - datum.move") + calc(high="max(datum.a, datum.b)", kind="datum.step_sort == 7 ? 'order' : datum.whole ? 'whole' : 'step'", words="(datum.v < 0 ? '−' : datum.whole ? '' : '+') + format(abs(datum.v), ',.0f')") + [
        {"joinaggregate": [{"op": "max", "field": "high", "as": "most"}]}], layer=[
        {"mark": {"type": "bar"}, "encoding": {"y": y, "x": q("a", **x), "x2": {"field": "b"}, "color": {"field": "kind", "type": "nominal", "legend": None, "scale": {"domain": ["whole", "step", "order"], "range": [DARK, "#b4c0c9", INK]}}}},
        {"mark": {"type": "text", "align": "left", "dx": 6}, "encoding": {"y": y, "x": q("high", **x), "text": {"field": "words"}, "color": {"value": INK}}}])
