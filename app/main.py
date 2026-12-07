"""L · AI 恋人 —— FastAPI 后端。"""
import asyncio
import hashlib
import hmac
import json
import random
import re
import secrets
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db, llm, prompts, tts

STATIC_DIR = Path(__file__).resolve().parent / "static"
ALLOWED_IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024

app = FastAPI(title="L")
db.init_db()

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/media", StaticFiles(directory=str(db.AVATAR_DIR)), name="media")
app.mount("/backgrounds", StaticFiles(directory=str(db.BACKGROUND_DIR)), name="backgrounds")
app.mount("/audio", StaticFiles(directory=str(db.AUDIO_DIR)), name="audio")


# ---------------- 访问密码 ----------------
AUTH_COOKIE = "l_auth"
AUTH_MAX_AGE = 30 * 24 * 3600
PUBLIC_PATHS = {"/", "/api/auth", "/api/login", "/favicon.ico"}


def _hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(8)
    digest = hashlib.sha256((salt + password).encode("utf-8")).hexdigest()
    return f"{salt}${digest}"


def _check_password(password: str, stored: str) -> bool:
    try:
        salt, digest = stored.split("$", 1)
    except ValueError:
        return False
    expected = hashlib.sha256((salt + password).encode("utf-8")).hexdigest()
    return hmac.compare_digest(expected, digest)


def _auth_token(stored: str) -> str:
    return hmac.new(stored.encode("utf-8"), b"l-auth", hashlib.sha256).hexdigest()


def _authed(request: Request, stored: str) -> bool:
    return hmac.compare_digest(request.cookies.get(AUTH_COOKIE, ""), _auth_token(stored))


@app.middleware("http")
async def auth_guard(request: Request, call_next):
    path = request.url.path
    if path in PUBLIC_PATHS or path.startswith("/static/"):
        return await call_next(request)
    stored = db.get_settings().get("access_hash", "")
    if stored and not _authed(request, stored):
        if path.startswith("/api/"):
            return JSONResponse({"detail": "需要访问密码"}, status_code=401)
        return RedirectResponse("/", status_code=302)
    return await call_next(request)


@app.get("/api/auth")
async def api_auth(request: Request):
    stored = db.get_settings().get("access_hash", "")
    return {"required": bool(stored), "ok": (not stored) or _authed(request, stored)}


@app.post("/api/login")
async def api_login(payload: dict):
    stored = db.get_settings().get("access_hash", "")
    if not stored:
        return JSONResponse({"ok": True})
    password = str(payload.get("password") or "")
    if not _check_password(password, stored):
        raise HTTPException(401, "密码错误")
    resp = JSONResponse({"ok": True})
    resp.set_cookie(AUTH_COOKIE, _auth_token(stored), max_age=AUTH_MAX_AGE,
                    httponly=True, samesite="lax", path="/")
    return resp


# ---------------- 基础页面 ----------------
@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


class ChatIn(BaseModel):
    text: str
    quote: str = ""


class CharacterProfileIn(BaseModel):
    name: str = ""
    persona: str = ""
    greeting: str = ""


def _save_image(upload: UploadFile, data: bytes, directory: Path) -> str:
    ext = Path(upload.filename or "").suffix.lower()
    if ext not in ALLOWED_IMAGE_EXT:
        raise HTTPException(400, "图片仅支持 png / jpg / jpeg / webp / gif 格式")
    if not data:
        raise HTTPException(400, "图片文件为空")
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(400, "图片不能超过 5MB")
    filename = f"{uuid.uuid4().hex}{ext}"
    (directory / filename).write_bytes(data)
    return filename


# ---------------- 角色 ----------------
@app.get("/api/characters")
async def api_list_characters():
    return {"characters": db.list_characters()}


@app.post("/api/character/avatar")
async def api_update_avatar(avatar: UploadFile = File(...)):
    characters = db.list_characters()
    if not characters:
        raise HTTPException(404, "角色不存在")
    char = characters[0]
    filename = _save_image(avatar, await avatar.read(), db.AVATAR_DIR)
    db.set_avatar(char["id"], filename)
    return {"character": db.get_character(char["id"])}


@app.put("/api/characters/{cid}/profile")
async def api_update_profile(cid: int, payload: CharacterProfileIn):
    """修改角色人设：名字 / 人设 / 开场白。"""
    char = db.get_character(cid)
    if not char:
        raise HTTPException(404, "角色不存在")
    name = payload.name.strip()[:20] or char["name"]
    persona = payload.persona.strip()[:6000] or char["persona"]
    greeting = payload.greeting.strip()[:500] or char["greeting"]
    db.update_character_profile(cid, name, persona, greeting)
    if greeting != char["greeting"]:
        db.replace_greeting_message(cid, greeting)
    return {"character": db.get_character(cid)}


@app.get("/api/characters/{cid}/messages")
async def api_messages(cid: int):
    if not db.get_character(cid):
        raise HTTPException(404, "角色不存在")
    return {"messages": db.get_messages(cid, limit=200)}


@app.delete("/api/characters/{cid}/messages")
async def api_clear_messages(cid: int):
    db.clear_messages(cid)
    return {"ok": True}


@app.post("/api/characters/{cid}/messages/{mid}/recall")
async def api_recall_message(cid: int, mid: int):
    """撤回自己发出的某条消息（微信式）。"""
    if not db.recall_message(cid, mid):
        raise HTTPException(404, "只能撤回自己发出的消息")
    return {"ok": True}


@app.delete("/api/characters/{cid}/messages/{mid}")
async def api_delete_message(cid: int, mid: int):
    """删除某条消息（本地删除）。"""
    if not db.delete_message(cid, mid):
        raise HTTPException(404, "消息不存在")
    return {"ok": True}


# ---------------- 聊天 ----------------
def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _parse_analysis(raw: str) -> dict:
    text = (raw or "").strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return {}
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


async def _analyze(settings: dict, char: dict, user_text: str, reply: str) -> dict:
    raw = await llm.json_reply(
        settings, prompts.build_analyze_prompt(char, user_text, reply)
    )
    data = _parse_analysis(raw)
    return {
        "memory": str(data.get("memory") or "").strip()[:80],
        "mood": str(data.get("mood") or "").strip()[:8],
    }


def split_reply(text: str, max_parts: int = 3) -> list[str]:
    """把一次模型回复拆成多条微信式短消息。"""
    text = (text or "").strip()
    if not text:
        return ["*沉默了一会儿* ……我刚刚有点走神，你说什么？"]
    parts = [p.strip() for p in re.split(r"\|\|\|\s*|\n{2,}", text) if p.strip()]
    # 丢掉只有动作描写或标点的碎片
    visible = [p for p in parts
               if re.sub(r"[*＊][^*＊]*[*＊]", "", p).strip(" 。！？!?…，,、~～")]
    if visible:
        parts = visible
    if len(parts) == 1 and len(parts[0]) > 40:
        sentences = re.findall(r"[^。！？!?…]+[。！？!?…]?", parts[0])
        sentences = [s.strip() for s in sentences if s.strip()]
        if len(sentences) >= 2:
            half = (len(sentences) + 1) // 2
            parts = ["".join(sentences[:half]), "".join(sentences[half:])]
    return (parts or [text])[:max_parts]


async def _make_audio(segments: list[str], settings: dict) -> list[str | None]:
    """为多条消息并发生成语音，失败的位置返回 None。"""
    if settings.get("tts_enabled", "0") != "1":
        return [None] * len(segments)
    names = [f"{uuid.uuid4().hex}.mp3" for _ in segments]
    results = await asyncio.gather(
        *[tts.synthesize(seg, db.AUDIO_DIR / name, settings)
          for seg, name in zip(segments, names)],
        return_exceptions=True,
    )
    return [name if result is True else None for name, result in zip(names, results)]


async def _stream_reply(cid: int, char: dict, settings: dict, messages: list[dict],
                        user_text: str):
    """流式生成回复事件（typing / message / meta），聊天与重新生成共用。"""
    yield _sse({"type": "typing"})
    # 模拟真人读消息 / 思考的停顿，避免秒回
    await asyncio.sleep(random.uniform(0.4, 1.0))

    reply = (await llm.complete(settings, messages)).strip()
    segments = split_reply(reply)

    sent: list[tuple[int, str]] = []
    for index, seg in enumerate(segments):
        if index > 0:
            yield _sse({"type": "typing"})
        await asyncio.sleep(random.uniform(0.5, 1.2))
        mid = db.add_message(cid, "assistant", seg)
        sent.append((mid, seg))
        yield _sse({"type": "message", "mid": mid, "text": seg})

    # 文字先到，语音随后补充到对应消息上
    audios = await _make_audio([seg for _, seg in sent], settings)
    for (mid, _), audio in zip(sent, audios):
        if audio:
            db.set_message_audio(mid, audio)
            yield _sse({"type": "audio", "mid": mid, "audio": audio})

    full_reply = "\n".join(seg for _, seg in sent)
    meta = {"memory": "", "mood": ""}
    try:
        meta = await _analyze(settings, char, user_text, full_reply)
    except Exception:
        pass

    memory_added = ""
    if meta["memory"]:
        db.add_memory(cid, meta["memory"])
        memory_added = meta["memory"]

    yield _sse({"type": "meta", "mood": meta["mood"], "memory": memory_added})


def _sse_response(stream) -> StreamingResponse:
    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/characters/{cid}/chat")
async def api_chat(cid: int, payload: ChatIn):
    char = db.get_character(cid)
    if not char:
        raise HTTPException(404, "角色不存在")
    text = payload.text.strip()
    if not text:
        raise HTTPException(400, "消息不能为空")
    quote = payload.quote.strip()[:300]

    settings = db.get_settings()
    memories = db.list_memories(cid, limit=30)

    user_mid = db.add_message(cid, "user", text, quote)
    history = db.get_messages(cid, limit=40)

    messages = [{"role": "system",
                 "content": prompts.build_system_prompt(char, memories, settings)}]
    messages += [{"role": m["role"], "content": m["content"]}
                 for m in history if not m["recalled"]]

    async def stream():
        try:
            yield _sse({"type": "start", "mid": user_mid})
            async for event in _stream_reply(cid, char, settings, messages, text):
                yield event
        except Exception as exc:
            yield _sse({"type": "error", "message": str(exc)})

    return _sse_response(stream)


@app.post("/api/characters/{cid}/regenerate")
async def api_regenerate(cid: int):
    """删除最后一条回复并重新生成。"""
    char = db.get_character(cid)
    if not char:
        raise HTTPException(404, "角色不存在")

    if db.delete_trailing_assistants(cid) == 0:
        raise HTTPException(400, "没有可重新生成的消息")

    settings = db.get_settings()
    memories = db.list_memories(cid, limit=30)
    history = db.get_messages(cid, limit=40)
    last_user = next((m["content"] for m in reversed(history)
                      if m["role"] == "user" and not m["recalled"]), "")

    messages = [{"role": "system",
                 "content": prompts.build_system_prompt(char, memories, settings)}]
    messages += [{"role": m["role"], "content": m["content"]}
                 for m in history if not m["recalled"]]

    async def stream():
        try:
            async for event in _stream_reply(cid, char, settings, messages, last_user):
                yield event
        except Exception as exc:
            yield _sse({"type": "error", "message": str(exc)})

    return _sse_response(stream)


@app.post("/api/characters/{cid}/proactive")
async def api_proactive(cid: int):
    """空闲时由 L 主动发消息。"""
    char = db.get_character(cid)
    if not char:
        raise HTTPException(404, "角色不存在")

    history = db.get_messages(cid, limit=20)
    if history:
        try:
            last_at = datetime.strptime(history[-1]["created_at"], "%Y-%m-%d %H:%M:%S")
            if (datetime.now() - last_at).total_seconds() < 120:
                return {"messages": []}
        except ValueError:
            pass

    settings = db.get_settings()
    memories = db.list_memories(cid, limit=30)
    messages = [{"role": "system",
                 "content": prompts.build_system_prompt(char, memories, settings)}]
    messages += [{"role": m["role"], "content": m["content"]}
                 for m in history if not m["recalled"]]
    messages.append({"role": "system", "content": prompts.proactive_instruction()})

    try:
        reply = (await llm.complete(settings, messages)).strip()
    except Exception as exc:
        raise HTTPException(502, f"生成主动消息失败：{exc}")

    segments = split_reply(reply, max_parts=2)
    audios = await _make_audio(segments, settings)
    out = []
    for seg, audio in zip(segments, audios):
        mid = db.add_message(cid, "assistant", seg, audio=audio)
        out.append({"mid": mid, "text": seg, "audio": audio})
    return {"messages": out}


# ---------------- 长期记忆 ----------------
@app.get("/api/characters/{cid}/memories")
async def api_memories(cid: int):
    return {"memories": db.list_memories(cid, limit=100)}


@app.delete("/api/characters/{cid}/memories/{mid}")
async def api_delete_memory(cid: int, mid: int):
    db.delete_memory(cid, mid)
    return {"ok": True}


@app.delete("/api/characters/{cid}/memories")
async def api_clear_memories(cid: int):
    db.clear_memories(cid)
    return {"ok": True}


# ---------------- 聊天背景 ----------------
@app.post("/api/background")
async def api_upload_background(file: UploadFile = File(...)):
    filename = _save_image(file, await file.read(), db.BACKGROUND_DIR)
    db.save_settings({"chat_bg": filename})
    return {"chat_bg": filename}


@app.delete("/api/background")
async def api_clear_background():
    db.save_settings({"chat_bg": ""})
    return {"ok": True}


# ---------------- 语音条 ----------------
class TtsPreviewIn(BaseModel):
    text: str = ""


@app.post("/api/tts/preview")
async def api_tts_preview(payload: TtsPreviewIn):
    settings = db.get_settings()
    if not (settings.get("tts_key") or "").strip():
        raise HTTPException(400, "请先填写 MiniMax API Key")
    text = payload.text.strip() or "你好呀，今天过得怎么样？我一直在等你。"
    name = f"{uuid.uuid4().hex}.mp3"
    ok = await tts.synthesize(text, db.AUDIO_DIR / name, settings)
    if not ok:
        raise HTTPException(502, "语音合成失败，请检查 Key、服务区域和音色")
    return {"audio": name}


# ---------------- 设置 ----------------
ALLOWED_SETTING_KEYS = {
    "provider", "api_base", "model", "ollama_base", "ollama_model", "temperature",
    "user_name", "user_call", "user_gender", "user_age",
    "proactive_enabled", "tts_enabled", "tts_region", "tts_voice", "tts_model",
}


@app.get("/api/settings")
async def api_get_settings():
    s = db.get_settings()
    return {
        "provider": s["provider"],
        "api_base": s["api_base"],
        "model": s["model"],
        "ollama_base": s["ollama_base"],
        "ollama_model": s["ollama_model"],
        "temperature": s["temperature"],
        "has_api_key": bool(s.get("api_key")),
        "user_name": s["user_name"],
        "user_call": s["user_call"],
        "user_gender": s["user_gender"],
        "user_age": s["user_age"],
        "chat_bg": s["chat_bg"],
        "proactive_enabled": s["proactive_enabled"],
        "tts_enabled": s["tts_enabled"],
        "tts_region": s["tts_region"],
        "tts_voice": s["tts_voice"],
        "tts_model": s["tts_model"],
        "has_tts_key": bool(s.get("tts_key")),
        "has_access_password": bool(s.get("access_hash")),
    }


@app.put("/api/settings")
async def api_save_settings(payload: dict):
    updates = {}
    for key in ALLOWED_SETTING_KEYS:
        if key in payload and payload[key] is not None:
            updates[key] = str(payload[key]).strip()
    if payload.get("clear_api_key"):
        updates["api_key"] = ""
    elif str(payload.get("api_key") or "").strip():
        updates["api_key"] = str(payload["api_key"]).strip()

    if payload.get("clear_tts_key"):
        updates["tts_key"] = ""
    elif str(payload.get("tts_key") or "").strip():
        updates["tts_key"] = str(payload["tts_key"]).strip()

    password_hash = ""
    password = str(payload.get("access_password") or "").strip()
    if password:
        password_hash = _hash_password(password)
        updates["access_hash"] = password_hash
    if payload.get("clear_access_password"):
        updates["access_hash"] = ""
        password_hash = ""

    db.save_settings(updates)
    resp = JSONResponse({"ok": True})
    if password_hash:
        # 设置密码后保持当前会话登录，避免立刻被踢出
        resp.set_cookie(AUTH_COOKIE, _auth_token(password_hash), max_age=AUTH_MAX_AGE,
                        httponly=True, samesite="lax", path="/")
    return resp
