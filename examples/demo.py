"""Run a tiny end-to-end SalesPilot sample with fictional data."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from salespilot import (  # noqa: E402
    add_product,
    connect,
    create_order,
    initialize,
    low_stock_products,
    sales_summary,
)


def money(cents: int) -> str:
    dollars, remainder = divmod(cents, 100)
    return f"${dollars:,}.{remainder:02d}"


def main() -> None:
    connection = connect()
    initialize(connection)

    add_product(
        connection,
        sku="TEA-100",
        name="Tea 100g",
        price_cents=1299,
        stock=8,
        reorder_point=5,
    )
    add_product(
        connection,
        sku="RICE-1KG",
        name="Rice 1kg",
        price_cents=3499,
        stock=6,
        reorder_point=4,
    )

    result = create_order(
        connection,
        customer_name="Sample Customer",
        items=[("TEA-100", 4), ("RICE-1KG", 1)],
        created_at="2026-12-28T09:00:00+00:00",
    )
    summary = sales_summary(connection, since="2026-12-01T00:00:00+00:00")
    restock = low_stock_products(connection)
    connection.close()

    print(f"Created {result.invoice_number} for {money(result.total_cents)}")
    print(
        "Sales summary: "
        f"{summary.order_count} order, {summary.units_sold} units, "
        f"{money(summary.revenue_cents)} revenue"
    )
    print("Needs restocking:")
    for product in restock:
        print(
            f"- {product.sku}: {product.stock} left, "
            f"suggested order {product.suggested_order_quantity}"
        )


if __name__ == "__main__":
    main()
