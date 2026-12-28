import sqlite3
import unittest

from salespilot import (
    InsufficientStock,
    UnknownProduct,
    add_product,
    cancel_order,
    connect,
    create_order,
    get_product,
    initialize,
)
from salespilot.history import list_revisions


class OrderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.connection = connect()
        initialize(self.connection)
        add_product(
            self.connection,
            sku="TEA-100",
            name="Tea 100g",
            price_cents=1299,
            stock=10,
            reorder_point=3,
        )
        add_product(
            self.connection,
            sku="RICE-1KG",
            name="Rice 1kg",
            price_cents=3499,
            stock=4,
            reorder_point=2,
        )

    def tearDown(self) -> None:
        self.connection.close()

    def count(self, table: str) -> int:
        return int(self.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])

    def test_create_order_updates_stock_and_creates_invoice(self) -> None:
        result = create_order(
            self.connection,
            customer_name="Sample Customer",
            items=[("TEA-100", 2), ("RICE-1KG", 1)],
            created_at="2026-12-28T09:00:00+00:00",
        )

        self.assertEqual(result.total_cents, 2 * 1299 + 3499)
        self.assertEqual(result.invoice_number, "INV-000001")
        self.assertEqual(get_product(self.connection, "TEA-100")["stock"], 8)
        self.assertEqual(get_product(self.connection, "RICE-1KG")["stock"], 3)
        self.assertEqual(self.count("orders"), 1)
        self.assertEqual(self.count("order_items"), 2)
        self.assertEqual(self.count("invoices"), 1)

    def test_duplicate_skus_are_merged_before_stock_check(self) -> None:
        with self.assertRaises(InsufficientStock):
            create_order(
                self.connection,
                customer_name="Sample Customer",
                items=[("RICE-1KG", 3), ("RICE-1KG", 2)],
            )

        self.assertEqual(get_product(self.connection, "RICE-1KG")["stock"], 4)
        self.assertEqual(self.count("orders"), 0)

    def test_insufficient_stock_rolls_back_everything(self) -> None:
        with self.assertRaises(InsufficientStock) as raised:
            create_order(
                self.connection,
                customer_name="Sample Customer",
                items=[("TEA-100", 2), ("RICE-1KG", 99)],
            )

        self.assertEqual(raised.exception.sku, "RICE-1KG")
        self.assertEqual(raised.exception.requested, 99)
        self.assertEqual(raised.exception.available, 4)
        self.assertEqual(get_product(self.connection, "TEA-100")["stock"], 10)
        self.assertEqual(self.count("orders"), 0)
        self.assertEqual(self.count("order_items"), 0)
        self.assertEqual(self.count("invoices"), 0)
        self.assertEqual(self.count("revision_history"), 0)

    def test_unknown_product_rolls_back(self) -> None:
        with self.assertRaises(UnknownProduct):
            create_order(
                self.connection,
                customer_name="Sample Customer",
                items=[("TEA-100", 1), ("MISSING", 1)],
            )

        self.assertEqual(get_product(self.connection, "TEA-100")["stock"], 10)
        self.assertEqual(self.count("orders"), 0)

    def test_unit_price_is_snapshotted_on_the_order(self) -> None:
        result = create_order(
            self.connection,
            customer_name="Sample Customer",
            items=[("TEA-100", 1)],
        )
        self.connection.execute(
            "UPDATE products SET price_cents = 9999 WHERE sku = 'TEA-100'"
        )

        row = self.connection.execute(
            "SELECT unit_price_cents FROM order_items WHERE order_id = ?",
            (result.order_id,),
        ).fetchone()
        self.assertEqual(row["unit_price_cents"], 1299)

    def test_cancel_order_restocks_once_and_records_history(self) -> None:
        result = create_order(
            self.connection,
            customer_name="Sample Customer",
            items=[("TEA-100", 3)],
            created_at="2026-12-28T09:00:00+00:00",
        )

        cancel_order(
            self.connection,
            result.order_id,
            cancelled_at="2026-12-28T10:00:00+00:00",
        )

        self.assertEqual(get_product(self.connection, "TEA-100")["stock"], 10)
        status = self.connection.execute(
            "SELECT status FROM orders WHERE id = ?",
            (result.order_id,),
        ).fetchone()["status"]
        self.assertEqual(status, "cancelled")

        revisions = list_revisions(
            self.connection,
            entity_type="order",
            entity_id=result.order_id,
        )
        self.assertEqual([row["action"] for row in revisions], ["created", "cancelled"])

        with self.assertRaises(ValueError):
            cancel_order(self.connection, result.order_id)
        self.assertEqual(get_product(self.connection, "TEA-100")["stock"], 10)

    def test_invalid_quantities_are_rejected(self) -> None:
        for quantity in (0, -1, True):
            with self.subTest(quantity=quantity):
                with self.assertRaises(ValueError):
                    create_order(
                        self.connection,
                        customer_name="Sample Customer",
                        items=[("TEA-100", quantity)],
                    )

    def test_foreign_keys_are_enabled(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError):
            self.connection.execute(
                """
                INSERT INTO order_items
                    (order_id, sku, quantity, unit_price_cents)
                VALUES (999, 'TEA-100', 1, 1299)
                """
            )


if __name__ == "__main__":
    unittest.main()
