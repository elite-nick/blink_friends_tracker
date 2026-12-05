import json
import sqlite3
from contextlib import closing


def initialize(path):
    with closing(sqlite3.connect(path, timeout=15)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS messages (
            actor TEXT NOT NULL, chat TEXT NOT NULL, message TEXT NOT NULL,
            version INTEGER NOT NULL, data TEXT NOT NULL,
            PRIMARY KEY(actor,chat,message))""")
        db.execute("""CREATE TABLE IF NOT EXISTS deleted_messages (
            actor TEXT NOT NULL, chat TEXT NOT NULL, message TEXT NOT NULL,
            PRIMARY KEY(actor,chat,message))""")
        db.execute("""CREATE INDEX IF NOT EXISTS message_order
            ON messages(actor,chat,length(message),message)""")


def store(db, actor, chat, messages):
    values = [(str(actor), str(chat), str(m["id"]), int(m.get("version") or 0), json.dumps(m))
              for m in messages if str(m.get("id", "")).isascii() and str(m.get("id", "")).isdigit()]
    db.executemany("""INSERT INTO messages VALUES(?,?,?,?,?)
        ON CONFLICT(actor,chat,message) DO UPDATE SET data=excluded.data, version=excluded.version
        WHERE messages.version <= excluded.version""", values)


def page(path, actor, chat, live, before=None, after=None):
    limit = 50 if before else 60
    condition = ""
    params = [str(actor), str(chat)]
    if before or after:
        cursor = str(before or after)
        op = "<" if before else ">"
        condition = f" AND (length(message),message) {op} (?,?)"
        params.extend((len(cursor), cursor))
    direction = "ASC" if after else "DESC"
    with closing(sqlite3.connect(path, timeout=15)) as db, db:
        store(db, actor, chat, live)
        rows = db.execute("""SELECT message,data,EXISTS(SELECT 1 FROM deleted_messages d
                          WHERE d.actor=messages.actor AND d.chat=messages.chat AND d.message=messages.message)
                          FROM messages WHERE actor=? AND chat=?""" + condition
                          + f" ORDER BY length(message) {direction},message {direction} LIMIT ?", (*params,limit))
        live_ids = {str(m["id"]) for m in live}
        items = []
        for mid, raw, deleted in rows:
            item = json.loads(raw)
            if deleted:
                item["locally_deleted"] = True
            if deleted or mid not in live_ids:
                item["local_copy"] = True
            items.append(item)
    return items if after else items[::-1]


def record_event(path, actor, chat, event):
    fields = {"new_message":"text", "new_voice_message":"voice", "new_orb_message":"orb",
              "new_audio_sticker":"stickers", "new_media_message":"media", "new_oneshot_media_message":"oneshot_media"}
    field = fields.get(event.get("action_type"))
    data = event.get("action_data") or {}
    if event.get("action_type") == "message_deleted" and data.get("message_id"):
        with closing(sqlite3.connect(path, timeout=15)) as db, db:
            db.execute("INSERT OR IGNORE INTO deleted_messages VALUES(?,?,?)",
                       (str(actor),str(chat),str(data["message_id"])))
        return
    if not field or not data.get("message_id"):
        return
    message = {"id":data["message_id"], "timestamp":event.get("created_at"), "sender_id":event.get("actor_id"),
               "sender_info":event.get("sender_info"), "version":data.get("message_version") or 0}
    if field == "text":
        message[field] = {"text":data.get("text"), "font_settings":data.get("font_settings")}
    elif field == "orb":
        message[field] = {"orb_media":data.get("orb_media") or (data.get("orb") or {}).get("orb_media") or data.get("media")}
    elif field == "voice":
        message[field] = data.get("voice") or data
    elif field == "stickers":
        message[field] = {"stickers":data.get("stickers") or []}
    else:
        message[field] = {"media":data.get("media") or data.get("medias") or [], "viewed":False}
    with closing(sqlite3.connect(path, timeout=15)) as db, db:
        db.execute("INSERT OR IGNORE INTO messages VALUES(?,?,?,?,?)",
                   (str(actor),str(chat),str(message["id"]),message["version"],json.dumps(message)))
