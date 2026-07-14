import aiosqlite
import os
from config import DATABASE_PATH


async def init_db() -> None:
    os.makedirs(os.path.dirname(DATABASE_PATH) or ".", exist_ok=True)
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS calls (
                id               TEXT PRIMARY KEY,
                project_id       TEXT NOT NULL,
                contact_name     TEXT,
                phone            TEXT,
                result_name      TEXT,
                started_at       TEXT,
                duration_sec     INTEGER,
                recording_url    TEXT,
                operator_comment TEXT,
                status           TEXT NOT NULL DEFAULT 'PENDING_RECORD',
                retry_count      INTEGER DEFAULT 0,
                last_checked_at  TEXT,
                sent_at          TEXT,
                tg_message_id    INTEGER
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS poll_state (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS project_mapping (
                project_id   TEXT NOT NULL,
                project_name TEXT NOT NULL,
                tg_chat_id   TEXT NOT NULL,
                platform     TEXT NOT NULL DEFAULT 'telegram',
                PRIMARY KEY (project_id, platform)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS admins (
                user_id    INTEGER PRIMARY KEY,
                username   TEXT,
                added_by   INTEGER,
                added_at   TEXT DEFAULT (datetime('now'))
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS sk_projects (
                project_id TEXT PRIMARY KEY,
                title      TEXT NOT NULL,
                state      TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS webhook_comments (
                call_id     TEXT PRIMARY KEY,
                comment     TEXT NOT NULL,
                received_at TEXT DEFAULT (datetime('now'))
            )
        """)
        await db.commit()


# ── Calls ────────────────────────────────────────────────────────────────────

async def call_exists(call_id: int) -> bool:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cur = await db.execute("SELECT 1 FROM calls WHERE id = ?", (str(call_id),))
        return await cur.fetchone() is not None


async def save_call(call_id: int, project_id: str, contact_name: str, phone: str,
                    result_name: str, started_at: str, duration_sec: int,
                    recording_url: str | None, operator_comment: str | None = None) -> None:
    status = "RECORD_READY" if recording_url else "PENDING_RECORD"
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            INSERT OR IGNORE INTO calls
              (id, project_id, contact_name, phone, result_name, started_at,
               duration_sec, recording_url, operator_comment, status)
            VALUES (?,?,?,?,?,?,?,?,?,?)
        """, (str(call_id), project_id, contact_name, phone, result_name,
              started_at, duration_sec, recording_url, operator_comment, status))
        await db.commit()


async def get_pending_calls() -> list[dict]:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM calls WHERE status = 'PENDING_RECORD'")
        return [dict(r) for r in await cur.fetchall()]


async def get_ready_calls() -> list[dict]:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM calls WHERE status = 'RECORD_READY'")
        return [dict(r) for r in await cur.fetchall()]


async def update_recording(call_id: int, recording_url: str) -> None:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE calls SET recording_url=?, status='RECORD_READY' WHERE id=?",
            (recording_url, str(call_id))
        )
        await db.commit()


async def increment_retry(call_id: int, max_retries: int) -> None:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            UPDATE calls
            SET retry_count = retry_count + 1,
                last_checked_at = datetime('now'),
                status = CASE WHEN retry_count + 1 >= ? THEN 'FAILED' ELSE status END
            WHERE id = ?
        """, (max_retries, str(call_id)))
        await db.commit()


async def mark_sent(call_id: int, tg_message_id: int) -> None:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE calls SET status='SENT', sent_at=datetime('now'), tg_message_id=? WHERE id=?",
            (tg_message_id, str(call_id))
        )
        await db.commit()


# ── Poll state ───────────────────────────────────────────────────────────────

async def get_last_poll_time() -> int:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cur = await db.execute("SELECT value FROM poll_state WHERE key='last_poll_time'")
        row = await cur.fetchone()
        return int(row[0]) if row else 0


async def set_last_poll_time(ts: int) -> None:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO poll_state (key, value) VALUES ('last_poll_time', ?)",
            (str(ts),)
        )
        await db.commit()


# ── Project mapping ──────────────────────────────────────────────────────────

async def get_chat_for_project(project_id: str, platform: str = "telegram") -> str | None:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cur = await db.execute(
            "SELECT tg_chat_id FROM project_mapping WHERE project_id = ? AND platform = ?",
            (project_id, platform)
        )
        row = await cur.fetchone()
        return row[0] if row else None


# Alias for max_sender.py
get_chat_for_project_platform = get_chat_for_project


async def get_all_mappings(platform: str = "telegram") -> list[dict]:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT project_id, project_name, tg_chat_id, platform FROM project_mapping WHERE platform = ? ORDER BY project_name",
            (platform,)
        )
        return [dict(r) for r in await cur.fetchall()]


async def add_mapping(project_id: str, project_name: str, tg_chat_id: str,
                      platform: str = "telegram") -> None:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO project_mapping (project_id, project_name, tg_chat_id, platform) VALUES (?,?,?,?)",
            (project_id, project_name, tg_chat_id, platform)
        )
        await db.commit()


async def remove_mapping(project_id: str, platform: str = "telegram") -> None:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "DELETE FROM project_mapping WHERE project_id = ? AND platform = ?",
            (project_id, platform)
        )
        await db.commit()


# ── Admins ───────────────────────────────────────────────────────────────────

async def is_admin(user_id: int) -> bool:
    from config import ADMIN_USER_IDS
    if user_id in ADMIN_USER_IDS:
        return True
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cur = await db.execute("SELECT 1 FROM admins WHERE user_id = ?", (user_id,))
        return await cur.fetchone() is not None


async def get_admins() -> list[dict]:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT user_id, username, added_at FROM admins ORDER BY added_at")
        return [dict(r) for r in await cur.fetchall()]


async def add_admin(user_id: int, username: str | None, added_by: int) -> None:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO admins (user_id, username, added_by) VALUES (?,?,?)",
            (user_id, username, added_by)
        )
        await db.commit()


async def remove_admin(user_id: int) -> None:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("DELETE FROM admins WHERE user_id = ?", (user_id,))
        await db.commit()


async def update_operator_comment(call_id: int, comment: str) -> None:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        # Always save to webhook_comments so comment isn't lost if call not in DB yet
        await db.execute(
            "INSERT OR REPLACE INTO webhook_comments (call_id, comment) VALUES (?, ?)",
            (str(call_id), comment)
        )
        await db.execute(
            "UPDATE calls SET operator_comment = ? WHERE id = ?",
            (comment, str(call_id))
        )
        await db.commit()


async def pop_webhook_comment(call_id: int) -> str | None:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cur = await db.execute(
            "SELECT comment FROM webhook_comments WHERE call_id = ?", (str(call_id),)
        )
        row = await cur.fetchone()
        if row:
            await db.execute("DELETE FROM webhook_comments WHERE call_id = ?", (str(call_id),))
            await db.commit()
            return row[0]
        return None


# ── Skorozvon projects cache ─────────────────────────────────────────────────

async def save_sk_projects(projects: list[dict]) -> None:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.executemany(
            "INSERT OR REPLACE INTO sk_projects (project_id, title, state) VALUES (?,?,?)",
            [(str(p["id"]), p["title"], p.get("state", "")) for p in projects]
        )
        await db.commit()


async def get_sk_projects() -> list[dict]:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT project_id, title, state FROM sk_projects ORDER BY title")
        return [dict(r) for r in await cur.fetchall()]
