from typing import Literal

import groq
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from groq import Groq
from pydantic import BaseModel, ConfigDict, Field

from database import init_db, list_feedback, save_feedback

load_dotenv()
client = Groq(timeout=20, max_retries=1)
init_db()

app = FastAPI(title="Project Feedback Analyzer")


class Review(BaseModel):
    text: str = Field(min_length=1, description="The review text to analyze")


class Analysis(BaseModel):
    model_config = ConfigDict(extra="forbid")  # required for strict mode

    label: Literal["positive", "negative", "neutral"]
    score: Literal[1, 2, 3, 4, 5]
    theme: str


class FeedbackRecord(Analysis):
    id: int
    text: str
    created_at: str


@app.get("/")
def home():
    return {"message": "Project Feedback Analyzer API is running"}


@app.post("/analyze", response_model=Analysis)
def analyze(review: Review) -> Analysis:
    try:
        response = client.chat.completions.create(
            model="openai/gpt-oss-20b",
            reasoning_effort="low",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Analyze the customer review. "
                        "score is from 1 (very bad) to 5 (very good). "
                        "theme is ONE lowercase word for the main topic, "
                        "such as delivery, taste, price, service or quality."
                    ),
                },
                {"role": "user", "content": review.text},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "analysis",
                    "strict": True,
                    "schema": Analysis.model_json_schema(),
                },
            },
        )
    except groq.APIStatusError as exc:
        print(exc.status_code, exc.message, flush=True)
        raise HTTPException(
            status_code=502,
            detail=f"Groq request failed (HTTP {exc.status_code}). See the API terminal.",
        ) from exc
    except groq.APIConnectionError as exc:
        raise HTTPException(status_code=503, detail="Could not connect to Groq.") from exc

    try:
        result = Analysis.model_validate_json(response.choices[0].message.content or "")
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="Groq returned an invalid response.") from exc

    save_feedback(review.text, result.label, result.score, result.theme)
    return result


@app.get("/feedback", response_model=list[FeedbackRecord])
def get_feedback(limit: int = Query(default=50, ge=1, le=200)):
    return list_feedback(limit)
