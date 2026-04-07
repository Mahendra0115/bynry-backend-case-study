# Part 2: Database Design

## Approach
I designed the schema to support a multi-company inventory management system where:
- one company can have multiple warehouses
- one product can exist in multiple warehouses with different quantities
- inventory quantity changes must be auditable over time
- suppliers can provide products to companies
- some products can be bundles made up of other products

My design focuses on data integrity, scalability, and clear separation of concerns.

## Assumptions
Because the requirements are intentionally incomplete, I made the following assumptions:
1. Each warehouse belongs to exactly one company.
2. Each product belongs to one company.
3. SKU is unique across the platform.
4. Product price is stored as a decimal value.
5. Inventory is tracked per `(product, warehouse)` pair.
6. Quantity cannot be negative unless the business explicitly allows backorders.
7. Inventory history should be immutable for auditability.
8. A bundle is also stored as a product, but its components are stored separately.
9. A supplier can provide multiple products, and a product can be offered by multiple suppliers.
10. Some bundle products may also be physically stocked, depending on business operations.

## Proposed Schema

### 1) companies
| Column | Type | Constraints |
|---|---|---|
| id | BIGSERIAL | Primary Key |
| name | VARCHAR(255) | Not Null |
| code | VARCHAR(100) | Unique, Not Null |
| created_at | TIMESTAMP | Not Null, Default now() |
| updated_at | TIMESTAMP | Not Null, Default now() |

### 2) warehouses
| Column | Type | Constraints |
|---|---|---|
| id | BIGSERIAL | Primary Key |
| company_id | BIGINT | FK -> companies(id), Not Null |
| name | VARCHAR(255) | Not Null |
| code | VARCHAR(100) | Not Null |
| address_line1 | VARCHAR(255) | Nullable |
| address_line2 | VARCHAR(255) | Nullable |
| city | VARCHAR(100) | Nullable |
| state | VARCHAR(100) | Nullable |
| country | VARCHAR(100) | Nullable |
| postal_code | VARCHAR(30) | Nullable |
| is_active | BOOLEAN | Default true |
| created_at | TIMESTAMP | Not Null, Default now() |
| updated_at | TIMESTAMP | Not Null, Default now() |

Constraint: `UNIQUE(company_id, code)`

### 3) products
| Column | Type | Constraints |
|---|---|---|
| id | BIGSERIAL | Primary Key |
| company_id | BIGINT | FK -> companies(id), Not Null |
| sku | VARCHAR(100) | Unique, Not Null |
| name | VARCHAR(255) | Not Null |
| description | TEXT | Nullable |
| product_type | VARCHAR(20) | Not Null (`STANDARD` or `BUNDLE`) |
| price | NUMERIC(12,2) | Not Null, CHECK price >= 0 |
| is_active | BOOLEAN | Default true |
| created_at | TIMESTAMP | Not Null, Default now() |
| updated_at | TIMESTAMP | Not Null, Default now() |

### 4) inventory
| Column | Type | Constraints |
|---|---|---|
| id | BIGSERIAL | Primary Key |
| product_id | BIGINT | FK -> products(id), Not Null |
| warehouse_id | BIGINT | FK -> warehouses(id), Not Null |
| quantity_on_hand | INTEGER | Not Null, CHECK >= 0 |
| reserved_quantity | INTEGER | Not Null, Default 0, CHECK >= 0 |
| reorder_level | INTEGER | Nullable, CHECK >= 0 |
| updated_at | TIMESTAMP | Not Null, Default now() |

Constraint: `UNIQUE(product_id, warehouse_id)`

### 5) inventory_transactions
| Column | Type | Constraints |
|---|---|---|
| id | BIGSERIAL | Primary Key |
| product_id | BIGINT | FK -> products(id), Not Null |
| warehouse_id | BIGINT | FK -> warehouses(id), Not Null |
| transaction_type | VARCHAR(30) | Not Null |
| quantity_change | INTEGER | Not Null |
| quantity_after | INTEGER | Nullable |
| reference_type | VARCHAR(50) | Nullable |
| reference_id | VARCHAR(100) | Nullable |
| notes | TEXT | Nullable |
| created_at | TIMESTAMP | Not Null, Default now() |

Examples of `transaction_type`:
- `IN`
- `OUT`
- `ADJUSTMENT`
- `TRANSFER_IN`
- `TRANSFER_OUT`
- `BUNDLE_BUILD`
- `BUNDLE_BREAK`

This table is append-only and should never be updated for audit consistency.

### 6) suppliers
| Column | Type | Constraints |
|---|---|---|
| id | BIGSERIAL | Primary Key |
| company_id | BIGINT | FK -> companies(id), Not Null |
| name | VARCHAR(255) | Not Null |
| contact_name | VARCHAR(255) | Nullable |
| email | VARCHAR(255) | Nullable |
| phone | VARCHAR(50) | Nullable |
| is_active | BOOLEAN | Default true |
| created_at | TIMESTAMP | Not Null, Default now() |
| updated_at | TIMESTAMP | Not Null, Default now() |

### 7) supplier_products
| Column | Type | Constraints |
|---|---|---|
| supplier_id | BIGINT | FK -> suppliers(id), Not Null |
| product_id | BIGINT | FK -> products(id), Not Null |
| supplier_sku | VARCHAR(100) | Nullable |
| unit_cost | NUMERIC(12,2) | Nullable, CHECK >= 0 |
| lead_time_days | INTEGER | Nullable, CHECK >= 0 |
| is_preferred | BOOLEAN | Default false |

Primary Key: `(supplier_id, product_id)`

### 8) bundle_components
| Column | Type | Constraints |
|---|---|---|
| bundle_product_id | BIGINT | FK -> products(id), Not Null |
| component_product_id | BIGINT | FK -> products(id), Not Null |
| quantity_required | INTEGER | Not Null, CHECK > 0 |

Primary Key: `(bundle_product_id, component_product_id)`

Important Rules:
- `bundle_product_id` must refer to a product with type `BUNDLE`
- A product cannot be a component of itself

## Relationships Summary
- Company 1 -> many Warehouses
- Company 1 -> many Products
- Company 1 -> many Suppliers
- Product many <-> many Warehouse through Inventory
- Product 1 -> many Inventory Transactions
- Supplier many <-> many Product through supplier_products
- Bundle Product many <-> many Component Products through bundle_components

## Missing Requirements / Questions for Product Team
### Product ownership / tenancy
1. Is SKU truly unique across the entire platform, or only within a company?
2. Can one product belong to multiple companies, or is each product company-specific?

### Inventory behavior
3. Can inventory go negative for backorders?
4. Should reserved stock and available stock be tracked separately?
5. Do we need stock transfers between warehouses as first-class operations?
6. Do we need lot / batch / expiry tracking?

### Bundle behavior
7. Are bundles virtual only, or can bundles also be physically stocked?
8. When bundle inventory changes, should component inventory automatically decrease?
9. Can nested bundles exist?

### Supplier behavior
10. Can the same supplier serve multiple companies?
11. Do we need supplier purchase prices over time?
12. Do we need purchase order tables in the future?

### Auditing / operations
13. Who performed an inventory change? Do we need `created_by` / user tracking?
14. Should inventory transactions be immutable?
15. Do we need soft delete for products, warehouses, or suppliers?

### Pricing / localization
16. Is product price stored in one currency or multiple currencies?
17. Does price include tax or exclude tax?

## Design Decisions and Justification
### 1) Separate `products` from `inventory`
Product master data is separate from warehouse-specific stock because a product can exist in multiple warehouses.

### 2) Use `inventory` for current state and `inventory_transactions` for history
- `inventory` = fast current snapshot
- `inventory_transactions` = full audit trail

This balances performance and traceability.

### 3) Use `bundle_components` for bundles
A bundle is represented as a product, and its contents are defined in a separate mapping table.

### 4) Use many-to-many mapping for suppliers and products
A supplier can provide multiple products, and a product can come from multiple suppliers.

### 5) Add uniqueness and check constraints
Important constraints:
- unique SKU
- unique `(product_id, warehouse_id)` in inventory
- non-negative price
- non-negative stock
- no self-reference in bundles

These protect the database from invalid states.

## Recommended Indexes
```sql
CREATE INDEX idx_warehouses_company_id ON warehouses(company_id);
CREATE INDEX idx_products_company_id ON products(company_id);
CREATE INDEX idx_inventory_product_id ON inventory(product_id);
CREATE INDEX idx_inventory_warehouse_id ON inventory(warehouse_id);
CREATE INDEX idx_inventory_tx_product_warehouse ON inventory_transactions(product_id, warehouse_id);
CREATE INDEX idx_suppliers_company_id ON suppliers(company_id);
CREATE INDEX idx_bundle_components_component_product_id ON bundle_components(component_product_id);
```

## Scalability Considerations
1. The schema supports multiple companies cleanly.
2. Inventory history is stored separately, which helps scale audit logging.
3. Bundle definitions are normalized and reusable.
4. Supplier relationships are flexible for future procurement features.
5. Constraints and indexes improve consistency and query performance.
6. This design can later support purchase orders, stock transfers, reservation systems, batch/lot tracking, and user audit trails.

## Final Summary
This schema is designed to be production-friendly, normalized, and scalable. It supports:
- multi-company operations
- multiple warehouses per company
- multi-warehouse inventory per product
- inventory history tracking
- supplier-product relationships
- bundle product definitions

At the same time, I identified key missing requirements around SKU scope, negative inventory, bundle behavior, and supplier/business rules that should be clarified before final implementation.
