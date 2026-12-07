"""L · AI 恋人 —— FastAPI 后端。"""
import asyncio
import hashlib
import hmac
import json
import random
import re
import secrets
import time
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


# ---------------- 账号（注册 / 登录 / 个人资料） ----------------
USER_COOKIE = "l_user"
USER_MAX_AGE = 30 * 24 * 3600
PUBLIC_PATHS = {"/", "/favicon.ico", "/api/auth", "/api/register", "/api/login", "/api/logout"}
PUBLIC_PREFIXES = ("/static/", "/media/", "/backgrounds/", "/audio/")


PBKDF2_ITERATIONS = 260_000
PASSWORD_MAX = 128


def _hash_password(password: str, salt: str | None = None) -> str:
    """PBKDF2-HMAC-SHA256 存储密码，慢哈希可抵抗离线爆破。"""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                 bytes.fromhex(salt), PBKDF2_ITERATIONS).hex()
    return f"pbkdf2${PBKDF2_ITERATIONS}${salt}${digest}"


def _check_password(password: str, stored: str) -> bool:
    if stored.startswith("pbkdf2$"):
        try:
            _, iterations, salt, digest = stored.split("$", 3)
            expected = hashlib.pbkdf2_hmac(
                "sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iterations)
            ).hex()
        except (ValueError, TypeError):
            return False
        return hmac.compare_digest(expected, digest)
    # 兼容早期 sha256(salt + password) 格式
    try:
        salt, digest = stored.split("$", 1)
    except ValueError:
        return False
    expected = hashlib.sha256((salt + password).encode("utf-8")).hexdigest()
    return hmac.compare_digest(expected, digest)


def _user_secret() -> str:
    secret = db.get_settings().get("user_secret", "")
    if secret:
        return secret
    return db.ensure_setting("user_secret", secrets.token_hex(32))


def _user_cookie(user: dict) -> str:
    """Cookie 签名绑定密码哈希：改密后旧 Cookie 立即失效。"""
    uid = user["uid"]
    sig = hmac.new(_user_secret().encode(),
                   f"{uid}:{user['password']}".encode("utf-8"),
                   hashlib.sha256).hexdigest()
    return f"{uid}.{sig}"


def _user_from_cookie(value: str) -> dict | None:
    if not value or "." not in value:
        return None
    uid, sig = value.rsplit(".", 1)
    user = db.get_user_by_uid(uid)
    if not user:
        return None
    expected = hmac.new(_user_secret().encode(),
                        f"{uid}:{user['password']}".encode("utf-8"),
                        hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    return user


# 简单的内存限流：防暴力破解 / 批量注册（单实例部署足够）
_rate: dict[str, list[float]] = {}


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _too_many(key: str, limit: int, window: float) -> bool:
    now = time.monotonic()
    hits = [t for t in _rate.get(key, []) if now - t < window]
    _rate[key] = hits
    return len(hits) >= limit


def _hit(key: str) -> None:
    now = time.monotonic()
    _rate.setdefault(key, []).append(now)
    if len(_rate) > 2000:
        cutoff = now - 3600
        for stale in [k for k, v in _rate.items() if not v or v[-1] < cutoff]:
            _rate.pop(stale, None)


def _reset(key: str) -> None:
    _rate.pop(key, None)


def _cookie_secure(request: Request) -> bool:
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    return proto == "https"


def _public_user(user: dict) -> dict:
    return {
        "uid": user["uid"],
        "username": user["username"],
        "nickname": user["nickname"],
        "call_name": user["call_name"],
        "gender": user["gender"],
        "age": user["age"],
        "avatar": user["avatar"],
        "created_at": user["created_at"],
        "is_admin": bool(user.get("is_admin")),
    }


def _require_admin(request: Request) -> None:
    user = getattr(request.state, "user", None)
    if not (user and user.get("is_admin")):
        raise HTTPException(403, "只有管理员可以修改这项设置")


def _user_settings(request: Request) -> dict:
    """全局设置 + 当前账号的个人资料（称呼 / 性别 / 年龄跟随账号）。"""
    settings = db.get_settings()
    user = getattr(request.state, "user", None)
    if user:
        settings = dict(settings)
        settings["user_name"] = user["nickname"] or user["username"]
        settings["user_call"] = user["call_name"]
        settings["user_gender"] = user["gender"]
        settings["user_age"] = user["age"]
    return settings


class RegisterIn(BaseModel):
    username: str
    password: str
    nickname: str = ""


class LoginIn(BaseModel):
    username: str
    password: str


class UserProfileIn(BaseModel):
    nickname: str = ""
    call_name: str = ""
    gender: str = ""
    age: str = ""


class PasswordIn(BaseModel):
    old: str = ""
    new: str = ""


@app.middleware("http")
async def user_guard(request: Request, call_next):
    """登录后 request.state.device 即账号 uid，聊天与记忆按账号隔离。"""
    token = request.cookies.get(USER_COOKIE, "")
    user = _user_from_cookie(token) if token else None
    request.state.user = user
    request.state.device = user["uid"] if user else ""
    path = request.url.path
    public = path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES)
    if not public and not user:
        if path.startswith("/api/"):
            return JSONResponse({"detail": "请先登录"}, status_code=401)
        return RedirectResponse("/", status_code=302)
    return await call_next(request)


@app.get("/api/auth")
async def api_auth(request: Request):
    user = request.state.user
    return {"ok": bool(user), "user": _public_user(user) if user else None}


@app.post("/api/register")
async def api_register(payload: RegisterIn, request: Request):
    username = payload.username.strip()
    password = payload.password
    if not 2 <= len(username) <= 20:
        raise HTTPException(400, "用户名需要 2–20 个字符")
    if not 6 <= len(password) <= PASSWORD_MAX:
        raise HTTPException(400, "密码需要 6–128 位")
    ip = _client_ip(request)
    if _too_many(f"reg:{ip}", 10, 3600):
        raise HTTPException(429, "注册太频繁，请稍后再试")
    _hit(f"reg:{ip}")
    if db.get_user_by_username(username):
        raise HTTPException(409, "用户名已被占用")
    first = db.count_users() == 0
    user = db.create_user(username, _hash_password(password),
                          payload.nickname.strip()[:20], is_admin=first)
    if first:
        # 第一个账号（管理员）承接旧版本的聊天记录和“关于你”
        s = db.get_settings()
        if s.get("user_call") or s.get("user_gender") or s.get("user_age"):
            db.update_user_profile(user["uid"], user["nickname"], s.get("user_call", ""),
                                   s.get("user_gender", ""), s.get("user_age", ""))
            user = db.get_user_by_uid(user["uid"])
    if not db.claim_legacy(user["uid"]):
        db.add_greetings(user["uid"])
    resp = JSONResponse({"ok": True, "user": _public_user(user)})
    resp.set_cookie(USER_COOKIE, _user_cookie(user), max_age=USER_MAX_AGE,
                    httponly=True, samesite="lax", path="/",
                    secure=_cookie_secure(request))
    return resp


@app.post("/api/login")
async def api_login(payload: LoginIn, request: Request):
    username = payload.username.strip()
    password = payload.password
    if len(password) > PASSWORD_MAX:
        raise HTTPException(401, "用户名或密码错误")
    ip = _client_ip(request)
    user_key = f"login:{ip}:{username.lower()}"
    ip_key = f"loginip:{ip}"
    if _too_many(user_key, 10, 300) or _too_many(ip_key, 30, 300):
        raise HTTPException(429, "尝试次数过多，请 5 分钟后再试")
    user = db.get_user_by_username(username)
    if not user or not _check_password(password, user["password"]):
        _hit(user_key)
        _hit(ip_key)
        raise HTTPException(401, "用户名或密码错误")
    _reset(user_key)
    if not user["password"].startswith("pbkdf2$"):
        # 旧格式哈希在登录成功时自动升级
        db.set_user_password(user["uid"], _hash_password(password))
        user = db.get_user_by_uid(user["uid"])
    resp = JSONResponse({"ok": True, "user": _public_user(user)})
    resp.set_cookie(USER_COOKIE, _user_cookie(user), max_age=USER_MAX_AGE,
                    httponly=True, samesite="lax", path="/",
                    secure=_cookie_secure(request))
    return resp


@app.post("/api/logout")
async def api_logout(request: Request):
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(USER_COOKIE, path="/", secure=_cookie_secure(request))
    return resp


@app.put("/api/me")
async def api_update_me(payload: UserProfileIn, request: Request):
    user = request.state.user
    nickname = payload.nickname.strip()[:20] or user["nickname"]
    db.update_user_profile(user["uid"], nickname, payload.call_name.strip()[:20],
                           payload.gender.strip()[:4], payload.age.strip()[:3])
    return {"user": _public_user(db.get_user_by_uid(user["uid"]))}


@app.put("/api/me/password")
async def api_change_password(payload: PasswordIn, request: Request):
    user = request.state.user
    if not _check_password(payload.old, user["password"]):
        raise HTTPException(400, "原密码不正确")
    if not 6 <= len(payload.new) <= PASSWORD_MAX:
        raise HTTPException(400, "新密码需要 6–128 位")
    db.set_user_password(user["uid"], _hash_password(payload.new))
    # 重新签发 Cookie（旧 Cookie 因签名绑定旧密码而立即失效）
    updated = db.get_user_by_uid(user["uid"])
    resp = JSONResponse({"ok": True})
    resp.set_cookie(USER_COOKIE, _user_cookie(updated), max_age=USER_MAX_AGE,
                    httponly=True, samesite="lax", path="/",
                    secure=_cookie_secure(request))
    return resp


@app.post("/api/me/avatar")
async def api_user_avatar(request: Request, avatar: UploadFile = File(...)):
    user = request.state.user
    filename = _save_image(avatar, await avatar.read(), db.AVATAR_DIR)
    db.set_user_avatar(user["uid"], filename)
    return {"user": _public_user(db.get_user_by_uid(user["uid"]))}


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
async def api_update_avatar(request: Request, avatar: UploadFile = File(...)):
    _require_admin(request)
    characters = db.list_characters()
    if not characters:
        raise HTTPException(404, "角色不存在")
    char = characters[0]
    filename = _save_image(avatar, await avatar.read(), db.AVATAR_DIR)
    db.set_avatar(char["id"], filename)
    return {"character": db.get_character(char["id"])}


@app.put("/api/characters/{cid}/profile")
async def api_update_profile(cid: int, payload: CharacterProfileIn, request: Request):
    """修改角色人设：名字 / 人设 / 开场白（仅管理员）。"""
    _require_admin(request)
    char = db.get_character(cid)
    if not char:
        raise HTTPException(404, "角色不存在")
    name = payload.name.strip()[:20] or char["name"]
    persona = payload.persona.strip()[:6000] or char["persona"]
    greeting = payload.greeting.strip()[:500] or char["greeting"]
    db.update_character_profile(cid, name, persona, greeting)
    if greeting != char["greeting"]:
        db.replace_greeting_message(cid, request.state.device, greeting)
    return {"character": db.get_character(cid)}


@app.get("/api/characters/{cid}/messages")
async def api_messages(cid: int, request: Request):
    if not db.get_character(cid):
        raise HTTPException(404, "角色不存在")
    return {"messages": db.get_messages(cid, request.state.device, limit=200)}


@app.delete("/api/characters/{cid}/messages")
async def api_clear_messages(cid: int, request: Request):
    db.clear_messages(cid, request.state.device)
    return {"ok": True}


@app.post("/api/characters/{cid}/messages/{mid}/recall")
async def api_recall_message(cid: int, mid: int, request: Request):
    """撤回自己发出的某条消息（微信式）。"""
    if not db.recall_message(cid, request.state.device, mid):
        raise HTTPException(404, "只能撤回自己发出的消息")
    return {"ok": True}


@app.delete("/api/characters/{cid}/messages/{mid}")
async def api_delete_message(cid: int, mid: int, request: Request):
    """删除某条消息（本地删除）。"""
    if not db.delete_message(cid, request.state.device, mid):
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


async def _stream_reply(cid: int, sid: str, char: dict, settings: dict, messages: list[dict],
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
        mid = db.add_message(cid, sid, "assistant", seg)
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
        db.add_memory(cid, sid, meta["memory"])
        memory_added = meta["memory"]

    yield _sse({"type": "meta", "mood": meta["mood"], "memory": memory_added})


def _sse_response(stream) -> StreamingResponse:
    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/characters/{cid}/chat")
async def api_chat(cid: int, payload: ChatIn, request: Request):
    char = db.get_character(cid)
    if not char:
        raise HTTPException(404, "角色不存在")
    text = payload.text.strip()
    if not text:
        raise HTTPException(400, "消息不能为空")
    quote = payload.quote.strip()[:300]
    sid = request.state.device

    settings = _user_settings(request)
    memories = db.list_memories(cid, sid, limit=30)

    user_mid = db.add_message(cid, sid, "user", text, quote)
    history = db.get_messages(cid, sid, limit=40)

    messages = [{"role": "system",
                 "content": prompts.build_system_prompt(char, memories, settings)}]
    messages += [{"role": m["role"], "content": m["content"]}
                 for m in history if not m["recalled"]]

    async def stream():
        try:
            yield _sse({"type": "start", "mid": user_mid})
            async for event in _stream_reply(cid, sid, char, settings, messages, text):
                yield event
        except Exception as exc:
            yield _sse({"type": "error", "message": str(exc)})

    return _sse_response(stream)


@app.post("/api/characters/{cid}/regenerate")
async def api_regenerate(cid: int, request: Request):
    """删除最后一条回复并重新生成。"""
    char = db.get_character(cid)
    if not char:
        raise HTTPException(404, "角色不存在")
    sid = request.state.device

    if db.delete_trailing_assistants(cid, sid) == 0:
        raise HTTPException(400, "没有可重新生成的消息")

    settings = _user_settings(request)
    memories = db.list_memories(cid, sid, limit=30)
    history = db.get_messages(cid, sid, limit=40)
    last_user = next((m["content"] for m in reversed(history)
                      if m["role"] == "user" and not m["recalled"]), "")

    messages = [{"role": "system",
                 "content": prompts.build_system_prompt(char, memories, settings)}]
    messages += [{"role": m["role"], "content": m["content"]}
                 for m in history if not m["recalled"]]

    async def stream():
        try:
            async for event in _stream_reply(cid, sid, char, settings, messages, last_user):
                yield event
        except Exception as exc:
            yield _sse({"type": "error", "message": str(exc)})

    return _sse_response(stream)


@app.post("/api/characters/{cid}/proactive")
async def api_proactive(cid: int, request: Request):
    """空闲时由 L 主动发消息。"""
    char = db.get_character(cid)
    if not char:
        raise HTTPException(404, "角色不存在")
    sid = request.state.device

    history = db.get_messages(cid, sid, limit=20)
    if history:
        try:
            last_at = datetime.strptime(history[-1]["created_at"], "%Y-%m-%d %H:%M:%S")
            if (datetime.now() - last_at).total_seconds() < 120:
                return {"messages": []}
        except ValueError:
            pass

    settings = _user_settings(request)
    memories = db.list_memories(cid, sid, limit=30)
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
        mid = db.add_message(cid, sid, "assistant", seg, audio=audio)
        out.append({"mid": mid, "text": seg, "audio": audio})
    return {"messages": out}


# ---------------- 长期记忆 ----------------
@app.get("/api/characters/{cid}/memories")
async def api_memories(cid: int, request: Request):
    return {"memories": db.list_memories(cid, request.state.device, limit=100)}


@app.delete("/api/characters/{cid}/memories/{mid}")
async def api_delete_memory(cid: int, mid: int, request: Request):
    db.delete_memory(cid, request.state.device, mid)
    return {"ok": True}


@app.delete("/api/characters/{cid}/memories")
async def api_clear_memories(cid: int, request: Request):
    db.clear_memories(cid, request.state.device)
    return {"ok": True}


# ---------------- 聊天背景 ----------------
@app.post("/api/background")
async def api_upload_background(request: Request, file: UploadFile = File(...)):
    _require_admin(request)
    filename = _save_image(file, await file.read(), db.BACKGROUND_DIR)
    db.save_settings({"chat_bg": filename})
    return {"chat_bg": filename}


@app.delete("/api/background")
async def api_clear_background(request: Request):
    _require_admin(request)
    db.save_settings({"chat_bg": ""})
    return {"ok": True}


# ---------------- 语音条 ----------------
class TtsPreviewIn(BaseModel):
    text: str = ""


@app.post("/api/tts/preview")
async def api_tts_preview(payload: TtsPreviewIn, request: Request):
    _require_admin(request)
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
        "chat_bg": s["chat_bg"],
        "proactive_enabled": s["proactive_enabled"],
        "tts_enabled": s["tts_enabled"],
        "tts_region": s["tts_region"],
        "tts_voice": s["tts_voice"],
        "tts_model": s["tts_model"],
        "has_tts_key": bool(s.get("tts_key")),
    }


@app.put("/api/settings")
async def api_save_settings(payload: dict, request: Request):
    _require_admin(request)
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

    db.save_settings(updates)
    return {"ok": True}
