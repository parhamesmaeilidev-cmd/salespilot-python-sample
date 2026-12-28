# SalesPilot | Order processing in Python and SQLite

[![Python tests](https://github.com/parhamesmaeilidev-cmd/salespilot-python-sample/actions/workflows/tests.yml/badge.svg)](https://github.com/parhamesmaeilidev-cmd/salespilot-python-sample/actions/workflows/tests.yml)

**What happens when two buyers try to buy the last item?** This runnable example uses two SQLite connections to test that one sale succeeds, the other sees an empty shelf, and only one invoice is issued.

This is an independent implementation of selected SalesPilot workflows, not an excerpt from the private desktop app. It uses its own five-table schema. The [browser showcase](https://parhamesmaeilidev-cmd.github.io/salespilot/#demo) uses fictional data and does not run this Python code.

[Order logic](salespilot/orders.py) · [Transaction helper](salespilot/database.py) · [Failure and concurrency tests](tests/test_integrity.py)

## What this sample shows

- Transactional order creation with `BEGIN IMMEDIATE`, commit, and rollback
- Stock checks that merge duplicate SKUs before validating availability
- Invoice creation in the same transaction as the order
- Unit-price snapshots, so later product price changes do not rewrite old orders
- Order cancellation that restocks items exactly once
- Revision history written in the same transaction as the change it describes
- Sales summaries that exclude cancelled orders
- Low-stock reporting with a simple suggested reorder quantity
- Integer-cent money handling instead of floating-point totals
- SQLite foreign keys and `CHECK` constraints
- Standard-library `unittest` coverage for success, rollback, and edge cases

## Project structure

```text
salespilot/
  database.py   SQLite connection, schema, and product helpers
  orders.py     Transactional order creation and cancellation
  reports.py    Sales summary and low-stock queries
  history.py    Revision-history helpers
examples/
  demo.py       Small end-to-end example with fictional data
tests/
  test_orders.py
  test_reports.py
  test_history.py
  test_integrity.py
```

## Run the demo

Requires Python 3.10 or newer. There are no third-party dependencies.

```bash
python examples/demo.py
```

Expected output:

```text
Created INV-000001 for $86.95
Sales summary: 1 order, 5 units, $86.95 revenue
Needs restocking:
- TEA-100: 4 left, suggested order 6
```

## Run the tests

```bash
python -m unittest discover -s tests -v
```

Run both commands from the repository root. The demo runs in memory. The concurrency test creates a temporary database and removes it on exit. The 24 tests include:

- Two independent buyers competing for one unit
- A simulated invoice failure after stock has changed, followed by a successful retry
- A history failure after invoice creation and a separate failure during cancellation

- Creating an order updates stock and creates its invoice
- Duplicate SKUs cannot bypass the stock check
- Insufficient stock rolls back the order, items, invoice, stock, and history
- Unknown products roll back without changing stock
- Cancelling an order restocks it once and records both revisions
- Sales reports exclude cancelled orders
- Low-stock suggestions are calculated from each product's reorder point

## Database relationships

| Table | Responsibility |
| --- | --- |
| `products` | Current price, available units and reorder threshold by SKU |
| `orders` | One customer, timestamp, status and total per sale |
| `order_items` | Links orders to products; one line per order and SKU, with the original price |
| `invoices` | Unique order reference and invoice number; retained after cancellation |
| `revision_history` | Application-level event references by entity type and ID, not a foreign key |

## Design decisions

### One transaction per business action

Creating an order writes to `orders`, `order_items`, `products`, `invoices`,
and `revision_history`. If any step fails, the transaction rolls back so the
database never contains an invoice without stock movement, or reduced stock
without an order.

### Prices are snapshotted

Each `order_items` row stores the unit price at purchase time. Changing a
product price later does not change historical order totals or reports.

### Money is stored in cents

Prices and totals are integers. Formatting into dollars happens only at the
presentation layer, which avoids floating-point rounding in stored totals.

### Cancellation is explicit

A cancelled order remains in the database for auditability, its stock is
returned, and reports exclude it. Trying to cancel it again raises an error
instead of restocking the same items twice.

## Scope and limitations

- Use consistent UTC timestamps such as `2026-12-28T09:00:00+00:00` for text-based time comparisons. Report windows include the start but exclude the end.
- SQLite serializes writes. Long-running locks may time out. This example does not implement automatic retries, payments, tax compliance or a graphical interface.
- Use a fresh database, never a desktop SalesPilot workspace. The schemas are not interchangeable.

Developed by [Parham Esmaeili](https://parhamesmaeilidev-cmd.github.io/) with AI assistance. Provided for technical evaluation under the [included license](LICENSE).
