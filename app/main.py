# app/main.py
"""
FastAPI 엔드포인트:
- POST /upload         : 파일 업로드 → Celery 작업 생성(파일별 task_id 반환)
- GET  /status/{id}    : 진행률/상태 폴링(1초 주기)
- GET  /download/{id}  : 완료 후 SRT 내려받기(lang=ko|en)
- GET  /health         : 서버 상태
- (추가) /ui           : frontend/index.html 정적 서빙
- (추가) /             : /ui/로 리다이렉트
"""
import os
from typing import List, Literal

from fastapi import FastAPI, UploadFile, File, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .config import OUTPUT_DIR, BASE_DIR
from .utils import new_job_dir
from .tasks import transcribe_task, get_task_status

app = FastAPI(title="Whisper SRT Async Service")

# CORS (프론트 연동 대비)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 운영에선 제한 권장
    allow_methods=["*"],
    allow_headers=["*"],
)

# ===== 정적 프론트 서빙 =====
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")
if os.path.isdir(FRONTEND_DIR):
    # /ui 밑으로 정적 파일 제공 (index.html 포함)
    app.mount("/ui", StaticFiles(directory=FRONTEND_DIR, html=True), name="ui")

    @app.get("/", include_in_schema=False)
    def root():
        # 루트 접속 시 /ui/로 보내기
        return RedirectResponse(url="/ui/")

@app.get("/health")
def health():
    return {"ok": True}

@app.post("/upload")
async def upload_files(
    files: List[UploadFile] = File(..., description="mp4 파일 1개 이상"),
    mode: Literal["ko", "en", "ko_en"] = Query("ko_en", description="ko|en|ko_en"),
):
    """
    1) outputs/<job_id>/에 mp4 저장
    2) 파일별 Celery 작업 생성 → task_id 목록 반환
    """
    if not files:
        raise HTTPException(400, "업로드할 파일이 없습니다.")

    job_id, job_dir = new_job_dir(OUTPUT_DIR)

    tasks = []
    for uf in files:
        # 파일 저장
        data = await uf.read()
        in_path = os.path.join(job_dir, uf.filename)
        with open(in_path, "wb") as f:
            f.write(data)

        # 작업 생성
        t = transcribe_task.delay(job_dir, in_path, uf.filename, mode)
        tasks.append({"filename": uf.filename, "task_id": t.id, "job_id": job_id})

    return {"job_id": job_id, "mode": mode, "tasks": tasks}

@app.get("/status/{task_id}")
def status(task_id: str):
    """프론트에서 1초마다 폴링"""
    return get_task_status(task_id)

@app.get("/download/{task_id}")
def download(task_id: str, lang: Literal["ko", "en"]):
    """완료 후 SRT 내려받기"""
    info = get_task_status(task_id)
    if info.get("state") != "SUCCESS":
        raise HTTPException(409, "아직 완료되지 않았습니다. 상태를 다시 확인하세요.")

    files = info.get("files") or {}
    path = files.get(lang)
    if not path or not os.path.exists(path):
        raise HTTPException(404, f"{lang} SRT 파일을 찾을 수 없습니다.")

    return FileResponse(
        path,
        media_type="application/x-subrip",
        filename=os.path.basename(path),
    )
