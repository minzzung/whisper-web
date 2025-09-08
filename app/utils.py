"""
유틸리티:
- 디렉터리 보장/작업 폴더 생성
- 초 → SRT 타임스탬프 변환
- SRT 파일 작성 (segments → .srt)
"""
import os
import uuid
from datetime import timedelta
from typing import Iterable, Dict, Any

def ensure_dir(path: str):
    os.makedirs(path, exist_ok=True)

def new_job_dir(base: str) -> tuple[str, str]:
    """outputs/<job_id>/ 경로 생성 후 (job_id, 절대경로) 반환"""
    job_id = str(uuid.uuid4())
    path = os.path.join(base, job_id)
    ensure_dir(path)
    return job_id, path

def sec_to_srt_timestamp(seconds: float) -> str:
    """
    12.345 → "00:00:12,345"
    (마이너스 방지 / 밀리초 3자리 고정)
    """
    ms_total = max(0, int(round(seconds * 1000)))
    ms = ms_total % 1000
    s = (ms_total // 1000) % 60
    m = (ms_total // 60000) % 60
    h = ms_total // 3600000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

def write_srt(segments: Iterable[Dict[str, Any]], out_path: str):
    """
    Whisper segments → SRT 파일 작성
    segments 예:
      [{"start": 0.0, "end": 2.1, "text": "안녕하세요"}, ...]
    """
    # 파일 인코딩: UTF-8 with LF
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        for i, s in enumerate(segments, start=1):
            start = sec_to_srt_timestamp(float(s.get("start", 0.0)))
            end   = sec_to_srt_timestamp(float(s.get("end", 0.0)))
            text  = (s.get("text") or "").strip()
            f.write(f"{i}\n{start} --> {end}\n{text}\n\n")

def safe_srt_name(basename: str, suffix: str) -> str:
    """
    원본 파일명에 _ko/_en 등 접미사 붙여 SRT 파일명 생성
    ex) "sample.mp4", "_ko" -> "sample_ko.srt"
    """
    name, _ext = os.path.splitext(basename)
    return f"{name}{suffix}.srt"
