# Data contract: Meridian Case Intake Workbench

One page that says what a record must look like to enter the Workbench. The code in `src/meridian_workbench/contracts.py` enforces it. If this page and the code disagree, the code is wrong or this page is out of date. Fix whichever is wrong.

| Rule | Cases (`cases.csv`) | Shipments | Inventory |
|---|---|---|---|
| Grain | One row per `case_id`, once per batch | One row per `order_id` | One row per `order_id` |
| Required fields | case_id, order_id, order_status, promised_date | order_id, carrier, shipment_status, last_scan_date | order_id, sku, units_on_hand, unit_value |
| Pattern | `case_id` is `C-` and four digits; `order_id` is `O-` and four digits | none | `sku` is `SKU-` and three digits |
| Allowed values | order_status is PROCESSING, SHIPPED, DELIVERED or CANCELLED | none | none |
| Dates and ranges | promised_date from 2020-01-01 to 2035-12-31 | last_scan_date in the same range | units_on_hand 0 to 100000; unit_value 0 or more with two decimals |
| Freshness | none | The newest last_scan_date is at most 14 days before the batch date, or the report says STALE | none |
| Reconciliation | accepted + quarantined = rows read | same | same |

A record that breaks a rule is quarantined, with a category and a reason. The category is MALFORMED when the text cannot be read, and CONTRACT when it can be read but breaks this page.
