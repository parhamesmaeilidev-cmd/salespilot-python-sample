"""SQLite schema and small product helpers for the SalesPilot sample.

Money is stored as integer cents. That avoids floating-point rounding in
order and invoice totals.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from contextlib import contextmanager
from collections.abc import Iterator

MAX_INT = 2**63 - 1


SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    sku TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
    stock INTEGER NOT NULL CHECK (stock >= 0),
    reorder_point INTEGER NOT NULL DEFAULT 0 CHECK (reorder_point >= 0)
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_name TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('confirmed', 'cancelled')),
    total_cents INTEGER NOT NULL CHECK (total_cents >= 0),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS order_items (
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    sku TEXT NOT NULL REFERENCES products(sku),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_cents INTEGER NOT NULL CHECK (unit_price_cents >= 0),
    PRIMARY KEY (order_id, sku)
);

CREATE TABLE IF NOT EXISTS invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL UNIQUE REFERENCES orders(id) ON DELETE CASCADE,
    invoice_number TEXT NOT NULL UNIQUE,
    total_cents INTEGER NOT NULL CHECK (total_cents >= 0),
    issued_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS revision_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    action TEXT NOT NULL,
    details TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_orders_created_at
    ON orders(created_at);

CREATE INDEX IF NOT EXISTS idx_revision_history_entity
    ON revision_history(entity_type, entity_id);
"""


def connect(path: str | Path = ":memory:") -> sqlite3.Connection:
    """Open a SQLite connection configured for explicit transactions."""

    connection = sqlite3.connect(path, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize(connection: sqlite3.Connection) -> None:
    """Create the sample schema if it does not already exist."""

    if connection.in_transaction:
        raise RuntimeError("Initialize before starting a transaction")
    connection.executescript(SCHEMA)


@contextmanager
def write_transaction(connection: sqlite3.Connection) -> Iterator[None]:
    """Acquire the writer lock before reading inventory; never own a caller's work."""
    if connection.in_transaction:
        raise RuntimeError("Nested transactions are not supported")
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield
        connection.execute("COMMIT")
    except BaseException:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise


def add_product(
    connection: sqlite3.Connection,
    *,
    sku: str,
    name: str,
    price_cents: int,
    stock: int,
    reorder_point: int = 0,
) -> None:
    """Insert a product, rejecting values that would make reports ambiguous."""

    if not isinstance(sku, str) or not sku.strip():
        raise ValueError("sku must be non-empty text")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("name must be non-empty text")
    sku, name = sku.strip(), name.strip()
    for label, value in (("price_cents", price_cents), ("stock", stock),
                         ("reorder_point", reorder_point)):
        if type(value) is not int or not 0 <= value <= MAX_INT:
            raise ValueError(f"{label} must be a non-negative SQLite integer")

    connection.execute(
        """
        INSERT INTO products (sku, name, price_cents, stock, reorder_point)
        VALUES (?, ?, ?, ?, ?)
        """,
        (sku, name, price_cents, stock, reorder_point),
    )


def get_product(connection: sqlite3.Connection, sku: str) -> sqlite3.Row | None:
    """Return one product by SKU, or ``None`` when it does not exist."""

    return connection.execute(
        "SELECT sku, name, price_cents, stock, reorder_point FROM products WHERE sku = ?",
        (sku,),
    ).fetchone()
