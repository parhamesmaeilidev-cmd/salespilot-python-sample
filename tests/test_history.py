import unittest

from salespilot import connect, initialize
from salespilot.history import list_revisions, record_revision


class HistoryTests(unittest.TestCase):
    def test_revisions_are_returned_in_order(self) -> None:
        connection = connect()
        initialize(connection)
        try:
            record_revision(
                connection,
                entity_type="product",
                entity_id="TEA-100",
                action="price_changed",
                details="Price changed from 1200 to 1299 cents",
                created_at="2026-12-28T09:00:00+00:00",
            )
            record_revision(
                connection,
                entity_type="product",
                entity_id="TEA-100",
                action="stock_adjusted",
                details="Stock adjusted after a manual count",
                created_at="2026-12-28T10:00:00+00:00",
            )

            revisions = list_revisions(
                connection,
                entity_type="product",
                entity_id="TEA-100",
            )

            self.assertEqual(
                [row["action"] for row in revisions],
                ["price_changed", "stock_adjusted"],
            )
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
