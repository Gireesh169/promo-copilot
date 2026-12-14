"""Features, scores and risks."""
import pandas as pd

TABLES = ["customers", "inventory", "products", "stores", "transactions"]
WEEKS = 4  # length of the campaign


def score(t, goal, region, default_elasticity):
    c, inv, p, s, tx = (t[name] for name in TABLES)
    days = (tx.date.max() - tx.date.min()).days + 1
    sales = (tx.merge(c[["customer_id", "segment"]], on="customer_id")
               .merge(p[["product_id", "category"]], on="product_id"))

    # which segments buy each category (all sales)
    units = sales.groupby(["category", "segment"]).quantity.sum()
    shares = units / units.groupby("category").transform("sum")
    # normal weekly sales per store and product (no discount)
    normal = sales[sales.was_discounted.astype(str).str.lower() != "true"]
    weekly = normal.groupby(["store_id", "product_id"]).quantity.sum() / max(days / 7, 1)
    average = weekly.groupby("product_id").mean()

    elasticity = {}
    if "promotion_history" in t:  # optional file
        h = t["promotion_history"]
        h = h[h.discount > 0]
        elasticity = (h.sales_uplift / h.discount).groupby(
            [h.segment, h.category]).mean().to_dict()

    segments = sorted(c.segment.unique())
    fatigue = c.groupby("segment").recent_promos_received.mean()
    products = p.set_index("product_id")
    stores = s.set_index("store_id")
    stocks = inv.set_index(["store_id", "product_id"]).available_stock

    rows = []
    for (store_id, product_id), rate in weekly.items():
        if (store_id, product_id) not in stocks.index:
            continue
        if region != "All" and stores.region[store_id] != region:
            continue
        item = products.loc[product_id]
        stock = stocks[(store_id, product_id)]
        base = {seg: rate * WEEKS * shares.get((item.category, seg), 0)
                for seg in segments}
        base_total = sum(base.values())
        for discount in (10, 20, 30):
            new_price = item.price * (1 - discount / 100)
            boosted = {seg: q * (1 + elasticity.get((seg, item.category),
                                 default_elasticity) * discount / 100)
                       for seg, q in base.items()}
            cover = sum(boosted.values()) / stock if stock > 0 else 99
            if cover > 1 or new_price < item.cost:
                continue  # would run out of stock, or sell below cost
            for seg, q in base.items():
                if q == 0:
                    continue
                before = q * min(1, stock / base_total)
                flags = []
                if cover >= 0.8:
                    flags.append("Stock tight")
                if (new_price - item.cost) / new_price < 0.15:
                    flags.append("Low margin")
                if fatigue[seg] >= 2:
                    flags.append("Customer fatigue")
                rows.append({
                    "store": stores.store_name[store_id], "segment": seg,
                    "product": item.product_name, "discount": f"{discount}%",
                    "affinity": shares[(item.category, seg)] * len(segments),
                    "demand": rate / average[product_id],
                    "extra_profit": round(boosted[seg] * (new_price - item.cost)
                                          - before * (item.price - item.cost)),
                    "extra_units": round(boosted[seg] - before, 2),
                    "stock": int(stock), "weeks_of_stock": stock / rate,
                    "cover": cover, "risk": ", ".join(flags) or "Low",
                    "history": (seg, item.category) in elasticity,
                })
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    if goal == "Grow profit":
        out = out[out.extra_profit > 0].copy()
        out["score"] = (0.4 * out.extra_profit / out.extra_profit.max()
                        + 0.4 * out.affinity / out.affinity.max()
                        + 0.2 * out.demand / out.demand.max())
    else:  # clear excess stock
        out = out[out.weeks_of_stock >= WEEKS].copy()
        out["score"] = out.extra_units
    return out.sort_values("score", ascending=False).head(5)
