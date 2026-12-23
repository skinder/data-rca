"""Check that each planted fault is present, and visible in the way the scenario describes."""
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "evals"))
from scenarios import SCENARIOS, build  # noqa: E402


class ScenarioTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.db = {name: sqlite3.connect(build(name, os.path.join(cls.temp.name, name))) for name in SCENARIOS}

    @classmethod
    def tearDownClass(cls):
        for connection in cls.db.values():
            connection.close()
        cls.temp.cleanup()

    def rows(self, name, sql):
        return self.db[name].execute(sql).fetchall()

    def test_app_version(self):
        faulty = self.rows("app_version", "SELECT DISTINCT device_type, app_version FROM fct_purchases WHERE amount = 0")
        self.assertEqual(faulty, [("android", "5.2.0")])
        change = dict(self.rows("app_version", """
            SELECT region, SUM(CASE WHEN event_date >= '2025-03-10' THEN amount ELSE 0 END)
                 / SUM(CASE WHEN event_date < '2025-03-10' THEN amount ELSE 0 END)
            FROM fct_purchases WHERE event_date BETWEEN '2025-03-03' AND '2025-03-16' GROUP BY region"""))
        self.assertEqual(min(change, key=change.get), "BR")

    def test_duplicate_load(self):
        self.assertEqual(self.rows("duplicate_load", """
            SELECT DISTINCT order_date, copies FROM (
              SELECT order_date, COUNT(*) AS copies FROM fct_orders GROUP BY order_id, order_date) WHERE copies > 1"""),
            [("2025-03-12", 2)])
        self.assertEqual(self.rows("duplicate_load", "SELECT scheduled_for FROM job_runs WHERE attempt = 2"),
                         [("2025-03-13 01:00:00",)])

    def test_time_zone(self):
        gaps = [gap for gap, in self.rows("time_zone", """
            SELECT r.total / b.total - 1 FROM
              (SELECT sales_date AS d, SUM(revenue) AS total FROM rpt_daily_sales GROUP BY 1) r JOIN
              (SELECT invoice_date AS d, SUM(amount) AS total FROM billing_invoices GROUP BY 1) b ON r.d = b.d
            WHERE r.d BETWEEN '2025-03-03' AND '2025-03-16'""")]
        self.assertGreater(max(gaps), .1)
        self.assertLess(min(gaps), -.05)
        (dashboard,), = self.rows("time_zone", "SELECT SUM(revenue) FROM rpt_daily_sales")
        (billing,), = self.rows("time_zone", "SELECT SUM(amount) FROM billing_invoices")
        self.assertAlmostEqual(dashboard, billing, places=0)

    def test_stale_table(self):
        self.assertEqual(self.rows("stale_table", "SELECT MAX(order_date) FROM orders"), [("2025-03-09",)])
        self.assertEqual(self.rows("stale_table", "SELECT MAX(order_date) FROM src_orders"), [("2025-03-16",)])
        self.assertEqual(self.rows("stale_table", """
            SELECT MIN(started_at), COUNT(*), GROUP_CONCAT(DISTINCT state) FROM job_runs WHERE rows_written = 0"""),
            [("2025-03-11 01:00:00", 7, "success")])


if __name__ == "__main__":
    unittest.main()
