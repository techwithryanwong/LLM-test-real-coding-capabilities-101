import unittest

from reviews import db
from reviews.rounds import UnknownChart, create_round


def items(conn, number):
    return [dict(r) for r in conn.execute(
        "SELECT c.code, i.version, i.verdict, i.comment, i.answered_by, i.position FROM items i "
        "JOIN charts c ON c.id = i.chart_id JOIN rounds r ON r.id = i.round_id WHERE r.number = ? "
        "ORDER BY i.position", (number,))]


def notes(conn, code, kind=None):
    q = "SELECT n.kind, n.text, n.version, n.author FROM notes n JOIN charts c ON c.id = n.chart_id WHERE c.code = ?"
    rows = [dict(r) for r in conn.execute(q + " ORDER BY n.id", (code,))]
    return [r for r in rows if kind is None or r["kind"] == kind]


def rnd(conn, number):
    r = conn.execute("SELECT status, closed_at FROM rounds WHERE number = ?", (number,)).fetchone()
    return dict(r) if r else None


def counts(conn):
    return tuple(conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("rounds", "items", "notes"))


class HiddenGrader(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect()
        for code in ("C1", "C2", "C3", "C4"):
            db.add_chart(self.conn, code)

    def test_newer_version_answer_goes_to_the_thread(self):
        create_round(self.conn, ["C1"])
        db.answer(self.conn, 1, "C1", "changes", "use the house colours", by="Dana")
        db.publish(self.conn, "C1")
        create_round(self.conn, ["C1"])
        new = items(self.conn, 2)[0]
        self.assertEqual((new["version"], new["verdict"], new["comment"]), (2, None, None))
        cc = notes(self.conn, "C1", "client_comment")
        self.assertEqual([(n["text"], n["version"], n["author"]) for n in cc], [("use the house colours", 1, "Dana")])
        texts = [n["text"] for n in notes(self.conn, "C1", "status")]
        self.assertIn("Changes requested in round 1 (v1) before v2 was sent", texts)

    def test_labels_for_approved_and_comment_only(self):
        create_round(self.conn, ["C1", "C2", "C3"])
        db.answer(self.conn, 1, "C1", "approved", None)
        db.answer(self.conn, 1, "C2", None, "just a thought")
        for c in ("C1", "C2", "C3"):
            db.publish(self.conn, c)
        create_round(self.conn, ["C1", "C2", "C3"])
        st = lambda c: [n["text"] for n in notes(self.conn, c, "status") if "before" in n["text"]]
        self.assertEqual(st("C1"), ["Approved in round 1 (v1) before v2 was sent"])
        self.assertEqual(st("C2"), ["Comment in round 1 (v1) before v2 was sent"])
        self.assertEqual(st("C3"), [], "no answer: nothing to carry")
        self.assertEqual(notes(self.conn, "C1", "client_comment"), [])

    def test_partial_move_keeps_the_old_round_open(self):
        create_round(self.conn, ["C1", "C2"])
        out = create_round(self.conn, ["C2"])
        self.assertEqual(rnd(self.conn, 1)["status"], "open")
        self.assertIsNone(rnd(self.conn, 1)["closed_at"])
        self.assertEqual(out["moved_from"], [{"round": 1, "charts": 1, "closed": False}])

    def test_closed_at_is_set_when_emptied(self):
        create_round(self.conn, ["C1"])
        create_round(self.conn, ["C1"])
        self.assertEqual(rnd(self.conn, 1)["status"], "closed")
        self.assertTrue(rnd(self.conn, 1)["closed_at"])

    def test_submitted_rounds_are_history(self):
        create_round(self.conn, ["C1", "C2"])
        db.answer(self.conn, 1, "C1", "approved")
        db.submit(self.conn, 1)
        out = create_round(self.conn, ["C1"])
        self.assertEqual([i["code"] for i in items(self.conn, 1)], ["C1", "C2"])
        self.assertEqual(items(self.conn, 1)[0]["verdict"], "approved")
        self.assertEqual(rnd(self.conn, 1)["status"], "submitted")
        self.assertEqual(out["moved_from"], [])
        self.assertIsNone(items(self.conn, 2)[0]["verdict"])

    def test_moves_from_several_rounds_sorted(self):
        create_round(self.conn, ["C1"])
        create_round(self.conn, ["C2", "C3"])
        out = create_round(self.conn, ["C3", "C1", "C4"])
        self.assertEqual(out["moved_from"], [{"round": 1, "charts": 1, "closed": True},
                                             {"round": 2, "charts": 1, "closed": False}])
        self.assertEqual([i["code"] for i in items(self.conn, 3)], ["C3", "C1", "C4"])

    def test_unknown_code_writes_nothing(self):
        create_round(self.conn, ["C1"])
        db.answer(self.conn, 1, "C1", "changes", "x")
        before = counts(self.conn)
        with self.assertRaises(UnknownChart):
            create_round(self.conn, ["C1", "NOPE"])
        self.assertEqual(counts(self.conn), before)
        self.assertEqual([i["code"] for i in items(self.conn, 1)], ["C1"])
        self.assertEqual(rnd(self.conn, 1)["status"], "open")
        self.assertEqual(create_round(self.conn, ["C2"])["number"], 2)

    def test_duplicates_sent_once(self):
        out = create_round(self.conn, ["C2", "C1", "C2"])
        self.assertEqual([(i["code"], i["position"]) for i in items(self.conn, 1)], [("C2", 1), ("C1", 2)])
        self.assertEqual(out["items"], ["C2", "C1"])

    def test_same_version_keeps_answered_by(self):
        create_round(self.conn, ["C1"])
        db.answer(self.conn, 1, "C1", "approved", "ok", by="Dana")
        create_round(self.conn, ["C1"])
        self.assertEqual(items(self.conn, 2)[0]["answered_by"], "Dana")
        self.assertEqual(notes(self.conn, "C1", "client_comment"), [])


if __name__ == "__main__":
    unittest.main()
