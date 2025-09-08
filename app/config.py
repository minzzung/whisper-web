"""
공용 설정:
- Redis/Celery URL
- Whisper 모델 크기/디바이스
- 업로드/결과물 저장 경로
"""
import os

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

# Whisper 설정 (워커 실행 시 환경변수로 바꿀 수 있음)
WHISPER_SIZE = os.getenv("WHISPER_SIZE", "medium")   # tiny/base/small/medium/large
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "cpu")  # cpu | cuda

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")   # 원본 업로드 저장
OUTPUT_DIR = os.path.join(BASE_DIR, "outputs")   # SRT 결과 저장

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)
