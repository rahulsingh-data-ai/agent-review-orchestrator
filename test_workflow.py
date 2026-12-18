import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from queue_store import connect, review, retry, submit, work_one


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"state.sqlite"
        self.db = connect(self.path)
        self.addCleanup(self.db.close)

    def item(self, number):
        return self.db.execute("SELECT * FROM incidents WHERE id=?",(number,)).fetchone()

    def test_persistent_review_and_memory(self):
        first = submit(self.db,"north-inventory","Missing feed")
        work_one(self.db)
        self.assertEqual(self.item(first)["state"],"awaiting_review")
        other = connect(self.path)
        try:
            review(other, first, "reject", "Contact the regional owner first")
        finally:
            other.close()
        with self.assertRaises(ValueError):
            review(self.db,first,"approve","duplicate")
        second = submit(self.db,"north-inventory","Missing again")
        work_one(self.db)
        self.assertIn("Contact the regional owner first", self.item(second)["proposal"])

    def test_expired_lease_and_clean_close(self):
        number = submit(self.db,"daily-orders","Confirm totals")
        with self.db:
            self.db.execute("UPDATE incidents SET state='running',token='lost',expires=0 WHERE id=?",(number,))
        work_one(self.db)
        self.assertEqual(self.item(number)["state"],"closed")
        self.assertIsNone(work_one(self.db))

    def test_invalid_planner_retry(self):
        number = submit(self.db,"west-ledger","Compare totals")
        with patch("agents.route_incident", side_effect=ValueError("invalid")):
            work_one(self.db)
        self.assertEqual(self.item(number)["state"],"failed")
        retry(self.db,number)
        work_one(self.db)
        self.assertIn("Compare warehouse keys", self.item(number)["proposal"])
