"""语音条合成：使用 edge-tts 生成中文 MP3。"""
import re
from pathlib import Path

import edge_tts

ACTION_RE = re.compile(r"\*[^*\n]+\*")
URL_RE = re.compile(r"https?://\S+")
EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF]")
MARK_RE = re.compile(r"[#*_`~>\[\]()]")

MAX_CHARS = 400


def prepare_text(text: str) -> str:
    """去掉动作描写、表情、链接和 markdown 符号，只保留可朗读内容。"""
    clean = ACTION_RE.sub("", text or "")
    clean = URL_RE.sub("", clean)
    clean = EMOJI_RE.sub("", clean)
    clean = MARK_RE.sub("", clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean[:MAX_CHARS]


async def synthesize(text: str, voice: str, dest: Path) -> bool:
    clean = prepare_text(text)
    if not clean:
        return False
    communicate = edge_tts.Communicate(clean, voice, rate="-4%", pitch="-2Hz")
    await communicate.save(str(dest))
    return dest.exists() and dest.stat().st_size > 512
