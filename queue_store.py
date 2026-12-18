"""Durable local queue with lease-based recovery and conditional writes."""
import json
import sqlite3
import time
import uuid
from agents import FIXTURES, workflow


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS incidents (
        id INTEGER PRIMARY KEY, feed TEXT NOT NULL, note TEXT NOT NULL, state TEXT NOT NULL,
        token TEXT, expires REAL, evidence TEXT, proposal TEXT, decision TEXT, reason TEXT
    )""")
    return db


def submit(db, feed, note):
    if feed not in FIXTURES or not note.strip() or len(note)>1000:
        raise ValueError("Choose a sample feed and supply a note of 1 to 1000 characters")
    with db:
        return db.execute("INSERT INTO incidents(feed,note,state) VALUES(?,?,'queued')",
                          (feed,note)).lastrowid


def work_one(db):
    token = uuid.uuid4().hex
    with db:
        db.execute("BEGIN IMMEDIATE")
        now = time.time()
        row = db.execute("""SELECT * FROM incidents WHERE state='queued' OR
                            (state='running' AND expires<=?) ORDER BY id LIMIT 1""", (now,)).fetchone()
        if row is None:
            return None
        db.execute("UPDATE incidents SET state='running',token=?,expires=? WHERE id=?",
                   (token,now+120,row["id"]))
    try:
        memory = [f"#{r['id']} {r['decision']} — {r['reason']}" for r in db.execute(
            """SELECT id,decision,reason FROM incidents WHERE feed=? AND decision IS NOT NULL AND id<>?
               ORDER BY id DESC LIMIT 3""", (row["feed"],row["id"]))]
        result = workflow().invoke({"feed":row["feed"],"note":row["note"],"plan":[],
                                    "memory":memory,"evidence":[],"proposal":"","needs_review":False})
        state = "awaiting_review" if result["needs_review"] else "closed"
        evidence, proposal = json.dumps(result["evidence"]), result["proposal"]
    except Exception as exc:
        # A failed remote planner leaves a retryable status without persisting credentials or HTTP bodies.
        state, evidence, proposal = "failed", "[]", type(exc).__name__
    with db:
        changed = db.execute("""UPDATE incidents SET state=?, evidence=?, proposal=?, token=NULL,expires=NULL
                                WHERE id=? AND token=?""", (state,evidence,proposal,row["id"],token))
        if changed.rowcount != 1:
            raise ValueError("A newer worker owns this incident")
    return row["id"]


def review(db, number, decision, reason):
    if decision not in ("approve","reject") or not reason.strip():
        raise ValueError("A decision and reason are required")
    with db:
        result = db.execute("""UPDATE incidents SET state='closed',decision=?,reason=?
                               WHERE id=? AND state='awaiting_review'""", (decision,reason,number))
        if not result.rowcount:
            raise ValueError("Incident is not awaiting review")


def retry(db, number):
    with db:
        if not db.execute("""UPDATE incidents SET state='queued',proposal=NULL,evidence=NULL
                             WHERE id=? AND state='failed'""", (number,)).rowcount:
            raise ValueError("Only failed incidents can be retried")
