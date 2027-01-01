import json
import unittest

from attempt_history import check, demo, loads


def fixture(*states):
    d = demo()
    o, h = d["owner"], d["host"]
    s = o["scope"]
    o["attempts"], h["attempts"] = [], []
    for n, state in enumerate(states, 1):
        a = dict(attempt=n, status="completed")
        job = dict(id="build", status=state)
        page = dict(scope=s, attempt=n, index=1, jobs=[job])
        o["attempts"].append(dict(a, page_count=1, job_count=1))
        h["attempts"].append(dict(a, scope=s, pages=[page]))
    return loads(json.dumps(d))


def acknowledge(d, n, job="build"):
    identity = dict(run="r1", attempt=n, job=job)
    d["owner"]["acknowledged"].append(identity)
    d["host"]["receipt"]["reviewed"].append(identity.copy())


class History(unittest.TestCase):
    def verify(self, d, reason=None):
        result = check(d)
        self.assertEqual(result["decision"],
                         "ESCALATE" if reason else "NO_NEW_OBJECTION")
        if reason:
            self.assertIn(reason, result["reasons"])
        self.assertEqual(result["decision"], check(d, native=True)["decision"])
        return result["adverse"]

    def test_complete_and_empty(self):
        self.verify(fixture("success"))
        self.verify(demo())

    def test_blocked_empty(self):
        d = demo()
        for source in d.values():
            source["attempts"][0]["status"] = "blocked"
        self.assertEqual(self.verify(d, "HEAD_NOT_COMPLETED"), [["r1", 1, None]])
        acknowledge(d, 1, None)
        self.verify(d, "HEAD_NOT_COMPLETED")

    def test_acknowledged_prior_blocked_empty(self):
        d = fixture("success", "success")
        d["owner"]["attempts"][0].update(status="blocked", page_count=0, job_count=0)
        d["host"]["attempts"][0].update(status="blocked", pages=[])
        acknowledge(d, 1, None)
        self.assertEqual(self.verify(d, "BLOCKED_EMPTY"), [["r1", 1, None]])

    def test_malformed_earlier_page_preserves_new_adverse(self):
        for malformed in ("page", "job"):
            with self.subTest(malformed=malformed):
                d = fixture("success", "failed")
                pages = d["host"]["attempts"][0]["pages"]
                if malformed == "page":
                    del pages[0]["index"]
                else:
                    del pages[0]["jobs"][0]["status"]
                self.assertEqual(self.verify(d, "INVALID_SHAPE"),
                                 [["r1", 2, "build"]])
                self.verify(d, "UNREVIEWED_ADVERSE")

    def test_missing_page_preserves_failure(self):
        d = fixture("failed", "success")
        d["host"]["attempts"][1]["pages"].clear()
        self.assertEqual(self.verify(d, "PAGE_INVENTORY"), [["r1", 1, "build"]])

    def test_duplicate_page_and_job(self):
        d = fixture("success")
        pages = d["host"]["attempts"][0]["pages"]
        pages.append(pages[0])
        self.verify(d, "DUPLICATE_PAGE")
        self.verify(d, "DUPLICATE_JOB")

    def test_scope(self):
        d = fixture("success")
        d["host"]["after"]["revision"] = "old"
        self.verify(d, "HEAD_CHANGED")
        d = fixture("success")
        d["host"]["attempts"][0]["pages"][0]["scope"]["run"] = "other"
        self.verify(d, "PAGE_SCOPE")

    def test_green_head(self):
        d = fixture("failed", "success")
        self.verify(d, "UNREVIEWED_ADVERSE")
        acknowledge(d, 1)
        self.verify(d)
        d["host"]["receipt"]["scope"]["revision"] = "old"
        self.verify(d, "RECEIPT_MISMATCH")

    def test_independent_failures(self):
        d = fixture("failed", "cancelled", "timed_out", "blocked", "success")
        acknowledge(d, 1)
        self.assertEqual(self.verify(d, "UNREVIEWED_ADVERSE"),
                         [["r1", n, "build"] for n in range(1, 5)])

    def test_manifest_and_gaps(self):
        d = fixture("success", "success")
        d["owner"]["attempts"][0]["job_count"] = 2
        self.verify(d, "JOB_COUNT")
        d["host"]["attempts"].pop(0)
        self.verify(d, "ATTEMPT_GAP")

    def test_receipt(self):
        d = fixture("failed", "success")
        acknowledge(d, 1)
        d["host"]["receipt"]["reviewed"].clear()
        self.verify(d, "RECEIPT_MISMATCH")
        d["host"]["receipt"] = None
        self.verify(d, "UNKNOWN_RECEIPT")

    def test_strict(self):
        with self.assertRaises(ValueError):
            loads('{"run":1,"run":2}')
        d = fixture("unknown")
        self.verify(d, "UNKNOWN_STATUS")
        d["owner"]["extra"] = True
        self.verify(d, "INVALID_SHAPE")


if __name__ == "__main__":
    unittest.main(verbosity=2)
