"""Small reporting queries used by the SalesPilot dashboard sample."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class SalesSummary:
    order_count: int
    units_sold: int
    revenue_cents: int


@dataclass(frozen=True)
class LowStockProduct:
    sku: str
    name: str
    stock: int
    reorder_point: int
    suggested_order_quantity: int


def sales_summary(
    connection: sqlite3.Connection,
    *,
    since: str,
    until: str | None = None,
) -> SalesSummary:
    """Summarise confirmed orders in an ISO-date/timestamp range.

    ``since`` is inclusive. ``until`` is exclusive, which makes adjacent
    reporting periods easy to combine without double-counting an order.
    Cancelled orders never contribute to revenue or units sold.
    """

    if until is None:
        row = connection.execute(
            """
            SELECT
                COUNT(DISTINCT o.id) AS order_count,
                COALESCE(SUM(oi.quantity), 0) AS units_sold,
                COALESCE(SUM(oi.quantity * oi.unit_price_cents), 0) AS revenue_cents
            FROM orders AS o
            LEFT JOIN order_items AS oi ON oi.order_id = o.id
            WHERE o.status = 'confirmed' AND o.created_at >= ?
            """,
            (since,),
        ).fetchone()
    else:
        row = connection.execute(
            """
            SELECT
                COUNT(DISTINCT o.id) AS order_count,
                COALESCE(SUM(oi.quantity), 0) AS units_sold,
                COALESCE(SUM(oi.quantity * oi.unit_price_cents), 0) AS revenue_cents
            FROM orders AS o
            LEFT JOIN order_items AS oi ON oi.order_id = o.id
            WHERE o.status = 'confirmed'
              AND o.created_at >= ?
              AND o.created_at < ?
            """,
            (since, until),
        ).fetchone()

    return SalesSummary(
        order_count=int(row["order_count"]),
        units_sold=int(row["units_sold"]),
        revenue_cents=int(row["revenue_cents"]),
    )


def low_stock_products(connection: sqlite3.Connection) -> list[LowStockProduct]:
    """Return products at or below their reorder point, most urgent first.

    The suggested quantity brings stock back to roughly twice the reorder
    point. It is a simple planning hint, not a purchasing decision.
    """

    rows = connection.execute(
        """
        SELECT sku, name, stock, reorder_point
        FROM products
        WHERE stock <= reorder_point
        ORDER BY (reorder_point - stock) DESC, sku
        """
    ).fetchall()

    return [
        LowStockProduct(
            sku=row["sku"],
            name=row["name"],
            stock=int(row["stock"]),
            reorder_point=int(row["reorder_point"]),
            suggested_order_quantity=max(
                int(row["reorder_point"]) * 2 - int(row["stock"]),
                0,
            ),
        )
        for row in rows
    ]
