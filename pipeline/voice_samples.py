"""음성 비교 샘플 만들기 → logs/voice_samples/*.mp3  (Actions '1. 릴스 자동 제작' 수동 실행에서 voice_samples 체크)"""
from __future__ import annotations

import tts
from common import ROOT, brand, log

TEXT = "눈밑 처짐, 그냥 두시나요? 시술 시간 오 분, 간편한 리프팅. 상담 및 문의는 더뷰티의원으로."
GEMINI_VOICES = ["Sulafat", "Achernar", "Vindemiatrix", "Aoede", "Kore"]


def main() -> None:
    out = ROOT / "logs" / "voice_samples"
    out.mkdir(parents=True, exist_ok=True)
    b = brand()
    for v in GEMINI_VOICES:
        try:
            tts.gemini(TEXT, out / f"gemini_{v}.mp3", v, b.get("말투", ""))
            log(f"샘플: gemini_{v}")
        except Exception as e:                               # noqa: BLE001
            log(f"샘플 실패 gemini_{v}: {e}")
    for v, r in [("ko-KR-SunHiNeural", "+0%"), ("ko-KR-InJoonNeural", "+0%")]:
        tts.edge(TEXT, out / f"edge_{v}.mp3", v, r)
        log(f"샘플: edge_{v}")


if __name__ == "__main__":
    main()
