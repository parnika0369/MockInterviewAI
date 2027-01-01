import json
from fastapi import Depends
from sqlalchemy.orm import Session
from app.db import get_db, InterviewSession, User
from app.auth_routes import get_optional_user, get_current_user
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from dotenv import load_dotenv
import os
import threading

load_dotenv()

app = FastAPI()

from app.db import create_tables
from app.auth_routes import router as auth_router

create_tables()
app.include_router(auth_router)
protected = [Depends(get_current_user)]

class TranscriptInput(BaseModel):
    transcript: str

class AnswerInput(BaseModel):
    question: str
    answer: str

class QuestionGeneratorInput(BaseModel):
    job_roles: str
    duration_minutes: int
    extra_info: str = ""

class SimulationInput(BaseModel):
    job_roles: str
    duration_minutes: int
    extra_info: str = ""

@app.get("/health")
def health_check():
    return {"status": "ok", "environment": os.getenv("APP_ENV")}

@app.post("/transcribe", dependencies=protected)
def transcribe():
    try:
        from app.services.transcription import transcribe_from_mic
        text = transcribe_from_mic()
        return {"transcript": text}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/analyze", dependencies=protected)
def analyze(input: TranscriptInput):
    try:
        from app.services.analysis import analyze_transcript
        result = analyze_transcript(input.transcript)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/evaluate", dependencies=protected)
def evaluate(input: AnswerInput):
    try:
        from app.services.answer_quality import evaluate_answer
        result = evaluate_answer(input.question, input.answer)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/analyze-video", dependencies=protected)
def analyze_video():
    try:
        from app.services.video_analysis import analyze_video_from_webcam
        result = analyze_video_from_webcam(duration_seconds=10)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/generate-questions", dependencies=protected)
def generate_questions(input: QuestionGeneratorInput):
    try:
        from app.services.question_generator import generate_interview_questions
        result = generate_interview_questions(
            input.job_roles,
            input.duration_minutes,
            input.extra_info
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/simulate-interview")
def simulate_interview(
    input: SimulationInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),                   # NEW
):
    try:
        result_holder = {"result": None, "error": None}

        def run_in_thread():
            try:
                from app.services.simulation import run_simulation
                result_holder["result"] = run_simulation(
                    input.job_roles,
                    input.duration_minutes,
                    input.extra_info
                )
            except Exception as e:
                result_holder["error"] = str(e)

        t = threading.Thread(target=run_in_thread)
        t.start()
        t.join()

        if result_holder["error"]:
            raise HTTPException(status_code=500, detail=result_holder["error"])

        # NEW: save only for logged-in users
        if user:
            try:
                result = result_holder["result"]
                db.add(InterviewSession(
                    user_id=user.id,
                    job_roles=input.job_roles,
                    duration_minutes=input.duration_minutes,
                    overall_score=result.get("overall_session_score", 0),
                    session_data=json.dumps(result),
                ))
                db.commit()
            except Exception as e:
                db.rollback()
                print(f"Could not save report: {e}")

        return result_holder["result"]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/my-sessions")
def my_sessions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(InterviewSession).filter(InterviewSession.user_id == user.id).all()
    return [
        {"id": r.id, "job_roles": r.job_roles, "score": r.overall_score, "date": r.created_at}
        for r in rows
    ]