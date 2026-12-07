# -------- 运行时 --------
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000

WORKDIR /app

# edge-tts 输出的 mp3 可直接播放，ffmpeg 可选保留方便后续扩展
RUN apt-get update -qq \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# -------- 依赖 --------
COPY requirements.txt .
RUN pip install --upgrade pip \
    && pip install -r requirements.txt

# -------- 应用 --------
COPY app ./app
COPY main.py ./main.py

# data 目录挂持久化卷；空目录也必须存在
RUN mkdir -p /app/data/{avatars,backgrounds,audio}

EXPOSE ${PORT}

# Railway / Render 会注入 $PORT，统一用 main.py 或直接 uvicorn
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT}
