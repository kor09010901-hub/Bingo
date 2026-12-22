"""② 中身の把握: 動画ごとに長さ・動き・音量・文字起こし・静止画を取り出す。

結果は素材フォルダの .shorts_work/ に保存し、同じ動画をもう一度解析しない
（記事の「状態は会話ではなくファイルに持つ」）。
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import wave
from pathlib import Path

import numpy as np

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm"}
ANALYSIS_VERSION = 1


def run(cmd: list[str], binary: bool = False):
    result = subprocess.run(cmd, capture_output=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(
            f"コマンドが失敗しました: {' '.join(cmd[:3])} ...\n"
            + result.stderr.decode("utf-8", "replace")[-800:]
        )
    return result.stdout if binary else result.stdout.decode("utf-8", "replace")


def find_videos(folder: Path) -> list[Path]:
    return sorted(
        p for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() in VIDEO_EXTS and not p.name.startswith(".")
    )


def probe(path: Path) -> dict:
    info = json.loads(run([
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ]))
    video = next((s for s in info["streams"] if s.get("codec_type") == "video"), None)
    if video is None:
        raise RuntimeError(f"{path.name} に映像がありません")
    width, height = int(video["width"]), int(video["height"])
    rotation = 0
    for side in video.get("side_data_list", []) or []:
        if "rotation" in side:
            rotation = abs(int(side["rotation"]))
    if rotation in (90, 270):
        width, height = height, width
    return {
        "duration": float(info["format"]["duration"]),
        "width": width,
        "height": height,
        "orientation": "縦" if height > width else "横",
        "has_audio": any(s.get("codec_type") == "audio" for s in info["streams"]),
    }


def motion_per_second(path: Path, duration: float) -> list[float]:
    """1秒ごとの「動きの大きさ」(0〜100)。セット中か休憩中かを見分ける材料。"""
    fps = 4
    w, h = 64, 64
    raw = run([
        "ffmpeg", "-v", "error", "-i", str(path),
        "-vf", f"fps={fps},scale={w}:{h},format=gray",
        "-f", "rawvideo", "-",
    ], binary=True)
    frames = np.frombuffer(raw, dtype=np.uint8)
    n = len(frames) // (w * h)
    if n < 2:
        return [0.0] * max(1, int(duration))
    frames = frames[: n * w * h].reshape(n, w * h).astype(np.int16)
    diffs = np.abs(np.diff(frames, axis=0)).mean(axis=1)
    seconds = int(np.ceil(duration))
    out = []
    for s in range(seconds):
        chunk = diffs[s * fps:(s + 1) * fps]
        out.append(float(chunk.mean()) if len(chunk) else 0.0)
    peak = max(out) or 1.0
    return [round(v / peak * 100, 1) for v in out]


def extract_audio(path: Path, wav: Path) -> None:
    run([
        "ffmpeg", "-v", "error", "-y", "-i", str(path),
        "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav),
    ])


def read_wav(wav: Path) -> np.ndarray:
    with wave.open(str(wav), "rb") as wf:
        return np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)


def loudness_per_second(data: np.ndarray, duration: float) -> list[float]:
    """1秒ごとの音量(dB)。無音、喋り、ラストレップの声などの手がかり。"""
    sr = 16000
    out = []
    for s in range(int(np.ceil(duration))):
        chunk = data[s * sr:(s + 1) * sr].astype(np.float32)
        if len(chunk) == 0:
            out.append(-90.0)
            continue
        rms = np.sqrt(np.mean(chunk ** 2)) + 1e-9
        out.append(round(float(20 * np.log10(rms / 32768)), 1))
    return out


_whisper_model = None


def transcribe(data: np.ndarray, model_size: str) -> list[dict]:
    global _whisper_model
    from faster_whisper import WhisperModel

    if _whisper_model is None:
        print(f"  文字起こしモデル({model_size})を準備中…初回はダウンロードに数分かかります")
        _whisper_model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, _ = _whisper_model.transcribe(
        data.astype(np.float32) / 32768.0, language="ja", vad_filter=True, beam_size=1,
    )
    return [
        {"start": round(s.start, 1), "end": round(s.end, 1), "text": s.text.strip()}
        for s in segments if s.text.strip()
    ]


def extract_frames(path: Path, out_dir: Path, times: list[float]) -> list[dict]:
    out_dir.mkdir(parents=True, exist_ok=True)
    frames = []
    for t in times:
        img = out_dir / f"{t:08.1f}.jpg"
        if not img.exists():
            run([
                "ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(path),
                "-frames:v", "1", "-vf", "scale=384:-2", "-q:v", "5", str(img),
            ])
        if img.exists():
            frames.append({"time": t, "path": str(img)})
    return frames


def _fingerprint(path: Path) -> str:
    st = path.stat()
    key = f"{path.name}|{st.st_size}|{int(st.st_mtime)}|{ANALYSIS_VERSION}"
    return hashlib.sha1(key.encode()).hexdigest()[:12]


def analyze_video(path: Path, work_dir: Path, settings: dict) -> dict:
    fp = _fingerprint(path)
    vdir = work_dir / f"{path.stem}_{fp}"
    cache = vdir / "analysis.json"
    if cache.exists():
        print(f"  {path.name}: 解析済み（保存した結果を使います）")
        return json.loads(cache.read_text(encoding="utf-8"))

    vdir.mkdir(parents=True, exist_ok=True)
    print(f"  {path.name}: 長さと向きを確認")
    info = probe(path)
    duration = info["duration"]

    print(f"  {path.name}: 動きを解析")
    motion = motion_per_second(path, duration)

    loudness, transcript = [], []
    if info["has_audio"]:
        wav = vdir / "audio.wav"
        extract_audio(path, wav)
        samples = read_wav(wav)
        loudness = loudness_per_second(samples, duration)
        print(f"  {path.name}: 文字起こし")
        transcript = transcribe(samples, settings["whisper_model"])
        wav.unlink(missing_ok=True)

    result = {
        "file": path.name,
        "path": str(path),
        **info,
        "motion": motion,
        "loudness": loudness,
        "transcript": transcript,
        "frames_dir": str(vdir / "frames"),
    }
    cache.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


def pick_frames(analyses: list[dict], max_frames: int) -> dict[str, list[dict]]:
    """AIに見せる静止画を、全素材の合計が max_frames 枚に収まるよう等間隔で選ぶ。"""
    total = sum(a["duration"] for a in analyses) or 1
    interval = max(2.0, total / max_frames)
    picked = {}
    for a in analyses:
        times, t = [], interval / 2
        while t < a["duration"]:
            times.append(round(t, 1))
            t += interval
        picked[a["file"]] = extract_frames(Path(a["path"]), Path(a["frames_dir"]), times)
    return picked
