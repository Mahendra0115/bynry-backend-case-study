from datetime import datetime, timedelta
import math

from flask import Flask, jsonify
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import and_, func

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///case_study.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)

LOW_STOCK_THRESHOLD_BY_TYPE = {
    "STANDARD": 20,
    "BUNDLE": 10,
}
RECENT_SALES_DAYS = 30


# -----------------------------
# Minimal model definitions
# -----------------------------
class Company(db.Model):
    __tablename__ = "companies"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)


class Warehouse(db.Model):
    __tablename__ = "warehouses"
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, nullable=False)
    name = db.Column(db.String(255), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)


class Product(db.Model):
    __tablename__ = "products"
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, nullable=False)
    sku = db.Column(db.String(100), unique=True, nullable=False)
    name = db.Column(db.String(255), nullable=False)
    product_type = db.Column(db.String(20), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)


class Inventory(db.Model):
    __tablename__ = "inventory"
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, nullable=False)
    warehouse_id = db.Column(db.Integer, nullable=False)
    quantity_on_hand = db.Column(db.Integer, nullable=False, default=0)


class InventoryTransaction(db.Model):
    __tablename__ = "inventory_transactions"
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, nullable=False)
    warehouse_id = db.Column(db.Integer, nullable=False)
    transaction_type = db.Column(db.String(30), nullable=False)
    quantity_change = db.Column(db.Integer, nullable=False)
    reference_type = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class Supplier(db.Model):
    __tablename__ = "suppliers"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    email = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, default=True, nullable=False)


class SupplierProduct(db.Model):
    __tablename__ = "supplier_products"
    supplier_id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, primary_key=True)
    is_preferred = db.Column(db.Boolean, default=False, nullable=False)


# -----------------------------
# Helper functions
# -----------------------------
def get_low_stock_threshold(product_type: str) -> int:
    """Return the configured threshold for a given product type."""
    return LOW_STOCK_THRESHOLD_BY_TYPE.get(product_type, 10)


def get_supplier_info(product_id: int):
    """Return the preferred active supplier for a product, if any."""
    supplier_row = (
        db.session.query(
            Supplier.id.label("id"),
            Supplier.name.label("name"),
            Supplier.email.label("contact_email"),
        )
        .join(SupplierProduct, SupplierProduct.supplier_id == Supplier.id)
        .filter(
            SupplierProduct.product_id == product_id,
            Supplier.is_active.is_(True),
        )
        .order_by(SupplierProduct.is_preferred.desc(), Supplier.id.asc())
        .first()
    )

    if not supplier_row:
        return None

    return {
        "id": supplier_row.id,
        "name": supplier_row.name,
        "contact_email": supplier_row.contact_email,
    }


# -----------------------------
# API endpoint
# -----------------------------
@app.route("/api/companies/<int:company_id>/alerts/low-stock", methods=["GET"])
def get_low_stock_alerts(company_id: int):
    """
    Returns low-stock alerts for a company.

    Business rules applied:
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
            func.sum(func.abs(InventoryTransaction.quantity_change)).label("sold_last_30_days"),
        )
        .filter(
            InventoryTransaction.transaction_type == "OUT",
            InventoryTransaction.reference_type == "SALE",
            InventoryTransaction.created_at >= cutoff_date,
        )
        .group_by(
            InventoryTransaction.product_id,
            InventoryTransaction.warehouse_id,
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
            sales_subquery.c.sold_last_30_days.label("sold_last_30_days"),
        )
        .join(Inventory, Inventory.product_id == Product.id)
        .join(Warehouse, Warehouse.id == Inventory.warehouse_id)
        .join(
            sales_subquery,
            and_(
                sales_subquery.c.product_id == Product.id,
                sales_subquery.c.warehouse_id == Warehouse.id,
            ),
        )
        .filter(
            Product.company_id == company_id,
            Warehouse.company_id == company_id,
            Product.is_active.is_(True),
            Warehouse.is_active.is_(True),
            sales_subquery.c.sold_last_30_days > 0,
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

            alerts.append(
                {
                    "product_id": row.product_id,
                    "product_name": row.product_name,
                    "sku": row.sku,
                    "warehouse_id": row.warehouse_id,
                    "warehouse_name": row.warehouse_name,
                    "current_stock": current_stock,
                    "threshold": threshold,
                    "days_until_stockout": days_until_stockout,
                    "supplier": get_supplier_info(row.product_id),
                }
            )

    alerts.sort(
        key=lambda x: (
            x["days_until_stockout"] is None,
            x["days_until_stockout"] if x["days_until_stockout"] is not None else 999999,
            x["current_stock"],
        )
    )

    return jsonify({"alerts": alerts, "total_alerts": len(alerts)}), 200


if __name__ == "__main__":
    app.run(debug=True)
