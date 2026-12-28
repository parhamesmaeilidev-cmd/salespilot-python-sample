"""Check durable business outcomes, including failures after writes have started."""
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

from salespilot import (
    InsufficientStock, add_product, cancel_order, connect, create_order,
    get_product, initialize, sales_summary,
)
from salespilot.database import MAX_INT


def seed(db, stock=3):
    initialize(db)
    add_product(db, sku='T', name='Tea', price_cents=100, stock=stock)


def buy(db, **overrides):
    fields = dict(customer_name='Demo', items=[('T', 1)])
    return create_order(db, **{**fields, **overrides})


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        self.db = connect()
        self.addCleanup(self.db.close)
        seed(self.db)

    def snapshot(self):
        tables = ('products', 'orders', 'order_items', 'invoices', 'revision_history')
        return {name: [tuple(r) for r in self.db.execute(f'SELECT * FROM {name} ORDER BY rowid')]
                for name in tables}

    def fail_at(self, table):
        # ABORT cancels only the current statement. The application must undo earlier writes.
        self.db.execute(f"""CREATE TEMP TRIGGER stop_write BEFORE INSERT ON {table}
                            BEGIN SELECT RAISE(ABORT, 'simulated failure'); END""")

    def check_rollback(self, action):
        before = self.snapshot()
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'simulated failure'):
            action()
        self.assertFalse(self.db.in_transaction)
        self.assertEqual(before, self.snapshot())

    def test_invoice_failure_restores_stock_and_allows_retry(self):
        self.fail_at('invoices')
        self.check_rollback(lambda: buy(self.db))
        self.db.execute('DROP TRIGGER stop_write')
        self.assertEqual(buy(self.db).total_cents, 100)

    def test_history_failure_removes_invoice(self):
        self.fail_at('revision_history')
        self.check_rollback(lambda: buy(self.db))

    def test_failed_cancellation_preserves_confirmed_order(self):
        order = buy(self.db)
        self.fail_at('revision_history')
        self.check_rollback(lambda: cancel_order(self.db, order.order_id))

    def test_outer_transaction_is_not_committed_or_rolled_back(self):
        self.db.execute('BEGIN')
        self.db.execute('UPDATE products SET stock=7')
        with self.assertRaises(RuntimeError):
            buy(self.db)
        self.assertTrue(self.db.in_transaction)
        self.assertEqual(get_product(self.db, 'T')['stock'], 7)
        self.db.rollback()
        self.assertEqual(get_product(self.db, 'T')['stock'], 3)

    def test_reject_fractional_and_boolean_product_fields(self):
        for key in ('stock', 'reorder_point', 'price_cents'):
            for value in (False, 1.5, -1, MAX_INT + 1):
                fields = dict(sku='X', name='Extra', stock=1, price_cents=1)
                fields[key] = value
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    add_product(self.db, **fields)

    def test_boolean_id_cannot_cancel_first_order(self):
        buy(self.db)
        with self.assertRaises(ValueError):
            cancel_order(self.db, True)
        self.assertEqual(get_product(self.db, 'T')['stock'], 2)

    def test_invalid_customer_rejected(self):
        for name in ('  ', None, 42):
            with self.subTest(name=name), self.assertRaises(ValueError):
                buy(self.db, customer_name=name)

    def test_total_overflow_leaves_inventory_unchanged(self):
        self.db.execute('UPDATE products SET price_cents=?', (MAX_INT,))
        before = self.snapshot()
        with self.assertRaises(ValueError):
            buy(self.db, items=[('T', 2)])
        self.assertEqual(self.snapshot(), before)

    def test_restock_overflow_preserves_order(self):
        order = buy(self.db)
        self.db.execute('UPDATE products SET stock=?', (MAX_INT,))
        before = self.snapshot()
        with self.assertRaises(OverflowError):
            cancel_order(self.db, order.order_id)
        self.assertEqual(self.snapshot(), before)

    def test_adjacent_reporting_windows_count_once(self):
        buy(self.db, created_at='2026-02-01T00:00:00+00:00')
        january = sales_summary(self.db, since='2026-01-01', until='2026-02-01')
        february = sales_summary(self.db, since='2026-02-01', until='2026-03-01')
        self.assertEqual((january.order_count, february.order_count), (0, 1))

    def test_whitespace_variants_merge_into_one_order_line(self):
        buy(self.db, items=[(' T ', 1), ('T', 2)])
        self.assertEqual(len(self.snapshot()['order_items']), 1)
        self.assertEqual(get_product(self.db, 'T')['stock'], 0)


class ConcurrentCheckoutTests(unittest.TestCase):
    def test_two_buyers_one_remaining_unit(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'race.sqlite3'
            with closing(connect(path)) as db:
                seed(db, stock=1)
            gate = Barrier(2, timeout=10)

            def attempt(name):
                with closing(connect(path)) as db:
                    gate.wait()
                    try:
                        buy(db, customer_name=name)
                    except InsufficientStock:
                        return 'sold out'
                    return 'confirmed'

            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(attempt, ['Alex', 'Sam']))
            self.assertCountEqual(results, ['confirmed', 'sold out'])
            with closing(connect(path)) as db:
                self.assertEqual(get_product(db, 'T')['stock'], 0)
                for table in ('orders', 'order_items', 'invoices', 'revision_history'):
                    self.assertEqual(db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0], 1)
