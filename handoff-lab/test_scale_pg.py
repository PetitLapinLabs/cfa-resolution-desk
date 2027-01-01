import os
import unittest
from collections import Counter

try:
    import scale_pg as scale
except ModuleNotFoundError as exc:
    if exc.name != "psycopg":
        raise
    raise unittest.SkipTest("psycopg is not installed") from exc


class PureTests(unittest.TestCase):
    def test_plan(self):
        self.assertEqual(scale.plan(0), (0, 0, "eligible"))
        self.assertEqual(scale.plan(1), (1, 0, "revoked"))
        self.assertEqual(scale.plan(4), (0, 1, "revoked"))
        rows = [scale.plan(i) for i in range(10000)]
        self.assertEqual(len({r[:2] for r in rows}), 10000)
        self.assertEqual(Counter(r[2] for r in rows),
                         {k: 1000 for k in scale.KINDS})
        self.assertEqual({t for t, o, _ in rows if o == 0}, set(range(4)))

    def test_percentiles(self):
        self.assertIsNone(scale.percentile([], 95))
        self.assertEqual(scale.percentile([9], 99), 9)
        self.assertEqual(scale.percentile([4, 1, 3, 2], 50), 2)
        for p in (50, 95, 99):
            self.assertEqual(scale.percentile(list(range(100, 0, -1)), p), p)

    def test_invalid_arguments(self):
        for n, w in ((0, 4), (-1, 1), (100001, 4), (64, 0), (64, 2), (64, 9)):
            with self.subTest(cases=n, workers=w):
                with self.assertRaises(ValueError):
                    scale.run(n, w)


@unittest.skipUnless(os.environ.get("CFA_TEST_DSN"), "CFA_TEST_DSN absent")
class PostgreSQLTests(unittest.TestCase):
    def test_workers_and_replay(self):
        for n, w in ((64, 1), (128, 4), (128, 8)):
            with self.subTest(cases=n, workers=w):
                try:
                    report = scale.run(n, w)
                    with scale.connect(report["schema"]) as c:
                        reused = c.execute("""SELECT count(DISTINCT tenant)
                            FROM obligation WHERE obligation=0""").fetchone()[0]
                        replay = c.execute("""SELECT q.tenant,q.obligation,count(*),
                            count(DISTINCT q.request),
                            count(*) FILTER (WHERE d.outcome='PAY'),
                            count(DISTINCT e.job),max(e.cents)
                            FROM queue q JOIN decision d ON d.job=q.id
                            LEFT JOIN effect e ON (e.tenant,e.obligation)=(q.tenant,q.obligation)
                            GROUP BY q.tenant,q.obligation
                            ORDER BY q.obligation,q.tenant""").fetchall()
                except Exception as exc:
                    self.fail(type(exc).__name__)
                eligible = sum((i//4 + i%4) % 10 == 0 for i in range(n))
                settled = sum((i//4 + i%4) % 10 == 4 for i in range(n))
                self.assertTrue(report["ok"], report)
                self.assertEqual(report["errors"], [])
                self.assertEqual(report["actual"], report["planned"])
                self.assertEqual(report["actual"]["jobs"], 3*n)
                self.assertEqual(report["actual"]["effects"], eligible)
                self.assertEqual(report["observed"]["closed"], eligible + settled)
                self.assertEqual(report["observed"]["unresolved"], n-eligible-settled)
                self.assertEqual(report["observed"]["scope_mismatches"], 0)
                self.assertEqual(report["latency_count"], 3*n)
                self.assertEqual(report["outcomes"], {
                    "PAY": eligible, "CLOSE": 2*eligible + 3*settled,
                    "HOLD": 3*(n-eligible-settled)})
                self.assertEqual(reused, 4)
                self.assertEqual(len(replay), n)
                for i, row in enumerate(replay):
                    pay = int((i//4 + i%4) % 10 == 0)
                    self.assertEqual(row, (i%4, i//4, 3, 2, pay, pay, 30 if pay else None))


if __name__ == "__main__":
    unittest.main()
