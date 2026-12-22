import unittest

from reviews import db
from reviews.rounds import create_round


def items(conn, number):
    return [dict(r) for r in conn.execute(
        "SELECT c.code, i.version, i.verdict, i.comment FROM items i JOIN charts c ON c.id = i.chart_id "
        "JOIN rounds r ON r.id = i.round_id WHERE r.number = ? ORDER BY i.position", (number,))]


def round_status(conn, number):
    return conn.execute("SELECT status FROM rounds WHERE number = ?", (number,)).fetchone()[0]


class Rounds(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect()
        for code in ("C1", "C2", "C3"):
            db.add_chart(self.conn, code)

    def test_new_round(self):
        out = create_round(self.conn, ["C1", "C2"])
        self.assertEqual(out["number"], 1)
        self.assertEqual([i["code"] for i in items(self.conn, 1)], ["C1", "C2"])

    def test_chart_moves_out_of_an_older_open_round(self):
        create_round(self.conn, ["C1", "C2"])
        create_round(self.conn, ["C2", "C3"])
        self.assertEqual([i["code"] for i in items(self.conn, 1)], ["C1"], "C2 must leave round 1")
        self.assertEqual([i["code"] for i in items(self.conn, 2)], ["C2", "C3"])

    def test_answer_on_the_same_version_is_kept(self):
        create_round(self.conn, ["C1"])
        db.answer(self.conn, 1, "C1", "changes", "make the title shorter")
        create_round(self.conn, ["C1"])
        self.assertEqual(items(self.conn, 2)[0]["verdict"], "changes")
        self.assertEqual(items(self.conn, 2)[0]["comment"], "make the title shorter")

    def test_emptied_round_is_closed(self):
        create_round(self.conn, ["C1"])
        out = create_round(self.conn, ["C1", "C2"])
        self.assertEqual(round_status(self.conn, 1), "closed")
        self.assertEqual(out["moved_from"], [{"round": 1, "charts": 1, "closed": True}])


if __name__ == "__main__":
    unittest.main()
