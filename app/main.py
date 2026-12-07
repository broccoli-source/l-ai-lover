"""L · AI 恋人 —— FastAPI 后端。"""
import asyncio
import json
import random
import re
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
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


# ---------------- 基础页面 ----------------
@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


class ChatIn(BaseModel):
    text: str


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


@app.get("/api/characters/{cid}/messages")
async def api_messages(cid: int):
    if not db.get_character(cid):
        raise HTTPException(404, "角色不存在")
    return {"messages": db.get_messages(cid, limit=200)}


@app.delete("/api/characters/{cid}/messages")
async def api_clear_messages(cid: int):
    db.clear_messages(cid)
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
    """并发为多条消息生成语音，失败的位置返回 None。"""
    if settings.get("voice_enabled", "1") != "1":
        return [None] * len(segments)
    voice = settings.get("voice_name") or "zh-CN-YunxiNeural"
    names = [f"{uuid.uuid4().hex}.mp3" for _ in segments]
    results = await asyncio.gather(
        *[tts.synthesize(seg, voice, db.AUDIO_DIR / name)
          for seg, name in zip(segments, names)],
        return_exceptions=True,
    )
    return [name if result is True else None for name, result in zip(names, results)]


@app.post("/api/characters/{cid}/chat")
async def api_chat(cid: int, payload: ChatIn):
    char = db.get_character(cid)
    if not char:
        raise HTTPException(404, "角色不存在")
    text = payload.text.strip()
    if not text:
        raise HTTPException(400, "消息不能为空")

    settings = db.get_settings()
    memories = db.list_memories(cid, limit=30)

    db.add_message(cid, "user", text)
    history = db.get_messages(cid, limit=40)

    messages = [{"role": "system",
                 "content": prompts.build_system_prompt(char, memories, settings)}]
    messages += [{"role": m["role"], "content": m["content"]} for m in history]

    async def stream():
        try:
            yield _sse({"type": "start"})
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
            last_index = len(sent) - 1
            for index, ((mid, _), audio) in enumerate(zip(sent, audios)):
                if audio:
                    db.update_message_audio(mid, audio)
                    yield _sse({"type": "audio", "mid": mid, "audio": audio,
                                "last": index == last_index})

            full_reply = "\n".join(seg for _, seg in sent)
            meta = {"memory": "", "mood": ""}
            try:
                meta = await _analyze(settings, char, text, full_reply)
            except Exception:
                pass

            memory_added = ""
            if meta["memory"]:
                db.add_memory(cid, meta["memory"])
                memory_added = meta["memory"]

            yield _sse({
                "type": "meta",
                "mood": meta["mood"],
                "memory": memory_added,
            })
        except Exception as exc:
            yield _sse({"type": "error", "message": str(exc)})

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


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
    messages += [{"role": m["role"], "content": m["content"]} for m in history]
    messages.append({"role": "system", "content": prompts.proactive_instruction()})

    try:
        reply = (await llm.complete(settings, messages)).strip()
    except Exception as exc:
        raise HTTPException(502, f"生成主动消息失败：{exc}")

    segments = split_reply(reply, max_parts=2)
    audios = await _make_audio(segments, settings)
    out = []
    for seg, audio in zip(segments, audios):
        mid = db.add_message(cid, "assistant", seg, audio)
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


# ---------------- 设置 ----------------
ALLOWED_SETTING_KEYS = {
    "provider", "api_base", "model", "ollama_base", "ollama_model", "temperature",
    "user_name", "user_call", "user_gender", "user_age", "voice_name", "voice_enabled",
    "proactive_enabled",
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
        "voice_name": s["voice_name"],
        "voice_enabled": s["voice_enabled"],
        "proactive_enabled": s["proactive_enabled"],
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
    db.save_settings(updates)
    return {"ok": True}
