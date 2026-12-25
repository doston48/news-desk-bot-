import aiosqlite
import json
from game import DEFAULT_TOPICS, DEFAULT_TIME

DB_PATH = "news_desk.db"

async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                chat_id INTEGER PRIMARY KEY,
                topics TEXT NOT NULL,
                time TEXT NOT NULL,
                last_sent_date TEXT,
                active INTEGER NOT NULL DEFAULT 1
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS saved_stories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER NOT NULL,
                story_json TEXT NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS quiz_progress (
                chat_id INTEGER NOT NULL,
                question_id INTEGER NOT NULL,
                answered INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (chat_id, question_id)
            )
        """)
        await db.commit()

async def get_user(chat_id: int) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT chat_id, topics, time, last_sent_date, active FROM users WHERE chat_id = ?",
            (chat_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                # Default user creation
                topics_json = json.dumps(DEFAULT_TOPICS)
                await db.execute(
                    "INSERT INTO users (chat_id, topics, time, last_sent_date, active) VALUES (?, ?, ?, NULL, 1)",
                    (chat_id, topics_json, DEFAULT_TIME)
                )
                await db.commit()
                return {
                    "chat_id": chat_id,
                    "topics": DEFAULT_TOPICS,
                    "time": DEFAULT_TIME,
                    "last_sent_date": None,
                    "active": 1
                }
            return {
                "chat_id": row[0],
                "topics": json.loads(row[1]),
                "time": row[2],
                "last_sent_date": row[3],
                "active": row[4]
            }

async def update_user_topics(chat_id: int, topics: list):
    await get_user(chat_id) # ensure exists
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET topics = ? WHERE chat_id = ?",
            (json.dumps(topics), chat_id)
        )
        await db.commit()

async def update_user_time(chat_id: int, time_str: str):
    await get_user(chat_id)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET time = ? WHERE chat_id = ?",
            (time_str, chat_id)
        )
        await db.commit()

async def update_user_last_sent(chat_id: int, date_str: str):
    await get_user(chat_id)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET last_sent_date = ? WHERE chat_id = ?",
            (date_str, chat_id)
        )
        await db.commit()

async def set_user_active(chat_id: int, active: int):
    await get_user(chat_id)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET active = ? WHERE chat_id = ?",
            (active, chat_id)
        )
        await db.commit()

async def get_all_active_users() -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT chat_id, topics, time, last_sent_date, active FROM users WHERE active = 1"
        ) as cursor:
            rows = await cursor.fetchall()
            users = []
            for row in rows:
                users.append({
                    "chat_id": row[0],
                    "topics": json.loads(row[1]),
                    "time": row[2],
                    "last_sent_date": row[3],
                    "active": row[4]
                })
            return users

async def save_story_for_user(chat_id: int, story: dict):
    async with aiosqlite.connect(DB_PATH) as db:
        # Check if already saved
        async with db.execute(
            "SELECT id FROM saved_stories WHERE chat_id = ? AND story_json = ?",
            (chat_id, json.dumps(story))
        ) as cursor:
            if await cursor.fetchone():
                return False
        await db.execute(
            "INSERT INTO saved_stories (chat_id, story_json) VALUES (?, ?)",
            (chat_id, json.dumps(story))
        )
        await db.commit()
        return True

async def get_saved_stories(chat_id: int) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT story_json FROM saved_stories WHERE chat_id = ?",
            (chat_id,)
        ) as cursor:
            rows = await cursor.fetchall()
            return [json.loads(row[0]) for row in rows]

async def get_quiz_progress(chat_id: int) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT question_id, answered FROM quiz_progress WHERE chat_id = ?",
            (chat_id,)
        ) as cursor:
            rows = await cursor.fetchall()
            return {row[0]: row[1] for row in rows}

async def set_quiz_answered(chat_id: int, question_id: int, answered: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO quiz_progress (chat_id, question_id, answered) VALUES (?, ?, ?) "
            "ON CONFLICT(chat_id, question_id) DO UPDATE SET answered = ?",
            (chat_id, question_id, answered, answered)
        )
        await db.commit()
