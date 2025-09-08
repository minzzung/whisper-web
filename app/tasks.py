"""
Celery 작업:
- Whisper 로드(지연 로딩)
- 모드별(ko/en/ko_en) 전사/번역 → SRT 생성
- 상태(progress/message) 업데이트 → /status 폴링에서 사용
"""
import os
import time
from typing import Dict, Optional, Literal

from celery import Celery
from celery.utils.log import get_task_logger
from celery.result import AsyncResult

import whisper

from .config import REDIS_URL, WHISPER_DEVICE, WHISPER_SIZE
from .utils import write_srt, safe_srt_name

logger = get_task_logger(__name__)

celery_app = Celery("whisper_worker", broker=REDIS_URL, backend=REDIS_URL)
celery_app.conf.update(
    task_track_started=True,
    worker_prefetch_multiplier=1,   # 공정한 분배
    task_acks_late=True,
    broker_transport_options={"visibility_timeout": 3600},
    result_expires=21600,
)

# Whisper 모델은 워커 프로세스 내에서 1회 로딩(캐시)
_MODEL = None
def get_model():
    global _MODEL
    if _MODEL is None:
        logger.info(f"[Whisper] Loading model size={WHISPER_SIZE}, device={WHISPER_DEVICE}")
        _MODEL = whisper.load_model(WHISPER_SIZE, device=WHISPER_DEVICE)
    return _MODEL

def _progress(self, pct: int, message: str, extra: Optional[Dict] = None):
    meta = {"progress": pct, "message": message}
    if extra:
        meta.update(extra)
    self.update_state(state="PROGRESS", meta=meta)

@celery_app.task(bind=True)
def transcribe_task(
    self,
    job_dir: str,
    input_path: str,
    base_filename: str,
    mode: Literal["ko", "en", "ko_en"]
) -> Dict:
    """
    job_dir: outputs/<job_id>/
    input_path: 업로드된 mp4 절대경로
    base_filename: 원본 파일명 (예: "sample.mp4")
    mode: 'ko' | 'en' | 'ko_en'
    반환: {"status":"done","files":{"ko":path?, "en":path?},"mode":mode}
    """
    model = get_model()

    # 공통 옵션(필요시 조정)
    transcribe_kwargs = dict(
        verbose=False,
        fp16=False,                      # CPU면 False 권장
        condition_on_previous_text=True  # 긴 오디오에서 일관성 개선
    )

    files: Dict[str, str] = {}

    _progress(self, 10, "오디오 분석 준비")
    time.sleep(0.1)

    # (1) 한국어 전사
    if mode in ("ko", "ko_en"):
        _progress(self, 25, "한글 전사 중...")
        res_ko = model.transcribe(input_path, language="ko", task="transcribe", **transcribe_kwargs)

        # 결과 → segments 표준화
        segs_ko = []
        for s in res_ko.get("segments", []):
            segs_ko.append({
                "start": float(s.get("start", 0.0)),
                "end": float(s.get("end", 0.0)),
                "text": (s.get("text") or "").strip(),
            })

        _progress(self, 60, "한글 SRT 생성 중...")
        out_ko = os.path.join(job_dir, safe_srt_name(base_filename, "_ko"))
        write_srt(segs_ko, out_ko)
        files["ko"] = out_ko

    # (2) 영어 번역 (Whisper translate)
    if mode in ("en", "ko_en"):
        _progress(self, 70, "영문 번역 중...")
        res_en = model.transcribe(input_path, task="translate", **transcribe_kwargs)

        segs_en = []
        for s in res_en.get("segments", []):
            segs_en.append({
                "start": float(s.get("start", 0.0)),
                "end": float(s.get("end", 0.0)),
                "text": (s.get("text") or "").strip(),
            })

        _progress(self, 85, "영문 SRT 생성 중...")
        out_en = os.path.join(job_dir, safe_srt_name(base_filename, "_en"))
        write_srt(segs_en, out_en)
        files["en"] = out_en

    _progress(self, 95, "정리 중...")
    time.sleep(0.05)

    result = {"status": "done", "files": files, "mode": mode}
    _progress(self, 100, "완료", result)
    return result

def get_task_status(task_id: str) -> Dict:
    """상태/진행률 확인용 (/status/{task_id})"""
    res: AsyncResult = AsyncResult(task_id, app=celery_app)
    state = res.state

    if state == "PENDING":
        return {"state": "PENDING", "progress": 0, "message": "대기중"}

    if state in ("STARTED", "PROGRESS"):
        meta = res.info or {}
        return {"state": state, "progress": meta.get("progress", 1), "message": meta.get("message", "")}

    if state == "SUCCESS":
        data = (res.get() or {})
        return {"state": "SUCCESS", **data}

    if state == "FAILURE":
        return {"state": "FAILURE", "message": str(res.info)}

    return {"state": state}
