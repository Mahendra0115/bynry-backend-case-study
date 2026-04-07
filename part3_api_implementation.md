# Part 3: API Implementation

## Approach
I implemented a `GET` endpoint that returns low-stock alerts for a given company. The solution considers the following business rules:
- low-stock threshold varies by product type
- only products with recent sales activity should be considered
- a company can have multiple warehouses
- supplier information should be included for reordering

The implementation is designed to be clear, safe, and production-aware, while also documenting assumptions where requirements are incomplete.

## Assumptions
Because some requirements are not fully specified, I made the following assumptions:
1. Recent sales activity means the product had at least one sale in the last 30 days.
2. Sales are tracked using the `inventory_transactions` table with:
   - `transaction_type = 'OUT'`
   - `reference_type = 'SALE'`
3. Low-stock thresholds are determined by `product_type` using application configuration:
   - `STANDARD` -> 20
   - `BUNDLE` -> 10
4. `days_until_stockout` is calculated using:
   - `current_stock / average_daily_sales_over_last_30_days`
5. If a product has no supplier mapped, the API returns `supplier: null`
6. Only active products and active warehouses should be considered
7. Inventory is tracked separately for each `(product, warehouse)` pair

## Implementation (Python + Flask + SQLAlchemy)

```python
from datetime import datetime, timedelta
import math

from flask import jsonify
from sqlalchemy import and_, func

LOW_STOCK_THRESHOLD_BY_TYPE = {
    "STANDARD": 20,
    "BUNDLE": 10
}

RECENT_SALES_DAYS = 30


def get_low_stock_threshold(product_type: str) -> int:
    """Return the configured threshold for a product type."""
    return LOW_STOCK_THRESHOLD_BY_TYPE.get(product_type, 10)


def get_supplier_info(product_id: int):
    """Return the preferred supplier for a product, if available."""
    supplier_row = (
        db.session.query(
            Supplier.id.label("id"),
            Supplier.name.label("name"),
            Supplier.email.label("contact_email")
        )
        .join(SupplierProduct, SupplierProduct.supplier_id == Supplier.id)
        .filter(
            SupplierProduct.product_id == product_id,
            Supplier.is_active == True
        )
        .order_by(SupplierProduct.is_preferred.desc(), Supplier.id.asc())
        .first()
    )

    if not supplier_row:
        return None

    return {
        "id": supplier_row.id,
        "name": supplier_row.name,
        "contact_email": supplier_row.contact_email
    }


@app.route("/api/companies/<int:company_id>/alerts/low-stock", methods=["GET"])
def get_low_stock_alerts(company_id):
    """
    Returns low-stock alerts for a company.

    Rules applied:
    1. Only products with recent sales activity are included
    2. Threshold depends on product type
    3. Handles multiple warehouses
    4. Includes supplier info for reordering
    """

    company = Company.query.get(company_id)
    if not company:
        return jsonify({"error": "Company not found"}), 404

    cutoff_date = datetime.utcnow() - timedelta(days=RECENT_SALES_DAYS)

    sales_subquery = (
        db.session.query(
            InventoryTransaction.product_id.label("product_id"),
            InventoryTransaction.warehouse_id.label("warehouse_id"),
            func.sum(func.abs(InventoryTransaction.quantity_change)).label("sold_last_30_days")
        )
        .filter(
            InventoryTransaction.transaction_type == "OUT",
            InventoryTransaction.reference_type == "SALE",
            InventoryTransaction.created_at >= cutoff_date
        )
        .group_by(
            InventoryTransaction.product_id,
            InventoryTransaction.warehouse_id
        )
        .subquery()
    )

    rows = (
        db.session.query(
            Product.id.label("product_id"),
            Product.name.label("product_name"),
            Product.sku.label("sku"),
            Product.product_type.label("product_type"),
            Warehouse.id.label("warehouse_id"),
            Warehouse.name.label("warehouse_name"),
            Inventory.quantity_on_hand.label("current_stock"),
            sales_subquery.c.sold_last_30_days.label("sold_last_30_days")
        )
        .join(Inventory, Inventory.product_id == Product.id)
        .join(Warehouse, Warehouse.id == Inventory.warehouse_id)
        .join(
            sales_subquery,
            and_(
                sales_subquery.c.product_id == Product.id,
                sales_subquery.c.warehouse_id == Warehouse.id
            )
        )
        .filter(
            Product.company_id == company_id,
            Warehouse.company_id == company_id,
            Product.is_active == True,
            Warehouse.is_active == True,
            sales_subquery.c.sold_last_30_days > 0
        )
        .all()
    )

    alerts = []

    for row in rows:
        threshold = get_low_stock_threshold(row.product_type)
        current_stock = int(row.current_stock)
        sold_last_30_days = int(row.sold_last_30_days or 0)

        if current_stock < threshold:
            avg_daily_sales = sold_last_30_days / RECENT_SALES_DAYS

            if current_stock <= 0:
                days_until_stockout = 0
            elif avg_daily_sales > 0:
                days_until_stockout = math.floor(current_stock / avg_daily_sales)
            else:
                days_until_stockout = None

            alerts.append({
                "product_id": row.product_id,
                "product_name": row.product_name,
                "sku": row.sku,
                "warehouse_id": row.warehouse_id,
                "warehouse_name": row.warehouse_name,
                "current_stock": current_stock,
                "threshold": threshold,
                "days_until_stockout": days_until_stockout,
                "supplier": get_supplier_info(row.product_id)
            })

    alerts.sort(
        key=lambda x: (
            x["days_until_stockout"] is None,
            x["days_until_stockout"] if x["days_until_stockout"] is not None else 999999,
            x["current_stock"]
        )
    )

    return jsonify({
        "alerts": alerts,
        "total_alerts": len(alerts)
    }), 200
```

## Edge Cases Considered
### 1) Company does not exist
If the `company_id` is invalid, the API returns:
```json
{
  "error": "Company not found"
}
```
with status code `404`.

### 2) No recent sales activity
The business rule says alerts should only be shown for products with recent sales activity. So if a product has no sales in the last 30 days, it is excluded.

### 3) Product is stocked in multiple warehouses
The API evaluates stock per warehouse, not just per product. This is important because one warehouse may be low on stock while another still has enough.

### 4) Product has no supplier
If no supplier mapping exists, the endpoint still returns the alert, but `supplier` is `null`.

### 5) Zero or negative stock
If stock is `0` or below, the API returns `days_until_stockout: 0`, indicating immediate urgency.

### 6) Unknown product type
If a product type does not exist in the threshold configuration, a safe default threshold is used.

### 7) Empty results
If no products are low on stock, the API returns:
```json
{
  "alerts": [],
  "total_alerts": 0
}
```

## Why I Designed It This Way
### 1) Separate current stock from sales history
I used:
- `inventory` for current stock
- `inventory_transactions` for historical sales activity

This is scalable and aligns with the schema from Part 2.

### 2) Evaluate stock per warehouse
Because inventory is warehouse-specific, low-stock alerts must also be warehouse-specific.

### 3) Use recent sales activity filter
The requirement explicitly says alerts should only apply to products with recent sales activity. This avoids noisy alerts for inactive inventory.

### 4) Threshold based on product type
Different product types may need different replenishment behavior. Making threshold logic configurable keeps the design flexible.

### 5) Include supplier info directly
Including supplier details in the response makes the alert immediately actionable for reordering.

## Possible Production Improvements
1. Store threshold rules in a database table instead of hardcoding them
2. Add pagination for very large companies
3. Allow query parameters like `?days=30` or `?warehouse_id=123`
4. Cache supplier lookups to reduce repeated queries
5. Replace the per-alert supplier lookup with a pre-joined query to avoid N+1 query issues
6. Add authentication and role-based authorization
7. Add monitoring/logging for slow queries and high alert volume

## Example Response
```json
{
  "alerts": [
    {
      "product_id": 123,
      "product_name": "Widget A",
      "sku": "WID-001",
      "warehouse_id": 456,
      "warehouse_name": "Main Warehouse",
      "current_stock": 5,
      "threshold": 20,
      "days_until_stockout": 12,
      "supplier": {
        "id": 789,
        "name": "Supplier Corp",
        "contact_email": "orders@supplier.com"
      }
    }
  ],
  "total_alerts": 1
}
```

## Final Summary
This implementation satisfies the required business rules by:
- filtering only recently sold products
- supporting multiple warehouses per company
- applying product-type-based thresholds
- returning actionable supplier details
- handling important edge cases safely

It is simple enough to explain in a live session, while also reflecting real production concerns such as data integrity, scalability, and maintainability.
