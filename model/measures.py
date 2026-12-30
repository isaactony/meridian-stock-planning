"""Every measure of the model: name -> (folder, format, DAX).

A year has 52 weeks here, so the year before is always 364 days back and compares the same weekdays.
Lost sales are an estimate: what a shelf would have sold on the days on which it was empty.
"""
POUNDS, PCT, INT, ONE = "£#,0;-£#,0;£0", "0.0%", "#,0", "#,0.0"
HOT, INK, BAR, DARK = "%23c2410c", "%231b2733", "%238fa1b0", "%233d4f5f"
TARGET = "0.97"
M = {}


def add(folder, name, dax, fmt=None, image=False):
    M[name] = {"folder": folder, "format": fmt, "dax": dax.strip("\n"), "image": image}


def gbp(v):
    """Money as text: £2.84m, £673k or £85."""
    return f'IF ( ABS ( {v} ) >= 999500, FORMAT ( {v} / 1000000, "£0.00" ) & "m", IF ( ABS ( {v} ) >= 1000, FORMAT ( {v} / 1000, "£#,0" ) & "k", FORMAT ( {v}, "£#,0" ) ) )'


def pct(v, digits=1):
    return f'FORMAT ( {v}, "0.{"0" * digits}%" )' if digits else f'FORMAT ( {v}, "0%" )'


EARLIER_YEAR = "REMOVEFILTERS ( 'Date' ), TREATAS ( SELECTCOLUMNS ( VALUES ( 'Date'[date] ), \"d\", 'Date'[date] - 364 ), 'Date'[date] )"

# ---- sales, lost sales and availability
add("Availability", "Units sold", "SUM ( 'Stock'[sold] )", INT)
add("Availability", "Units lost", "SUM ( 'Stock'[lost] )", INT)
add("Availability", "Sales", "SUM ( 'Stock'[sales_value] )", POUNDS)
add("Availability", "Cost of sales", "SUM ( 'Stock'[cost_value] )", POUNDS)
add("Availability", "Lost sales", "SUM ( 'Stock'[lost_value] )", POUNDS)
add("Availability", "Lost profit", "SUM ( 'Stock'[lost_margin] )", POUNDS)
add("Availability", "Availability", "DIVIDE ( [Units sold], [Units sold] + [Units lost] )", PCT)
add("Availability", "Availability target", TARGET, PCT)
add("Availability", "Lost share", "DIVIDE ( [Units lost], [Units sold] + [Units lost] )", PCT)
add("Availability", "Shelves filled", "1 - DIVIDE ( SUM ( 'Stock'[empty] ), SUM ( 'Stock'[listed] ) )", PCT)
add("Availability", "Availability of every week", "CALCULATE ( [Availability], ALLEXCEPT ( 'Date', 'Date'[week_start] ), 'Date'[past] = 1 )", PCT)
for name in ("Availability", "Lost sales", "Sales", "Stock value", "Weeks of cover"):
    add("Year before", f"{name} a year before", f"CALCULATE ( [{name}], {EARLIER_YEAR} )", PCT if name == "Availability" else ONE if name == "Weeks of cover" else POUNDS)
add("Availability", "Largest cause", """
VAR causeList = FILTER ( ADDCOLUMNS ( ALL ( 'Cause'[cause] ), "@lost", CALCULATE ( [Lost sales] ) ), [@lost] > 0 )
RETURN MAXX ( TOPN ( 1, causeList, [@lost], DESC ), 'Cause'[cause] )""")
add("Availability", "Lost to late suppliers", "CALCULATE ( [Lost sales], 'Cause'[cause_id] = 1 )", POUNDS)

# ---- stock
add("Stock", "Last day", "CALCULATE ( MAX ( 'Date'[date] ), 'Date'[past] = 1 )", "dd mmm yyyy")
add("Stock", "Stock value", "VAR lastDay = [Last day] RETURN CALCULATE ( SUM ( 'Stock'[stock_value] ), REMOVEFILTERS ( 'Date' ), 'Date'[date] = lastDay )", POUNDS)
add("Stock", "Average stock value", "DIVIDE ( SUM ( 'Stock'[stock_value] ), CALCULATE ( COUNTROWS ( 'Date' ), 'Date'[past] = 1 ) )", POUNDS)
add("Stock", "Weeks of cover", "DIVIDE ( [Average stock value], DIVIDE ( [Cost of sales], CALCULATE ( COUNTROWS ( 'Date' ), 'Date'[past] = 1 ) / 7 ) )", ONE)
add("Stock", "Stock by time to sell", "VAR lastEnd = CALCULATE ( MAX ( 'Health'[month_end] ), REMOVEFILTERS ( 'Band' ), REMOVEFILTERS ( 'Product' ) ) RETURN CALCULATE ( SUM ( 'Health'[band_value] ), 'Health'[month_end] = lastEnd )", POUNDS)
LATEST = "VAR lastEnd = CALCULATE ( MAX ( 'Health'[month_end] ), REMOVEFILTERS () )\n"
add("Stock", "Stock now", LATEST + "RETURN CALCULATE ( SUM ( 'Health'[band_value] ), REMOVEFILTERS ( 'Date' ), 'Health'[month_end] = lastEnd )", POUNDS)
add("Stock", "Slow stock", "CALCULATE ( [Stock now], REMOVEFILTERS ( 'Band' ), 'Band'[band_id] > 1 )", POUNDS)
add("Stock", "Stock no longer sold", "CALCULATE ( [Stock now], REMOVEFILTERS ( 'Band' ), 'Band'[band_id] = 4 )", POUNDS)
add("Stock", "Slow stock units", LATEST + "RETURN CALCULATE ( SUM ( 'Health'[band_units] ), REMOVEFILTERS ( 'Date' ), 'Health'[month_end] = lastEnd, 'Band'[band_id] > 1 )", INT)
add("Stock", "What to do with it", """
IF (
    ISINSCOPE ( 'Product'[item] ),
    IF (
        SELECTEDVALUE ( 'Product'[sold_now] ) = 0, "Clear it",
        IF ( SUM ( 'Proposal'[on_order] ) > 0, "Cancel what is on order", "Stop buying" )
    )
)""")
add("Stock", "Weeks to sell", "DIVIDE ( SUMX ( 'Proposal', 'Proposal'[warehouse] + 'Proposal'[in_shops] ), SUM ( 'Proposal'[weekly_forecast] ) )", ONE)

add("Stock", "Items", "COUNTROWS ( 'Product' )", INT)

# ---- orders to place this week
add("Orders", "Orders to place", "SUM ( 'Proposal'[to_order] )", INT)
add("Orders", "Order value", "SUM ( 'Proposal'[propose_value] )", POUNDS)
add("Orders", "Proposed units", "SUM ( 'Proposal'[propose] )", INT)
add("Orders", "Items that run out first", "CALCULATE ( COUNTROWS ( 'Proposal' ), KEEPFILTERS ( 'Proposal'[days_empty] > 0 ) )", INT)
add("Orders", "Sales at risk", "CALCULATE ( SUM ( 'Proposal'[at_risk] ), KEEPFILTERS ( 'Proposal'[to_order] = 1 ) )", POUNDS)
add("Orders", "Current rule orders", "CALCULATE ( COUNTROWS ( 'Proposal' ), KEEPFILTERS ( 'Proposal'[todays_order] > 0 ) )", INT)
add("Orders", "Current rule value", "SUM ( 'Proposal'[todays_value] )", POUNDS)
add("Orders", "Ordered by both", "CALCULATE ( COUNTROWS ( 'Proposal' ), KEEPFILTERS ( 'Proposal'[todays_order] > 0 ), KEEPFILTERS ( 'Proposal'[to_order] = 1 ) )", INT)
FIRST = "DATE ( 2025, 12, 29 )"
for name, dax in {"Days of stock left": f"INT ( SELECTEDVALUE ( 'Proposal'[runs_out_on] ) - {FIRST} )", "Days to delivery": "SELECTEDVALUE ( 'Proposal'[lead_days] )", "Days without stock": "SELECTEDVALUE ( 'Proposal'[days_empty] )",
                  "Days to the open order": f"INT ( SELECTEDVALUE ( 'Proposal'[next_delivery] ) - {FIRST} )", "Place in the queue": "SELECTEDVALUE ( 'Proposal'[urgency] )"}.items():
    add("Orders", name, dax if dax.startswith("SELECTED") else f"IF ( NOT ISBLANK ( {dax[dax.index('SELECTED'):dax.index(' )') + 2]} ), {dax} )", INT)
add("Orders", "Colour of days without stock", 'IF ( [Days without stock] > 0, "#c2410c", "#1b2733" )')
add("Orders", "Step units", """
VAR stepNo = SELECTEDVALUE ( 'Step'[step_sort] )
VAR reorder = SUM ( 'Proposal'[reorder_point] )
VAR have = SUMX ( 'Proposal', 'Proposal'[warehouse] + 'Proposal'[in_shops] + 'Proposal'[on_order] )
VAR orderUnits = SUM ( 'Proposal'[propose] )
RETURN
    SWITCH (
        stepNo,
        1, SUM ( 'Proposal'[until_delivery] ),
        2, SUM ( 'Proposal'[safety] ),
        3, SUM ( 'Proposal'[shelf_stock] ),
        4, reorder,
        5, - have,
        6, IF ( orderUnits > 0, orderUnits - ( reorder - have ) ),
        7, orderUnits
    )""", INT)

# ---- suppliers
add("Suppliers", "Order lines", "COUNTROWS ( 'Orders' )", INT)
add("Suppliers", "On time", "DIVIDE ( SUM ( 'Orders'[on_time] ), SUM ( 'Orders'[arrived] ) )", "0%")
add("Suppliers", "In full", "DIVIDE ( SUM ( 'Orders'[in_full] ), SUM ( 'Orders'[arrived] ) )", "0%")
add("Suppliers", "On time and in full", "DIVIDE ( SUM ( 'Orders'[otif] ), SUM ( 'Orders'[arrived] ) )", "0%")
add("Suppliers", "Average days late", "CALCULATE ( AVERAGE ( 'Orders'[days_late] ), 'Orders'[arrived] = 1 )", ONE)
add("Suppliers", "Days late when nearly all arrived", "IF ( DIVIDE ( SUM ( 'Orders'[arrived] ), COUNTROWS ( 'Orders' ) ) >= 0.9, [Average days late] )", ONE)
add("Suppliers", "Average promised days", "CALCULATE ( AVERAGE ( 'Orders'[promised_days] ), 'Orders'[arrived] = 1 )", INT)
add("Suppliers", "Fast delivery", "PERCENTILEX.INC ( FILTER ( 'Orders', 'Orders'[arrived] = 1 ), 'Orders'[real_days], 0.1 )", INT)
add("Suppliers", "Usual delivery", "PERCENTILEX.INC ( FILTER ( 'Orders', 'Orders'[arrived] = 1 ), 'Orders'[real_days], 0.5 )", INT)
add("Suppliers", "Slow delivery", "PERCENTILEX.INC ( FILTER ( 'Orders', 'Orders'[arrived] = 1 ), 'Orders'[real_days], 0.9 )", INT)
add("Suppliers", "Bought", "SUM ( 'Orders'[order_value] )", POUNDS)
add("Suppliers", "Overdue value", "CALCULATE ( SUM ( 'Orders'[order_value] ), 'Orders'[overdue] = 1, REMOVEFILTERS ( 'Date' ) )", POUNDS)
add("Suppliers", "Overdue lines", "CALCULATE ( COUNTROWS ( 'Orders' ), 'Orders'[overdue] = 1, REMOVEFILTERS ( 'Date' ) )", INT)
add("Suppliers", "Longest overdue days", "CALCULATE ( MAX ( 'Orders'[days_late] ), 'Orders'[overdue] = 1, REMOVEFILTERS ( 'Date' ) )", INT)
add("Suppliers", "Lost sales by late suppliers rank", "IF ( [Lost to late suppliers] > 0, RANKX ( ALLSELECTED ( 'Supplier'[supplier] ), [Lost to late suppliers] ) )", INT)

# ---- forecast
add("Forecast", "Wanted", "SUM ( 'Forecast'[wanted] )", INT)
add("Forecast", "Forecast units", "SUM ( 'Forecast'[forecast] )", INT)
add("Forecast", "Eight-week average units", "SUM ( 'Forecast'[simple] )", INT)
add("Forecast", "Forecast error", "DIVIDE ( SUM ( 'Forecast'[error] ), [Wanted] )", PCT)
add("Forecast", "Eight-week average error", "DIVIDE ( SUM ( 'Forecast'[simple_error] ), [Wanted] )", PCT)
add("Forecast", "Forecast bias", "DIVIDE ( [Forecast units], [Wanted] ) - 1", "+0.0%;-0.0%;0.0%")
add("Forecast", "Units off", "SUM ( 'Forecast'[error] )", INT)

# ---- the replay of 2025 under two rules
for tag, rule in (("Current", "Today"), ("Proposed", "Proposed")):
    level = "'Replay total'[chosen] = 1" if tag == "Current" else "'Replay total'[setting] = pickedLevel"
    pick = "" if tag == "Current" else "VAR pickedLevel = SELECTEDVALUE ( 'Level'[setting], 0.97 )\nRETURN "
    for name, column, fmt in (("lost sales", "r_lost_value", POUNDS), ("lost profit", "r_lost_margin", POUNDS), ("stock", "r_stock_value", POUNDS), ("order lines", "r_lines", INT), ("units sold", "r_sold", INT), ("units wanted", "r_wanted", INT)):
        add("Replay", f"{tag}: {name}", f"{pick}CALCULATE ( SUM ( 'Replay total'[{column}] ), 'Replay total'[rule] = \"{rule}\", {level} )", fmt)
    add("Replay", f"{tag}: availability", f"DIVIDE ( [{tag}: units sold], [{tag}: units wanted] )", PCT)
    add("Replay", f"{tag}: availability by week", f"DIVIDE ( CALCULATE ( SUM ( 'Replay'[w_sold] ), 'Replay'[rule] = \"{rule}\" ), CALCULATE ( SUM ( 'Replay'[w_wanted] ), 'Replay'[rule] = \"{rule}\" ) )", PCT)
    add("Replay", f"{tag}: stock by week", f"CALCULATE ( SUM ( 'Replay'[w_stock_value] ), 'Replay'[rule] = \"{rule}\" )", POUNDS)
add("Replay", "Less lost sales", "[Current: lost sales] - [Proposed: lost sales]", POUNDS)
add("Replay", "Less stock", "[Current: stock] - [Proposed: stock]", POUNDS)
add("Replay", "Replay availability", "DIVIDE ( SUM ( 'Replay total'[r_sold] ), SUM ( 'Replay total'[r_wanted] ) )", PCT)
add("Replay", "Replay stock", "SUM ( 'Replay total'[r_stock_value] )", POUNDS)
add("Replay", "Replay lost sales", "SUM ( 'Replay total'[r_lost_value] )", POUNDS)
add("Replay", "Is the picked setting", "IF ( IF ( MAX ( 'Replay total'[rule] ) = \"Today\", MAX ( 'Replay total'[chosen] ) = 1, MAX ( 'Replay total'[setting] ) = SELECTEDVALUE ( 'Level'[setting], 0.97 ) ), 1, 0 )", INT)
add("Replay", "Stock the current rule needs", """
VAR goal = [Proposed: availability]
VAR settings = ADDCOLUMNS ( SUMMARIZE ( FILTER ( ALL ( 'Replay total' ), 'Replay total'[rule] = "Today" ), 'Replay total'[setting] ), "@share", CALCULATE ( [Replay availability], 'Replay total'[rule] = "Today" ), "@stock", CALCULATE ( [Replay stock], 'Replay total'[rule] = "Today" ) )
VAR below = TOPN ( 1, FILTER ( settings, [@share] <= goal ), [@share], DESC )
VAR above = TOPN ( 1, FILTER ( settings, [@share] > goal ), [@share], ASC )
VAR part = DIVIDE ( goal - MAXX ( below, [@share] ), MAXX ( above, [@share] ) - MAXX ( below, [@share] ) )
RETURN IF ( NOT ISEMPTY ( below ) && NOT ISEMPTY ( above ), MAXX ( below, [@stock] ) + part * ( MAXX ( above, [@stock] ) - MAXX ( below, [@stock] ) ) )""", POUNDS)

# ---- one item
add("Item", "Stock at the end of the week", "CALCULATE ( SUM ( 'Stock'[stock] ), 'Date'[weekday_sort] = 7 )", INT)
add("Item", "Sold in the week", "SUM ( 'Stock'[sold] )", INT)
add("Item", "Delivered to the warehouse", "CALCULATE ( SUM ( 'Stock'[received] ), 'Place'[place_id] = 16 )", INT)
for name, column in (("Expected sales", "expected"), ("Low sales", "low"), ("High sales", "high"), ("Stock without an order", "stock_without"), ("Stock with the order", "stock_with")):
    add("Item", name, f"SUM ( 'Outlook'[{column}] )", INT)
add("Item", "Recent week", "IF ( MAX ( 'Date'[date] ) >= DATE ( 2025, 6, 30 ), 1, 0 )", INT)
add("Item", "On the shelf", "SUM ( 'Position'[on_shelf] )", INT)
add("Item", "Should be there", "SUM ( 'Position'[should_have] )", INT)
add("Item", "On its way", "SUM ( 'Position'[on_the_road] )", INT)
add("Item", "Sells a week", "SUM ( 'Position'[a_week] )", ONE)
add("Item", "Shelves", "SUM ( 'Position'[one] )", INT)
add("Item", "Empty or low shelves", "CALCULATE ( [Shelves], KEEPFILTERS ( 'State'[state_id] <= 2 ) )", INT)
add("Item", "Colour of state", "SWITCH ( SELECTEDVALUE ( 'Position'[state_id] ), 1, \"#c2410c\", 2, \"#c2410c\", 4, \"#5b7f9e\", 5, \"#5d6b78\", \"#1b2733\" )")

# ---- pictures in tables
URI = "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='{w}' height='24' viewBox='0 0 {w} 24'>"


def number(v):
    return f'FORMAT ( {v}, "0.0", "en-US" )'


add("Pictures", "Availability line", f"""
VAR monthly = FILTER ( ADDCOLUMNS ( SUMMARIZE ( FILTER ( ALL ( 'Date' ), 'Date'[past] = 1 ), 'Date'[month_sort], 'Date'[month_start] ), "@v", CALCULATE ( [Availability], ALLEXCEPT ( 'Date', 'Date'[month_sort] ) ) ), NOT ISBLANK ( [@v] ) )
VAR numbered = ADDCOLUMNS ( monthly, "@x", 4 + 142 * DIVIDE ( RANKX ( monthly, 'Date'[month_sort],, ASC ) - 1, COUNTROWS ( monthly ) - 1 ), "@y", 22 - 20 * MIN ( 1, MAX ( 0, DIVIDE ( [@v] - 0.86, 0.14 ) ) ) )
VAR pathText = CONCATENATEX ( numbered, {number("[@x]")} & "," & {number("[@y]")}, " ", 'Date'[month_sort], ASC )
VAR lastPoint = TOPN ( 1, numbered, 'Date'[month_sort], DESC )
VAR goalLine = 22 - 20 * ( {TARGET} - 0.86 ) / 0.14
RETURN
    IF (
        COUNTROWS ( monthly ) > 1,
        "{URI.format(w=150)}<line x1='0' x2='150' y1='" & {number("goalLine")} & "' y2='" & {number("goalLine")} & "' stroke='%23c5ced5' stroke-dasharray='2 2'/><polyline fill='none' stroke='{DARK}' stroke-width='1.5' points='" & pathText & "'/><circle r='2.6' cx='" & {number("MAXX ( lastPoint, [@x] )")} & "' cy='" & {number("MAXX ( lastPoint, [@y] )")} & "' fill='" & IF ( MAXX ( lastPoint, [@v] ) < 0.95, "{HOT}", "{DARK}" ) & "'/></svg>"
    )""", image=True)


def bar(name, value, scope, text, fill, w=150, room=52):
    """A bar with its number beside it, scaled to the largest value in the table."""
    add("Pictures", name, f"""
VAR amount = {value}
VAR largest = MAXX ( {scope}, {value} )
VAR size = {w - room} * DIVIDE ( amount, largest )
VAR words = {text}
RETURN
    IF (
        amount > 0,
        "{URI.format(w=w)}<rect x='0' y='5' height='14' width='" & {number("MAX ( 1, size )")} & "' fill='" & {fill} & "'/><text x='" & {number("size + 5")} & "' y='16' font-family='Segoe UI, sans-serif' font-size='11' fill='{INK}'>" & words & "</text></svg>"
    )""", image=True)


bar("Lost sales bar", "[Lost sales]", "ALLSELECTED ( 'Product'[category] )", gbp("amount"), f'"{BAR}"')
bar("Lost sales bar of an item", "[Lost sales]", "TOPN ( 1, ALLSELECTED ( 'Product'[item] ), [Lost sales] )", gbp("amount"), f'"{BAR}"', w=120)
bar("Slow stock bar", "[Slow stock]", "TOPN ( 1, ALLSELECTED ( 'Product'[item] ), [Slow stock] )", gbp("amount"), f"IF ( SELECTEDVALUE ( 'Product'[sold_now] ) = 0, \"{HOT}\", \"{BAR}\" )", w=120)
bar("Risk bar", "[Sales at risk]", "TOPN ( 1, ALLSELECTED ( 'Product'[item] ), [Sales at risk] )", gbp("amount"), f'"{HOT}"', w=110)

# ---- cards: a large number and a line below it
PICKED_YEAR = "VAR yearName = SELECTEDVALUE ( 'Date'[year_name], \"three years\" )\n"


def card(name, big, note):
    add("Cards", name, big)
    add("Cards", f"{name} note", note)


def change(v, words):
    return f"VAR past = [{v} a year before]\nVAR diff = [{v}] - past\nRETURN {words}"


card("Card availability", pct("[Availability]"), change("Availability", f'"of demand sold. Target {float(TARGET):.0%}" & IF ( NOT ISBLANK ( past ), ", " & FORMAT ( ABS ( diff ) * 100, "0.0" ) & " points " & IF ( diff < 0, "lower", "higher" ) & " than a year before" )'))
card("Card lost", "VAR v = [Lost sales] RETURN " + gbp("v"), "VAR part = DIVIDE ( [Lost sales], [Sales] + [Lost sales] )\nVAR past = [Lost sales a year before]\n"
     f'RETURN "of sales lost, " & {pct("part")} & " of demand" & IF ( past > 0, ", " & FORMAT ( ABS ( [Lost sales] / past - 1 ), "0%" ) & IF ( [Lost sales] > past, " more", " less" ) & " than a year before" )')
card("Card stock", "VAR v = [Stock value] RETURN " + gbp("v"), "VAR past = [Stock value a year before]\nRETURN \"of stock at cost on \" & FORMAT ( [Last day], \"d mmmm\" ) & IF ( past > 0, \", \" & FORMAT ( ABS ( [Stock value] / past - 1 ), \"0%\" ) & IF ( [Stock value] > past, \" more\", \" less\" ) & \" than a year before\" )")
card("Card cover", 'FORMAT ( [Weeks of cover], "0.0" ) & " weeks"', "VAR past = [Weeks of cover a year before]\nRETURN \"of sales held in stock on average\" & IF ( past > 0, \", \" & FORMAT ( past, \"0.0\" ) & \" a year before\" )")
card("Card orders", "VAR v = [Order value] RETURN " + gbp("v"), '"to order this week, on " & FORMAT ( [Orders to place], "#,0" ) & " lines. " & FORMAT ( [Items that run out first], "0" ) & " items run out before a delivery can arrive"')
card("Card less lost", "VAR v = [Less lost sales] RETURN " + gbp("ABS ( v )"), f'IF ( [Less lost sales] >= 0, "less", "more" ) & " lost sales. " & {pct("[Proposed: availability]")} & " of demand sold, against " & {pct("[Current: availability]")}')
card("Card less stock", "VAR v = [Less stock] RETURN " + gbp("ABS ( v )"), "VAR a = [Proposed: stock]\nVAR b = [Current: stock]\nRETURN IF ( [Less stock] >= 0, \"less\", \"more\" ) & \" stock on average. \" & " + gbp("a") + ' & " against " & ' + gbp("b"))
card("Card profit", "VAR v = [Current: lost profit] - [Proposed: lost profit] + 0.22 * [Less stock] - 18 * ( [Proposed: order lines] - [Current: order lines] ) RETURN IF ( v < 0, \"-\", \"\" ) & " + gbp("ABS ( v )"),
     '"better result for the year, from lost profit, the cost of holding stock (22%) and " & FORMAT ( ABS ( [Proposed: order lines] - [Current: order lines] ), "#,0" ) & IF ( [Proposed: order lines] < [Current: order lines], " fewer", " more" ) & " order lines"')

# ---- headlines
add("Headlines", "Headline 1", PICKED_YEAR + f"""VAR lostNow = [Lost sales]
VAR share = [Availability]
RETURN "In " & yearName & " customers could buy " & {pct("share")} & " of what they wanted. The rest was worth " & {gbp("lostNow")} & "." """.rstrip())
add("Headlines", "Headline 1 note", f"""
VAR causeName = [Largest cause]
VAR causeLost = CALCULATE ( [Lost sales], 'Cause'[cause] = causeName )
VAR share = DIVIDE ( causeLost, [Lost sales] )
RETURN "The main reason: " & LOWER ( LEFT ( causeName, 1 ) ) & MID ( causeName, 2, 60 ) & ". That explains " & {gbp("causeLost")} & " or " & {pct("share", 0)} & " of it." """.rstrip())
add("Headlines", "Headline 2", f"""
VAR orderTotal = [Order value]
VAR orderCount = [Orders to place]
VAR lateCount = [Items that run out first]
RETURN
    IF (
        orderCount = 0, "Nothing has to be ordered for this selection.",
        FORMAT ( orderCount, "#,0" ) & " order lines worth " & {gbp("orderTotal")} & " are due this week. " & IF ( lateCount = 0, "All of them can arrive in time.", FORMAT ( lateCount, "0" ) & IF ( lateCount = 1, " item runs", " items run" ) & " out before a delivery can arrive." )
    )""")
add("Headlines", "Headline 2 note", f"""
VAR riskTotal = [Sales at risk]
VAR currentTotal = [Current rule value]
RETURN {gbp("riskTotal")} & " of sales is at risk in that gap. The current rule would order " & FORMAT ( [Current rule orders] + 0, "#,0" ) & " lines worth " & {gbp("currentTotal")} & ", and only " & FORMAT ( [Ordered by both] + 0, "#,0" ) & " of them are on this list." """.rstrip())
add("Headlines", "Headline 3", PICKED_YEAR + f"""VAR groups = ADDCOLUMNS ( VALUES ( 'Product'[subcategory] ), "@lost", [Lost sales] )
VAR worstThree = TOPN ( 3, groups, [@lost], DESC )
VAR share = DIVIDE ( SUMX ( worstThree, [@lost] ), [Lost sales] )
VAR groupNames = CONCATENATEX ( worstThree, 'Product'[subcategory], ", ", [@lost], DESC )
RETURN IF ( COUNTROWS ( groups ) <= 3, groupNames & " lost " & {pct("[Lost share]")} & " of demand in " & yearName & ".", "Three product groups lost the most in " & yearName & ": " & groupNames & ". Together that is " & {pct("share", 0)} & " of all lost sales." )""")
add("Headlines", "Headline 4", f"""
VAR allStock = CALCULATE ( [Stock now], REMOVEFILTERS ( 'Band' ) )
VAR slowStock = [Slow stock]
VAR deadStock = [Stock no longer sold] + 0
RETURN {gbp("slowStock")} & " of the " & {gbp("allStock")} & " in stock will take more than 13 weeks to sell, and " & {gbp("deadStock")} & " of that is no longer in the range." """.rstrip())
add("Headlines", "Headline 4 note", f"""
VAR moveProfit = SUM ( 'Transfer'[move_margin] )
RETURN "Moving stock between shops is hardly worth it: " & FORMAT ( COUNTROWS ( 'Transfer' ) + 0, "0" ) & " useful moves would bring " & {gbp("moveProfit")} & " of profit. The gain is in clearing old items and buying less of slow ones." """.rstrip())
add("Headlines", "Headline 5", PICKED_YEAR + f"""VAR lateLost = [Lost to late suppliers]
VAR origins = TOPN ( 1, ADDCOLUMNS ( VALUES ( 'Supplier'[origin] ), "@late", CALCULATE ( [Average days late] ) ), [@late], DESC )
RETURN "Late suppliers cost " & {gbp("lateLost")} & " of sales in " & yearName & ". Orders from " & IF ( MAXX ( origins, 'Supplier'[origin] ) = "East Asia", "", "the " ) & MAXX ( origins, 'Supplier'[origin] ) & " came " & FORMAT ( MAXX ( origins, [@late] ), "0" ) & " days late on average." """.rstrip())
add("Headlines", "Headline 5 note", f"""
VAR openLate = [Overdue value]
RETURN FORMAT ( [Overdue lines] + 0, "#,0" ) & " order lines worth " & {gbp("openLate")} & " are overdue today. On time means at most two days after the promised date." """.rstrip())
add("Headlines", "Headline 6", f"""
VAR reach = SELECTEDVALUE ( 'Ahead'[ahead], 4 )
VAR own = [Forecast error]
VAR plain = [Eight-week average error]
RETURN IF ( reach = 1, "One week", IF ( reach = 4, "Four weeks", "Twelve weeks" ) ) & " ahead the forecast is " & {pct("own")} & " off, against " & {pct("plain")} & " for the average of the last eight weeks." """.rstrip())
add("Headlines", "Headline 6 note", """
VAR lean = [Forecast bias]
RETURN "The error is the sum of all misses per item and week, as a share of demand. Overall the forecast is " & IF ( ABS ( lean ) < 0.0005, "level with demand.", FORMAT ( ABS ( lean ), "0.0%" ) & IF ( lean < 0, " too low.", " too high." ) )""")
add("Headlines", "Headline 7", f"""
VAR lostLess = [Less lost sales]
VAR stockLess = [Less stock]
RETURN "2025 again under the proposed rule: " & {gbp("ABS ( lostLess )")} & IF ( lostLess >= 0, " less", " more" ) & " lost sales, with " & {gbp("ABS ( stockLess )")} & IF ( stockLess >= 0, " less", " more" ) & " stock." """.rstrip())
add("Headlines", "Headline 7 note", f"""
VAR needed = [Stock the current rule needs]
VAR own = [Proposed: stock]
RETURN "Both rules met the same customers and the same late deliveries. " & IF ( ISBLANK ( needed ), "The current rule does not reach this level with any of the settings that were tried.", "To sell as much, the current rule would need " & {gbp("needed")} & " of stock instead of " & {gbp("own")} & "." )""")
add("Headlines", "Headline 8", f"""
VAR units = SUM ( 'Proposal'[propose] )
VAR cost = SUM ( 'Proposal'[propose_value] )
RETURN
    SELECTEDVALUE ( 'Product'[item], "Pick one item" ) & ": "
        & IF (
            units > 0, "order " & FORMAT ( units, "#,0" ) & " units for " & {gbp("cost")} & IF ( [Days without stock] > 0, ", but it will be out of stock for " & FORMAT ( [Days without stock], "0" ) & " days first.", "." ),
            IF ( SELECTEDVALUE ( 'Product'[sold_now] ) = 0, "no longer sold, clear what is left.", "nothing to order this week." )
        )""")
add("Headlines", "Headline 8 note", """
SELECTEDVALUE ( 'Product'[sku] ) & ", " & SELECTEDVALUE ( 'Product'[subcategory] ) & ", from " & SELECTEDVALUE ( 'Product'[supplier] ) & ". Class " & SELECTEDVALUE ( 'Product'[abc] ) & SELECTEDVALUE ( 'Product'[xyz] )
    & ", price " & FORMAT ( SELECTEDVALUE ( 'Product'[price] ), "£#,0.00" ) & ", cost " & FORMAT ( SELECTEDVALUE ( 'Product'[cost] ), "£#,0.00" ) & ". A delivery takes about " & FORMAT ( SUM ( 'Proposal'[lead_days] ), "0" ) & " days." """.rstrip())
