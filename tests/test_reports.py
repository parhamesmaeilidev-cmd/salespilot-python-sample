import unittest

from salespilot import (
    add_product,
    cancel_order,
    connect,
    create_order,
    initialize,
    low_stock_products,
    sales_summary,
)


class ReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.connection = connect()
        initialize(self.connection)
        add_product(
            self.connection,
            sku="TEA-100",
            name="Tea 100g",
            price_cents=1000,
            stock=20,
            reorder_point=5,
        )
        add_product(
            self.connection,
            sku="RICE-1KG",
            name="Rice 1kg",
            price_cents=3000,
            stock=3,
            reorder_point=4,
        )

    def tearDown(self) -> None:
        self.connection.close()

    def test_sales_summary_uses_date_range_and_excludes_cancelled_orders(self) -> None:
        create_order(
            self.connection,
            customer_name="First Customer",
            items=[("TEA-100", 2)],
            created_at="2026-12-20T09:00:00+00:00",
        )
        cancelled = create_order(
            self.connection,
            customer_name="Cancelled Customer",
            items=[("RICE-1KG", 1)],
            created_at="2026-12-27T09:00:00+00:00",
        )
        cancel_order(self.connection, cancelled.order_id)
        create_order(
            self.connection,
            customer_name="Recent Customer",
            items=[("TEA-100", 1), ("RICE-1KG", 1)],
            created_at="2026-12-28T09:00:00+00:00",
        )

        summary = sales_summary(
            self.connection,
            since="2026-12-21T00:00:00+00:00",
            until="2026-12-29T00:00:00+00:00",
        )

        self.assertEqual(summary.order_count, 1)
        self.assertEqual(summary.units_sold, 2)
        self.assertEqual(summary.revenue_cents, 4000)

    def test_low_stock_products_include_suggested_quantity(self) -> None:
        create_order(
            self.connection,
            customer_name="Sample Customer",
            items=[("TEA-100", 16)],
        )

        products = low_stock_products(self.connection)

        self.assertEqual([product.sku for product in products], ["RICE-1KG", "TEA-100"])
        self.assertEqual(products[0].suggested_order_quantity, 5)
        self.assertEqual(products[1].stock, 4)
        self.assertEqual(products[1].suggested_order_quantity, 6)

    def test_empty_sales_summary_is_zero_not_none(self) -> None:
        summary = sales_summary(
            self.connection,
            since="2030-01-01T00:00:00+00:00",
        )

        self.assertEqual(summary.order_count, 0)
        self.assertEqual(summary.units_sold, 0)
        self.assertEqual(summary.revenue_cents, 0)


if __name__ == "__main__":
    unittest.main()
