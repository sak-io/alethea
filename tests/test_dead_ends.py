"""Dead ends (rejected approaches): promotion, flag, retention, briefing (issue #8, ADR 0015)."""
import unittest

from alethea import consolidate, encode, recall
from alethea.cortex import (DAY_S, DEAD_END_RATE_FACTOR, DOWNSCALE_RATE, Cortex, downscale_rate)
from tests.data import phrases


class Clock:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t

    def days(self, n):
        self.t += n * DAY_S


class Base(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.cx = Cortex(":memory:", clock=self.clock)
        self.addCleanup(self.cx.close)


class ObserveTests(Base):
    def test_table_phrasings_are_promoted_stored_and_flagged(self):
        for text in phrases.DEAD_ENDS[:4]:
            with self.subTest(text=text):
                r = encode.observe(self.cx, text, session_id="s")
                self.assertEqual(r["promoted"]["status"], "created")
                m = self.cx.get(r["promoted"]["id"])
                self.assertEqual(m["kind"], "semantic")
                self.assertIs(m["meta"].get("dead_end"), True)

    def test_neutral_chatter_is_journal_only(self):
        for text in phrases.NOT_DEAD_ENDS:
            with self.subTest(text=text):
                self.assertIsNone(encode.observe(self.cx, text, session_id="s")["promoted"])

    def test_episode_summary_and_ordinary_facts_are_not_flagged(self):
        r = encode.encode(self.cx, "Episode summary: Rejected approach: websockets", kind="episodic",
                          force=True)
        self.assertNotIn("dead_end", self.cx.get(r["id"])["meta"])
        r = encode.remember(self.cx, "We decided to use PostgreSQL for the billing service")
        self.assertNotIn("dead_end", self.cx.get(r["id"])["meta"])

    def test_deliberate_remember_is_flagged_too(self):
        r = encode.remember(self.cx, "Rejected approach: polling the queue every second.")
        self.assertIs(self.cx.get(r["id"])["meta"].get("dead_end"), True)


class RetentionTests(Base):
    def test_rate_is_slower_for_dead_ends_only(self):
        d = {"kind": "semantic", "meta": {"dead_end": True}}
        o = {"kind": "semantic", "meta": {}}
        self.assertAlmostEqual(downscale_rate(d), DOWNSCALE_RATE["semantic"] * DEAD_END_RATE_FACTOR)
        self.assertEqual(downscale_rate(o), DOWNSCALE_RATE["semantic"])
        self.assertEqual(downscale_rate({"kind": "semantic", "meta": {"dead_end": "yes"}}),
                         DOWNSCALE_RATE["semantic"])

    def run_days(self, total):
        for _ in range(total):
            self.clock.days(1)
            consolidate.downscale(self.cx)

    def test_dead_end_outlasts_ordinary_semantic_memory(self):
        o = self.cx.insert("semantic", "ordinary fact", strength=1.0, salience=0.5)
        d = self.cx.insert("semantic", "rejected approach", strength=1.0, salience=0.5,
                           meta={"dead_end": True})
        consolidate.downscale(self.cx)  # sets the marker
        self.run_days(150)
        self.assertEqual(self.cx.get(o)["status"], "archived")  # ~88 days
        self.assertEqual(self.cx.get(d)["status"], "active")    # ~314 days
        self.run_days(220)
        self.assertEqual(self.cx.get(d)["status"], "archived")

    def test_archived_dead_end_is_never_pruned(self):
        d = self.cx.insert("episodic", "old dead end", meta={"dead_end": True})
        e = self.cx.insert("episodic", "old episode")
        for mid in (d, e):
            self.cx.set_status(mid, "archived")
            self.cx.update(mid, meta={**self.cx.get(mid)["meta"], "archived_at": self.clock()})
        self.clock.days(400)
        consolidate._prune(self.cx, self.clock())
        self.assertIsNotNone(self.cx.get(d))
        self.assertIsNone(self.cx.get(e))


class BriefingTests(Base):
    def test_already_tried_section_is_separate_bounded_and_inert(self):
        self.cx.insert("semantic", "We decided to use PostgreSQL for billing")
        for i in range(5):
            self.cx.insert("semantic", "Rejected approach number %d: polling" % i, meta={"dead_end": True})
        text = recall.briefing(self.cx)["text"]
        lines = text.splitlines()
        self.assertEqual(sum(l.startswith("[tried] ") for l in lines), recall.BRIEF_TRIED)
        self.assertEqual(sum(l.startswith("[fact] ") for l in lines), 1)
        self.assertLess(max(i for i, l in enumerate(lines) if l.startswith("[fact]")),
                        min(i for i, l in enumerate(lines) if l.startswith("[tried]")))

    def test_dead_ends_do_not_eat_fact_slots(self):
        for i in range(recall.BRIEF_FACTS):
            self.cx.insert("semantic", "ordinary fact %d" % i)
        for i in range(4):
            self.cx.insert("semantic", "rejected thing %d" % i, meta={"dead_end": True})
        lines = recall.briefing(self.cx)["text"].splitlines()
        self.assertEqual(sum(l.startswith("[fact]") for l in lines), recall.BRIEF_FACTS)

    def test_cap_holds_and_nothing_is_reinforced(self):
        for i in range(30):
            self.cx.insert("semantic", ("Rejected approach %d: " % i) + "x " * 400, meta={"dead_end": True})
            self.cx.insert("semantic", "fact %d " % i + "y " * 400)
        before = {r["id"]: (r["strength"], r["access_count"]) for r in
                  self.cx.db.execute("SELECT id, strength, access_count FROM memories")}
        text = recall.briefing(self.cx)["text"]
        self.assertLessEqual(len(text.encode("utf-8")), recall.BRIEF_MAX_BYTES)
        after = {r["id"]: (r["strength"], r["access_count"]) for r in
                 self.cx.db.execute("SELECT id, strength, access_count FROM memories")}
        self.assertEqual(before, after)

    def test_archived_dead_end_is_not_briefed(self):
        mid = self.cx.insert("semantic", "Rejected approach: x", meta={"dead_end": True})
        self.cx.set_status(mid, "archived")
        self.assertNotIn("[tried]", recall.briefing(self.cx)["text"])


if __name__ == "__main__":
    unittest.main()
