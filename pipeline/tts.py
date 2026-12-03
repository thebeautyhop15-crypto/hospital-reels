"""나레이션 음성 엔진

  gemini : Gemini TTS (사람에 가까운 억양, 말투를 문장으로 지시 가능). 단어 시점 정보는 없어 자막 강조는 글자 수 비례로 맞춤
  edge   : Edge TTS (무료, 단어 시점 제공, 억양이 기계적)
config/brand.yml 의 '음성엔진'·'음성'·'말투'로 고르며, Gemini 가 실패하면 Edge TTS 로 자동 전환합니다.
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

TICK = 1e7           # Edge TTS 시간 단위(100ns)


# ---------------------------------------------------------------- Gemini TTS
def gemini(text: str, path: Path, voice: str, style: str, retries: int = 4, speed: float = 1.0) -> None:
    key = os.environ["GEMINI_API_KEY"]
    model = os.environ.get("GEMINI_TTS_MODEL") or "gemini-2.5-flash-preview-tts"
    prompt = f"{style}\n\n{text}" if style else text
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseModalities": ["AUDIO"],
                             "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}},
    }).encode()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    last = ""
    for i in range(retries):
        req = urllib.request.Request(url, data=body, method="POST",
                                     headers={"Content-Type": "application/json", "x-goog-api-key": key})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                data = json.load(r)
            part = data["candidates"][0]["content"]["parts"][0]["inlineData"]
            rate = 24000
            for kv in part.get("mimeType", "").split(";"):
                if kv.strip().startswith("rate="):
                    rate = int(kv.split("=")[1])
            pcm = base64.b64decode(part["data"])
            # 앞뒤 무음을 잘라야 자막 시점 추정이 맞음
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(rate), "-ac", "1", "-i", "-",
                            "-af", "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,"
                                   "areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.08,"
                                   "areverse" + (f",atempo={speed:.3f}" if abs(speed - 1) > 0.001 else ""),
                            "-c:a", "libmp3lame", "-q:a", "2", str(path)], input=pcm, check=True)
            return
        except urllib.error.HTTPError as e:
            last = f"{e.code} {e.read().decode(errors='replace')[:300]}"
            if e.code not in (429, 500, 503):
                break
            time.sleep(20 * (i + 1))              # 무료 등급 분당 요청 한도 대비
        except (KeyError, IndexError, json.JSONDecodeError) as e:
            last = f"응답 해석 실패: {e}"
            time.sleep(5)
    raise RuntimeError(f"Gemini TTS 실패: {last}")


# ---------------------------------------------------------------- Edge TTS
async def _edge(text: str, path: Path, voice: str, rate: str) -> list[dict]:
    import edge_tts
    com = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    bounds = []
    with open(path, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                bounds.append({"text": ch["text"], "start": ch["offset"] / TICK,
                               "end": (ch["offset"] + ch["duration"]) / TICK})
    return bounds


def edge(text: str, path: Path, voice: str, rate: str) -> list[dict]:
    return asyncio.run(_edge(text, path, voice, rate))


LAST_ERROR: list[str] = []


def synthesize(text: str, path: Path, b: dict) -> tuple[list[dict], str]:
    """→ (단어 시점 목록, 사용한 엔진). 실패하면 예외."""
    engine = str(b.get("음성엔진", "edge")).lower()
    if engine == "gemini" and os.environ.get("GEMINI_API_KEY"):
        try:
            gemini(text, path, b.get("제미나이음성", "Sulafat"), b.get("말투", ""),
                   speed=float(b.get("제미나이속도", 1.0)))
            return [], "gemini"
        except Exception as e:                                # noqa: BLE001
            print(f"  Gemini TTS 실패 → Edge TTS 로 대신: {e}")
            LAST_ERROR.append(str(e)[:300])
    return edge(text, path, b.get("음성", "ko-KR-SunHiNeural"), b.get("말하기속도", "+0%")), "edge"
