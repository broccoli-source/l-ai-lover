"""MiniMax 语音合成：把一条消息的文字转成 mp3 语音条。"""
import re
from pathlib import Path

import httpx

ACTION_RE = re.compile(r"\*[^*\n]+\*")
URL_RE = re.compile(r"https?://\S+")
EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF]")
MARK_RE = re.compile(r"[#*_`~>\[\]()]")

MAX_CHARS = 300

REGION_HOSTS = {
    "cn": "https://api.minimaxi.com",
    "global": "https://api.minimax.io",
}


def prepare_text(text: str) -> str:
    """去掉动作描写、表情、链接和 markdown 符号，只保留可朗读内容。"""
    clean = ACTION_RE.sub("", text or "")
    clean = URL_RE.sub("", clean)
    clean = EMOJI_RE.sub("", clean)
    clean = MARK_RE.sub("", clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean[:MAX_CHARS]


async def synthesize(text: str, dest: Path, settings: dict) -> bool:
    """调用 MiniMax TTS，成功返回 True；没配置 Key 或失败返回 False。"""
    key = (settings.get("tts_key") or "").strip()
    if not key:
        return False
    clean = prepare_text(text)
    if not clean:
        return False

    region = settings.get("tts_region") or "cn"
    host = REGION_HOSTS.get(region, REGION_HOSTS["cn"])
    voice = settings.get("tts_voice") or "female-shaonv"
    model = settings.get("tts_model") or "speech-02-hd"

    payload = {
        "model": model,
        "text": clean,
        "stream": False,
        "language_boost": "auto",
        "voice_setting": {
            "voice_id": voice,
            "speed": 1.0,
            "vol": 1.0,
            "pitch": 0,
        },
        "audio_setting": {
            "sample_rate": 32000,
            "bitrate": 128000,
            "format": "mp3",
            "channel": 1,
        },
    }

    try:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                f"{host}/v1/t2a_v2",
                headers={"Authorization": f"Bearer {key}"},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        status = (data.get("base_resp") or {}).get("status_code", 0)
        if status != 0:
            print(f"[tts] MiniMax 返回错误：{data.get('base_resp')}")
            return False
        audio_hex = (data.get("data") or {}).get("audio") or ""
        if not audio_hex:
            print("[tts] MiniMax 返回空音频")
            return False
        dest.write_bytes(bytes.fromhex(audio_hex))
        return dest.exists() and dest.stat().st_size > 512
    except Exception as exc:
        print(f"[tts] 合成失败：{exc}")
        return False
