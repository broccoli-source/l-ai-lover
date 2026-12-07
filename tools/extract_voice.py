"""
从视频音轨中提取干净人声 + 切出最佳参考片段。

用法：python tools/extract_voice.py <input.wav> [--out-dir data/voice_ref]
"""
import argparse
import sys
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf


def spectral_subtraction(y: np.ndarray, sr: int, n_fft: int = 2048,
                         hop_length: int = 512, reduction: float = 2.0) -> np.ndarray:
    """基于静音段估计噪声频谱，做谱减去噪（轻量 BGM 抑制）。"""
    # STFT
    S = np.abs(librosa.stft(y, n_fft=n_fft, hop_length=hop_length))
    phase = np.angle(librosa.stft(y, n_fft=n_fft, hop_length=hop_length))

    # 用能量最低的 10% 帧估计噪声频谱
    frame_energy = S.mean(axis=0)
    noise_frames = np.argsort(frame_energy)[: max(1, int(S.shape[1] * 0.1))]
    noise_spec = S[:, noise_frames].mean(axis=1, keepdims=True)

    # 减去噪声（上限钳位避免负值）
    S_clean = np.maximum(S - reduction * noise_spec, S * 0.02)

    # iSTFT
    Y_clean = S_clean * np.exp(1j * phase)
    y_clean = librosa.istft(Y_clean, hop_length=hop_length, length=len(y))
    return y_clean


def detect_speech_segments(y: np.ndarray, sr: int, min_len: float = 0.8) -> list:
    """用能量 + 过零率找语音段，返回 [(start_sec, end_sec), ...]"""
    frame_len = int(sr * 0.03)  # 30ms
    hop = frame_len // 2
    rms = librosa.feature.rms(y=y, frame_length=frame_len, hop_length=hop)[0]
    zcr = librosa.feature.zero_crossing_rate(y=y, frame_length=frame_len, hop_length=hop)[0]

    rms_thresh = rms.mean() * 0.4
    zcr_thresh = zcr.mean() + 0.02

    speech_mask = (rms > rms_thresh) | (zcr > zcr_thresh)
    segments, start = [], None
    for i, is_sp in enumerate(speech_mask):
        t = i * hop / sr
        if is_sp and start is None:
            start = t
        elif not is_sp and start is not None:
            if t - start >= min_len:
                segments.append((start, t))
            start = None
    if start is not None and len(y) / sr - start >= min_len:
        segments.append((start, len(y) / sr))
    return segments


def score_segment(y_seg: np.ndarray, sr: int) -> float:
    """给片段打分：语音占比 + 能量稳定性（越高越好）。"""
    if len(y_seg) < sr:
        return 0.0
    rms = librosa.feature.rms(y=y_seg)[0]
    low_energy_ratio = (rms < rms.mean() * 0.3).mean()
    stability = 1.0 - min(rms.std() / (rms.mean() + 1e-6), 1.0)
    # 惩罚开头/结尾静音
    return stability * (1.0 - low_energy_ratio * 0.5)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", help="视频提取出来的原始 wav")
    ap.add_argument("--out-dir", default="data/voice_ref")
    ap.add_argument("--target-sec", type=float, default=8.0,
                    help="希望切出的参考音频秒数")
    args = ap.parse_args()

    in_path = Path(args.input)
    if not in_path.exists():
        print(f"[ERR] 找不到输入文件: {in_path}")
        sys.exit(1)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"[1/4] 加载音频: {in_path}")
    y, sr = librosa.load(str(in_path), sr=16000, mono=True)
    duration = len(y) / sr
    print(f"      时长 {duration:.1f}s, 采样率 {sr}, 样本 {len(y)}")

    print("[2/4] 谱减去噪（抑制轻量 BGM / 环境底噪）")
    y_denoise = spectral_subtraction(y, sr, reduction=2.0)
    sf.write(str(out_dir / "denoised_full.wav"), y_denoise, sr)
    print(f"      已保存 denoised_full.wav ({(out_dir/'denoised_full.wav').stat().st_size/1024:.0f} KB)")

    print("[3/4] 检测语音段，挑选最干净的 8s")
    segments = detect_speech_segments(y_denoise, sr, min_len=1.0)
    print(f"      检测到 {len(segments)} 段语音")
    for i, (s, e) in enumerate(segments[:10]):
        print(f"        #{i}: {s:.1f}s – {e:.1f}s ({e-s:.1f}s)")

    # 从每个语音段里找最稳定的 target_sec 窗口
    best_score, best_start = -1.0, 0.0
    target = args.target_sec
    for s, e in segments:
        seg_len = e - s
        if seg_len < 2.0:
            continue
        win = min(target, seg_len)
        n_windows = max(1, int((seg_len - win) / 0.5))
        for k in range(n_windows):
            t0 = s + k * 0.5
            t1 = t0 + win
            i0, i1 = int(t0 * sr), int(t1 * sr)
            score = score_segment(y_denoise[i0:i1], sr)
            if score > best_score:
                best_score, best_start = score, t0

    i0 = int(best_start * sr)
    i1 = min(i0 + int(target * sr), len(y_denoise))
    y_ref = y_denoise[i0:i1]
    ref_path = out_dir / "reference.wav"
    sf.write(str(ref_path), y_ref, sr)
    print(f"[4/4] 最佳参考片段: {best_start:.1f}s – {i1/sr:.1f}s ({(i1-i0)/sr:.1f}s, score={best_score:.3f})")
    print(f"      已保存 {ref_path}")
    print("\n建议：用播放器听一下 reference.wav，如果不满意告诉我时间点，我手动切。")


if __name__ == "__main__":
    main()
