# Stock and replenishment in Microsoft Fabric and Power BI

A planning report for a retailer with 15 shops, a web shop and one warehouse. Every Monday it tells the buyers what to order, which items will run out before a new order can arrive, what empty shelves have cost, and how much money sits in stock that hardly sells. It also tests a better ordering rule against the one in use.

The retailer, Meridian Retail Co, is fictional and all data is generated. The planning logic, the semantic model, the report and the deployment are written as code.

![Overview](images/overview.png)

## The pages

| Page | Question |
|---|---|
| Overview | How much of what customers wanted could we sell, and why not the rest? |
| Order now | What has to be ordered this week, and what runs out first? |
| Lost sales | Which products, months and shops lose the most? |
| Slow stock | What should be cleared, and what should we stop buying? |
| Suppliers | Who delivers late, and what does that cost us? |
| Forecast | How good is the forecast, and where is it wrong? |
| New rule | What would 2025 have looked like with a better ordering rule? |
| Item | How was this order calculated? Opens with Drill through. |

![Order now](images/order_now.png)

Hovering over an item shows its stock with and without the order. Drill through opens the full calculation.

![Item](images/item.png)

![Lost sales](images/lost_sales.png)

![Slow stock](images/slow_stock.png)

![Suppliers](images/suppliers.png)

![Forecast](images/forecast.png)

![New rule](images/new_rule.png)

Overview and Order now also have a layout for phones.

![Phone layout](images/phone.png)

## What the report found

- Customers could buy 95.8% of what they wanted in 2025, below the target of 97%. The rest was worth £2.85m.
- Late suppliers explain 55% of that. Orders placed in East Asia from late July to early October arrived about four weeks late, just before Christmas.
- £1.22m of the £5.87m in stock needs more than 13 weeks to sell. £464k of it belongs to items that have left the range.
- Moving stock between shops is hardly worth the effort. 27 useful moves would bring about £2k of profit.
- With the proposed rule, 2025 would have had £1.08m more sales with £846k less stock on average. The current rule would need £7.67m of stock to sell as much, instead of £5.00m.
- The proposed rule is not better everywhere. In October and November it sold less than the current rule for some weeks, because it holds less stock and could not foresee the shipping delay.

## How it works

```mermaid
flowchart LR
    A[sim<br/>three years, day by day] --> B[planning<br/>lost sales, forecast, orders]
    B --> C[(Lakehouse<br/>Delta tables)]
    C --> D[Semantic model<br/>Direct Lake]
    D --> E[Power BI report]
    B --> F[check.py<br/>pandas]
    D --> F
```

**The company.** `sim` runs 1,200 items in 17 places for 1,092 days. Demand has a level, a trend, a season, weekdays, promotions and luck. Lorries supply the shops twice a week. Suppliers deliver late or short, goods disappear without a record, and every shelf is counted once in 13 weeks. This gives 16.1 million rows of daily stock, 30,365 order lines from 44 suppliers and 2,846 promotions.

**What a planner can know.** `planning` sees sales, the stock record, the promotion calendar and past deliveries. It never sees what customers really wanted, except in the replay on the page New rule. Each forecast uses only what was known in that week.

| Step | Method |
|---|---|
| Lost sales | Expected sales of a day on which the shelf was empty. When it sold out during the day, the expected rest of a negative binomial distribution |
| Forecast | Level of the item × season of its product group × planned promotions, for 20 weeks |
| Safety stock | From the errors the forecast really made and the delays each supplier really had. The target is 98.5% for A items, 97% for B and 94% for C |
| Reorder point | Expected sales until the next chance to act, plus safety stock, plus the stock the shelves need |
| Order size | Economic order quantity, between one and six weeks of sales, rounded to packs and the supplier's minimum |
| Classes | A items earn the first 70% of profit, B the next 20%. X, Y and Z show how hard an item is to forecast |

**The current rule** fills up to a fixed number of weeks, based on the last eight weeks of sales. Buyers add a third for Christmas. It does not know seasons or promotions.

**The replay** runs 2025 again under both rules, with the same customers and the same late deliveries. Each rule is tried with six settings, from little stock to a lot. That is a fairer test than comparing one setting of each, because any rule sells more when it may hold more stock.

**The model** has 20 tables in Direct Lake mode, 23 relationships and 144 measures. The headlines are measures too, so they change with the filters.

**The report** is generated in Power BI's own file format (PBIR). Most charts are written in Vega-Lite with the Deneb visual.

## How it is checked

- `tests` runs on every push. It checks that no unit appears or disappears in the simulation, that a forecast never uses the future, that lost sales are estimated close to the truth, that every field in the report exists and that nothing overlaps.
- `deploy/check.py` runs after a deployment. It evaluates all measures in the published model, looks for keys without a match, and compares 990 figures with a separate pandas calculation on the same files. The last run found no differences.

## Run it

In a Fabric notebook, on a capacity:

```python
import requests
exec(requests.get("https://raw.githubusercontent.com/isaactony/meridian-stock-planning/main/deploy/deploy.py").text)
deploy()

from deploy.check import check
check(FOLDER, MODEL, WORKSPACE)
```

It creates the workspace, generates the data, writes the tables and publishes the model and the report in about four minutes. Running it again updates the same items. `deploy(data=False)` publishes only the model and the report.

On your own computer:

```bash
pip install -r requirements-dev.txt
pytest
```

| Folder | Content |
|---|---|
| `sim` | The company, and the rule it uses today |
| `planning` | Lost sales, forecast, the proposed rule and the tables |
| `model` | Tables, relationships and measures |
| `report` | Pages and charts |
| `deploy` | Publishing and the check against pandas |
| `tests` | Tests that need no Fabric |

## Limits

- The gain of the new rule belongs to this generated company. Real demand is less regular, so a real company should run its own replay before changing a rule.
- Customers who find an empty shelf are counted as lost. Some would buy something else or come back.
- Products are not sold in sizes or colours, and there is no fresh food. Both would need more than this.
- The report uses Deneb, which has to be allowed in the tenant.
