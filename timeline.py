import os
import sqlite3
from contextlib import closing

from flask import g, jsonify, request


DATABASE = os.path.join(os.path.dirname(__file__), "timeline.sqlite3")


def initialize(app):
    with closing(sqlite3.connect(DATABASE)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT, account TEXT NOT NULL,
            captured INTEGER NOT NULL, payload TEXT NOT NULL)""")
        db.execute("CREATE INDEX IF NOT EXISTS snapshot_dates ON snapshots(account, captured, id)")

    @app.get("/timeline")
    def timeline_index():
        with closing(sqlite3.connect(DATABASE)) as db:
            rows = db.execute("SELECT id, captured FROM snapshots WHERE account=? ORDER BY captured,id",
                              (g.account["id"],)).fetchall()
        return jsonify(rows)

    @app.get("/timeline/<int:snapshot_id>")
    def timeline_snapshot(snapshot_id):
        with closing(sqlite3.connect(DATABASE)) as db:
            row = db.execute("SELECT payload FROM snapshots WHERE account=? AND id=?",
                             (g.account["id"], snapshot_id)).fetchone()
        if row is None:
            return jsonify(error="Snapshot no longer exists."), 404
        return app.response_class(row[0], mimetype="application/json")

    @app.post("/timeline/delete")
    def timeline_delete():
        ids = (request.get_json() or {}).get("ids")
        if not isinstance(ids, list) or not ids or any(type(i) is not int or not 0 < i < 2**63 for i in ids):
            return jsonify(error="Select snapshots to delete."), 400
        with closing(sqlite3.connect(DATABASE, timeout=15)) as db, db:
            db.executemany("DELETE FROM snapshots WHERE account=? AND id=?",
                           ((g.account["id"], i) for i in ids))
        return jsonify(ok=True)


def save(account, captured, payload):
    with closing(sqlite3.connect(DATABASE, timeout=15)) as db, db:
        cursor = db.execute("INSERT INTO snapshots(account,captured,payload) VALUES(?,?,?)",
                            (account, captured, payload))
        return cursor.lastrowid
