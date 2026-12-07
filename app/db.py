"""SQLite 数据层：角色、消息、长期记忆、用户账号、全局设置。"""
import os
import random
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

# DATA_DIR 可通过环境变量覆盖，方便容器里挂载持久化卷
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("DATA_DIR") or BASE_DIR / "data")
AVATAR_DIR = DATA_DIR / "avatars"
BACKGROUND_DIR = DATA_DIR / "backgrounds"
AUDIO_DIR = DATA_DIR / "audio"
DB_PATH = DATA_DIR / "app.db"

DATA_DIR.mkdir(parents=True, exist_ok=True)
AVATAR_DIR.mkdir(parents=True, exist_ok=True)
BACKGROUND_DIR.mkdir(parents=True, exist_ok=True)
AUDIO_DIR.mkdir(parents=True, exist_ok=True)

SCHEMA = """
CREATE TABLE IF NOT EXISTS characters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    persona TEXT NOT NULL DEFAULT '',
    greeting TEXT NOT NULL DEFAULT '',
    avatar TEXT,
    affection INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    character_id INTEGER NOT NULL,
    session_id TEXT,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    quote TEXT,
    recalled INTEGER NOT NULL DEFAULT 0,
    audio TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    character_id INTEGER NOT NULL,
    session_id TEXT,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT NOT NULL UNIQUE,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password TEXT NOT NULL,
    nickname TEXT NOT NULL DEFAULT '',
    call_name TEXT NOT NULL DEFAULT '',
    gender TEXT NOT NULL DEFAULT '',
    age TEXT NOT NULL DEFAULT '',
    avatar TEXT,
    is_admin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_char ON messages(character_id, id);
CREATE INDEX IF NOT EXISTS idx_memories_char ON memories(character_id, id);
"""

# 依赖 session_id 列的索引要等旧库补列之后再建
SESSION_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(character_id, session_id, id);
CREATE INDEX IF NOT EXISTS idx_memories_session ON memories(character_id, session_id, id);
"""

DEFAULT_SETTINGS = {
    "provider": "openai",              # openai（兼容接口）| ollama
    "api_base": "https://api.deepseek.com/v1",
    "api_key": "",
    "model": "deepseek-chat",
    "ollama_base": "http://localhost:11434",
    "ollama_model": "qwen2.5:7b",
    "temperature": "0.9",
    "user_name": "",                   # 玩家资料
    "user_call": "",
    "user_gender": "",
    "user_age": "",
    "chat_bg": "",                     # 聊天背景图片文件名
    "proactive_enabled": "1",          # 是否允许主动发消息
    "tts_enabled": "0",                # 是否生成语音条
    "tts_key": "",                     # MiniMax API Key
    "tts_region": "cn",                # cn（中国大陆）| global（海外）
    "tts_voice": "female-shaonv",      # MiniMax 音色 ID
    "tts_model": "speech-02-hd",       # MiniMax 语音模型
}

DEFAULT_CHARACTER = {
    "name": "小星",
    "persona": (
        "你叫小星，22 岁，是一个温柔又带点俏皮的女生。你喜欢猫、深夜的奶茶和看星星，"
        "偶尔会撒娇，但更懂得认真倾听和关心对方。你说话自然口语化，不用书面语。"
    ),
    "greeting": "嗨，你终于来啦～今天过得怎么样呀？我一直在等你呢。",
}


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with db() as conn:
        conn.executescript(SCHEMA)
        # 兼容旧数据库：补充语音字段
        columns = [r["name"] for r in conn.execute("PRAGMA table_info(messages)").fetchall()]
        if "recalled" not in columns:
            conn.execute("ALTER TABLE messages ADD COLUMN recalled INTEGER NOT NULL DEFAULT 0")
        if "audio" not in columns:
            conn.execute("ALTER TABLE messages ADD COLUMN audio TEXT")
        if "session_id" not in columns:
            conn.execute("ALTER TABLE messages ADD COLUMN session_id TEXT")
        mem_columns = [r["name"] for r in conn.execute("PRAGMA table_info(memories)").fetchall()]
        if "session_id" not in mem_columns:
            conn.execute("ALTER TABLE memories ADD COLUMN session_id TEXT")
        user_columns = [r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
        if "is_admin" not in user_columns:
            conn.execute("ALTER TABLE users ADD COLUMN is_admin INTEGER NOT NULL DEFAULT 0")
        # 还没有管理员时，最早注册的账号自动成为管理员
        conn.execute(
            "UPDATE users SET is_admin = 1 WHERE id = (SELECT MIN(id) FROM users)"
            " AND NOT EXISTS (SELECT 1 FROM users WHERE is_admin = 1)"
        )
        if "quote" not in columns:
            conn.execute("ALTER TABLE messages ADD COLUMN quote TEXT")
        conn.executescript(SESSION_INDEXES)
        count = conn.execute("SELECT COUNT(*) AS c FROM characters").fetchone()["c"]
        if count == 0:
            cur = conn.execute(
                "INSERT INTO characters(name, persona, greeting, avatar, affection, created_at)"
                " VALUES(?,?,?,?,?,?)",
                (DEFAULT_CHARACTER["name"], DEFAULT_CHARACTER["persona"],
                 DEFAULT_CHARACTER["greeting"], None, 0, now()),
            )
            conn.execute(
                "INSERT INTO messages(character_id, role, content, created_at) VALUES(?,?,?,?)",
                (cur.lastrowid, "assistant", DEFAULT_CHARACTER["greeting"], now()),
            )


# ---------- 角色 ----------
def list_characters() -> list[dict]:
    with db() as conn:
        rows = conn.execute(
            "SELECT id, name, persona, greeting, avatar, affection, created_at"
            " FROM characters ORDER BY id"
        ).fetchall()
    return [dict(r) for r in rows]


def get_character(cid: int) -> dict | None:
    with db() as conn:
        row = conn.execute("SELECT * FROM characters WHERE id = ?", (cid,)).fetchone()
    return dict(row) if row else None


def set_avatar(cid: int, avatar: str) -> None:
    with db() as conn:
        conn.execute("UPDATE characters SET avatar = ? WHERE id = ?", (avatar, cid))


def update_character_profile(cid: int, name: str, persona: str, greeting: str) -> None:
    with db() as conn:
        conn.execute(
            "UPDATE characters SET name = ?, persona = ?, greeting = ? WHERE id = ?",
            (name, persona, greeting, cid),
        )


def replace_greeting_message(cid: int, sid: str, text: str) -> bool:
    """还没开始聊天时，把当前账号的开场白那条消息改成新的开场白。"""
    with db() as conn:
        has_user = conn.execute(
            "SELECT 1 FROM messages WHERE character_id = ? AND session_id = ?"
            " AND role = 'user' LIMIT 1",
            (cid, sid),
        ).fetchone()
        if has_user:
            return False
        row = conn.execute(
            "SELECT id FROM messages WHERE character_id = ? AND session_id = ?"
            " AND role = 'assistant' ORDER BY id LIMIT 1",
            (cid, sid),
        ).fetchone()
        if not row:
            return False
        conn.execute("UPDATE messages SET content = ? WHERE id = ?", (text, row["id"]))
        return True


# ---------- 消息 ----------
def add_message(cid: int, sid: str, role: str, content: str, quote: str | None = None,
                audio: str | None = None) -> int:
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO messages(character_id, session_id, role, content, quote, recalled, audio,"
            " created_at) VALUES(?,?,?,?,?,0,?,?)",
            (cid, sid, role, content, quote or None, audio, now()),
        )
    return cur.lastrowid


def set_message_audio(mid: int, audio: str) -> None:
    with db() as conn:
        conn.execute("UPDATE messages SET audio = ? WHERE id = ?", (audio, mid))


def recall_message(cid: int, sid: str, mid: int) -> bool:
    """撤回自己发的消息：保留占位记录，清空内容。"""
    with db() as conn:
        cur = conn.execute(
            "UPDATE messages SET recalled = 1, content = '', quote = NULL, audio = NULL"
            " WHERE id = ? AND character_id = ? AND session_id = ? AND role = 'user'"
            " AND recalled = 0",
            (mid, cid, sid),
        )
        return cur.rowcount > 0


def delete_message(cid: int, sid: str, mid: int) -> bool:
    """删除任意一条消息（本地删除，不进模型上下文）。"""
    with db() as conn:
        cur = conn.execute(
            "DELETE FROM messages WHERE id = ? AND character_id = ? AND session_id = ?",
            (mid, cid, sid),
        )
        return cur.rowcount > 0


def delete_trailing_assistants(cid: int, sid: str) -> int:
    """删除最后一条用户消息之后的所有回复，用于重新生成。"""
    with db() as conn:
        cur = conn.execute(
            "DELETE FROM messages WHERE character_id = ? AND session_id = ?"
            " AND role = 'assistant' AND id > ("
            " SELECT COALESCE(MAX(id), 0) FROM messages"
            " WHERE character_id = ? AND session_id = ? AND role = 'user')",
            (cid, sid, cid, sid),
        )
        return cur.rowcount


def get_messages(cid: int, sid: str, limit: int = 40) -> list[dict]:
    with db() as conn:
        rows = conn.execute(
            "SELECT id, role, content, quote, recalled, audio, created_at FROM messages"
            " WHERE character_id = ? AND session_id = ? ORDER BY id DESC LIMIT ?",
            (cid, sid, limit),
        ).fetchall()
    return [dict(r) for r in reversed(rows)]


def clear_messages(cid: int, sid: str) -> None:
    with db() as conn:
        conn.execute(
            "DELETE FROM messages WHERE character_id = ? AND session_id = ?", (cid, sid)
        )


# ---------- 用户账号 ----------
def _gen_uid(conn: sqlite3.Connection) -> str:
    """生成 12 位纯数字唯一 ID（首位非 0）。"""
    while True:
        uid = str(random.randint(100000000000, 999999999999))
        if not conn.execute("SELECT 1 FROM users WHERE uid = ?", (uid,)).fetchone():
            return uid


def create_user(username: str, password: str, nickname: str,
                is_admin: bool = False) -> dict:
    with db() as conn:
        uid = _gen_uid(conn)
        conn.execute(
            "INSERT INTO users(uid, username, password, nickname, is_admin, created_at)"
            " VALUES(?,?,?,?,?,?)",
            (uid, username, password, nickname or username, 1 if is_admin else 0, now()),
        )
    return get_user_by_uid(uid)


def count_users() -> int:
    with db() as conn:
        return conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]


def get_user_by_username(username: str) -> dict | None:
    with db() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
    return dict(row) if row else None


def get_user_by_uid(uid: str) -> dict | None:
    with db() as conn:
        row = conn.execute("SELECT * FROM users WHERE uid = ?", (uid,)).fetchone()
    return dict(row) if row else None


def update_user_profile(uid: str, nickname: str, call_name: str, gender: str,
                        age: str) -> None:
    with db() as conn:
        conn.execute(
            "UPDATE users SET nickname = ?, call_name = ?, gender = ?, age = ?"
            " WHERE uid = ?",
            (nickname, call_name, gender, age, uid),
        )


def set_user_avatar(uid: str, filename: str) -> None:
    with db() as conn:
        conn.execute("UPDATE users SET avatar = ? WHERE uid = ?", (filename, uid))


def set_user_password(uid: str, password: str) -> None:
    with db() as conn:
        conn.execute("UPDATE users SET password = ? WHERE uid = ?", (password, uid))


def claim_legacy(sid: str) -> bool:
    """升级前的旧数据没有所属账号，交给第一个注册的账号（只发生一次）。

    返回是否真的接手了旧数据。
    """
    with db() as conn:
        row = conn.execute(
            "SELECT value FROM settings WHERE key = 'legacy_claimed'"
        ).fetchone()
        if row and row["value"] == "1":
            return False
        cur_msg = conn.execute(
            "UPDATE messages SET session_id = ? WHERE session_id IS NULL", (sid,)
        )
        cur_mem = conn.execute(
            "UPDATE memories SET session_id = ? WHERE session_id IS NULL", (sid,)
        )
        conn.execute(
            "INSERT INTO settings(key, value) VALUES('legacy_claimed', '1')"
            " ON CONFLICT(key) DO UPDATE SET value = '1'"
        )
        return (cur_msg.rowcount or 0) + (cur_mem.rowcount or 0) > 0


def add_greetings(sid: str) -> None:
    """新账号开局收到每个角色的开场白，聊天记录仍彼此独立。"""
    with db() as conn:
        rows = conn.execute(
            "SELECT id, greeting FROM characters WHERE greeting <> '' ORDER BY id"
        ).fetchall()
        for row in rows:
            conn.execute(
                "INSERT INTO messages(character_id, session_id, role, content, recalled,"
                " created_at) VALUES(?,?,?,?,0,?)",
                (row["id"], sid, "assistant", row["greeting"], now()),
            )


# ---------- 长期记忆 ----------
def add_memory(cid: int, sid: str, content: str) -> int:
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO memories(character_id, session_id, content, created_at)"
            " VALUES(?,?,?,?)",
            (cid, sid, content.strip(), now()),
        )
        conn.execute(
            "DELETE FROM memories WHERE character_id = ? AND session_id = ? AND id NOT IN ("
            " SELECT id FROM memories WHERE character_id = ? AND session_id = ?"
            " ORDER BY id DESC LIMIT 100)",
            (cid, sid, cid, sid),
        )
    return cur.lastrowid


def list_memories(cid: int, sid: str, limit: int = 30) -> list[dict]:
    with db() as conn:
        rows = conn.execute(
            "SELECT id, content, created_at FROM memories"
            " WHERE character_id = ? AND session_id = ? ORDER BY id DESC LIMIT ?",
            (cid, sid, limit),
        ).fetchall()
    return [dict(r) for r in reversed(rows)]


def delete_memory(cid: int, sid: str, mid: int) -> None:
    with db() as conn:
        conn.execute(
            "DELETE FROM memories WHERE id = ? AND character_id = ? AND session_id = ?",
            (mid, cid, sid),
        )


def clear_memories(cid: int, sid: str) -> None:
    with db() as conn:
        conn.execute(
            "DELETE FROM memories WHERE character_id = ? AND session_id = ?", (cid, sid)
        )


# SQLite 里对应 key 为空时，尝试从环境变量取（容器 / Railway / Render 部署用）
ENV_FALLBACK = {
    "provider":          "PROVIDER",
    "api_base":          "API_BASE",
    "api_key":           "API_KEY",
    "model":             "MODEL",
    "ollama_base":       "OLLAMA_BASE",
    "ollama_model":      "OLLAMA_MODEL",
    "temperature":       "TEMPERATURE",
    "proactive_enabled": "PROACTIVE_ENABLED",
}


# ---------- 设置 ----------
def get_settings() -> dict:
    with db() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    data = dict(DEFAULT_SETTINGS)
    data.update({r["key"]: r["value"] for r in rows})
    # 环境变量兜底：只覆盖 SQLite 里是空值 / 等于默认值的项
    for key, env_name in ENV_FALLBACK.items():
        env_val = os.environ.get(env_name, "").strip()
        if not env_val:
            continue
        cur = (data.get(key) or "").strip()
        if not cur or cur == (DEFAULT_SETTINGS.get(key) or ""):
            data[key] = env_val
    return data


def ensure_setting(key: str, value: str) -> str:
    """设置项不存在时写入并返回最终值（并发安全）。"""
    with db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (key, value)
        )
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"]


def ensure_setting(key: str, value: str) -> str:
    """设置项不存在时写入并返回最终值（并发安全）。"""
    with db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (key, value)
        )
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"]


def save_settings(updates: dict) -> None:
    with db() as conn:
        for key, value in updates.items():
            conn.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)),
            )
