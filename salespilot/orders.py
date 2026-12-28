"""Transactional order creation and cancellation.

An order is not just an ``orders`` row. Creating one also reserves stock,
snapshots each unit price, creates an invoice, and writes revision history.
Those writes belong in one transaction: if any item cannot be fulfilled,
none of them should remain in the database.
"""

from __future__ import annotations

import sqlite3
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from .database import MAX_INT, write_transaction
from .history import record_revision, utc_now_iso


class UnknownProduct(LookupError):
    """Raised when an order references a SKU that is not in stock records."""


class InsufficientStock(ValueError):
    """Raised when at least one ordered item cannot be fulfilled."""

    def __init__(self, sku: str, requested: int, available: int) -> None:
        self.sku = sku
        self.requested = requested
        self.available = available
        super().__init__(
            f"insufficient stock for {sku}: requested {requested}, available {available}"
        )


@dataclass(frozen=True)
class OrderResult:
    order_id: int
    invoice_id: int
    invoice_number: str
    total_cents: int


def _normalise_items(items: Iterable[tuple[str, int]]) -> dict[str, int]:
    """Merge duplicate SKUs and validate quantities before opening a transaction."""

    quantities: Counter[str] = Counter()
    for sku, quantity in items:
        if not isinstance(sku, str) or not sku.strip():
            raise ValueError("each item needs a non-empty SKU")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("each quantity must be a positive integer")
        quantities[sku.strip()] += quantity

    if not quantities:
        raise ValueError("an order needs at least one item")
    return dict(quantities)


def create_order(
    connection: sqlite3.Connection,
    *,
    customer_name: str,
    items: Iterable[tuple[str, int]],
    created_at: str | None = None,
) -> OrderResult:
    """Create an order, invoice, stock changes, and history atomically.

    ``items`` contains ``(sku, quantity)`` pairs. Duplicate SKUs are merged,
    so ordering the same product twice cannot bypass the stock check.
    """

    if not isinstance(customer_name, str) or not customer_name.strip():
        raise ValueError("customer_name must not be empty")

    customer_name = customer_name.strip()
    quantities = _normalise_items(items)
    timestamp = created_at or utc_now_iso()

    with write_transaction(connection):
        products: dict[str, sqlite3.Row] = {}
        for sku, quantity in quantities.items():
            product = connection.execute(
                "SELECT sku, name, price_cents, stock FROM products WHERE sku = ?",
                (sku,),
            ).fetchone()
            if product is None:
                raise UnknownProduct(f"unknown product SKU: {sku}")
            if quantity > product["stock"]:
                raise InsufficientStock(sku, quantity, int(product["stock"]))
            products[sku] = product

        total_cents = sum(
            quantities[sku] * int(products[sku]["price_cents"]) for sku in quantities
        )

        if total_cents > MAX_INT:
            raise ValueError("Order total exceeds SQLite integer range")

        order_cursor = connection.execute(
            """
            INSERT INTO orders (customer_name, status, total_cents, created_at)
            VALUES (?, 'confirmed', ?, ?)
            """,
            (customer_name, total_cents, timestamp),
        )
        order_id = int(order_cursor.lastrowid)
        invoice_number = f"INV-{order_id:06d}"

        for sku, quantity in quantities.items():
            unit_price_cents = int(products[sku]["price_cents"])
            connection.execute(
                """
                INSERT INTO order_items
                    (order_id, sku, quantity, unit_price_cents)
                VALUES (?, ?, ?, ?)
                """,
                (order_id, sku, quantity, unit_price_cents),
            )

            # The stock condition is repeated in the UPDATE as a final guard.
            # If it ever fails, the whole transaction is rolled back below.
            stock_cursor = connection.execute(
                "UPDATE products SET stock = stock - ? WHERE sku = ? AND stock >= ?",
                (quantity, sku, quantity),
            )
            if stock_cursor.rowcount != 1:
                available = int(products[sku]["stock"])
                raise InsufficientStock(sku, quantity, available)

        invoice_cursor = connection.execute(
            """
            INSERT INTO invoices (order_id, invoice_number, total_cents, issued_at)
            VALUES (?, ?, ?, ?)
            """,
            (order_id, invoice_number, total_cents, timestamp),
        )
        invoice_id = int(invoice_cursor.lastrowid)

        item_summary = ", ".join(
            f"{sku} x{quantity}" for sku, quantity in sorted(quantities.items())
        )
        record_revision(
            connection,
            entity_type="order",
            entity_id=order_id,
            action="created",
            details=f"Created order for {customer_name}: {item_summary}",
            created_at=timestamp,
        )


    return OrderResult(
        order_id=order_id,
        invoice_id=invoice_id,
        invoice_number=invoice_number,
        total_cents=total_cents,
    )


def cancel_order(
    connection: sqlite3.Connection,
    order_id: int,
    *,
    cancelled_at: str | None = None,
) -> None:
    """Cancel a confirmed order and return its items to stock atomically."""

    if type(order_id) is not int or not 1 <= order_id <= MAX_INT:
        raise ValueError("Invalid order ID")
    timestamp = cancelled_at or utc_now_iso()

    with write_transaction(connection):
        order = connection.execute(
            "SELECT id, status FROM orders WHERE id = ?",
            (order_id,),
        ).fetchone()
        if order is None:
            raise LookupError(f"unknown order id: {order_id}")
        if order["status"] == "cancelled":
            raise ValueError(f"order {order_id} is already cancelled")

        items = connection.execute(
            "SELECT sku, quantity FROM order_items WHERE order_id = ? ORDER BY sku",
            (order_id,),
        ).fetchall()

        for item in items:
            quantity = int(item["quantity"])
            updated = connection.execute(
                "UPDATE products SET stock = stock + ? WHERE sku = ? AND stock <= ?",
                (quantity, item["sku"], MAX_INT - quantity),
            )
            if updated.rowcount != 1:
                raise OverflowError("Restock exceeds SQLite integer range")

        connection.execute(
            "UPDATE orders SET status = 'cancelled' WHERE id = ?",
            (order_id,),
        )
        item_summary = ", ".join(
            f"{item['sku']} x{item['quantity']}" for item in items
        )
        record_revision(
            connection,
            entity_type="order",
            entity_id=order_id,
            action="cancelled",
            details=f"Cancelled order and restocked: {item_summary}",
            created_at=timestamp,
        )
