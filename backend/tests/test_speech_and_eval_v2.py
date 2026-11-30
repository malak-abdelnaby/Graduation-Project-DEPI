"""Speech metrics and endpoints; language-aware evaluation and the AI rubric layer."""

from fastapi.testclient import TestClient

from app.evaluation.ai_assessment import AnswerAssessmentOut, AssessmentInput, _verify
from app.evaluation.pipeline import evaluate
from app.llm.provider import set_llm_provider
from app.speech.metrics import compute_audio_metrics, count_fillers, repeated_phrases
from app.speech.service import detect_audio_type
from app.speech.stt import Segment, set_stt
from tests.conftest import CSRF, register
from tests.fakes import FAKE_WEBM, FakeAIProvider, FakeSTT


def test_filler_and_repetition_detection() -> None:
    assert count_fillers("Um, I mean, it was, um, fine you know", "en") == {
        "um": 2,
        "i mean": 1,
        "you know": 1,
    }
    assert count_fillers("يعني انا اشتغلت امم على المشروع يعني", "ar") == {"يعني": 2, "امم": 1}
    assert {"we did the", "did the thing"} <= set(
        repeated_phrases("we did the thing we did the thing we did the thing again")
    )
    assert repeated_phrases("a clear answer without repetition at all") == []


def test_audio_metrics_measure_pace_and_pauses() -> None:
    segments = [Segment(0, 10, "a " * 25), Segment(13, 20, "b " * 15)]
    m = compute_audio_metrics("word " * 40, segments, 20.0, "en")
    assert m["word_count"] == 40 and m["speech_seconds"] == 17.0
    assert m["words_per_minute"] == round(40 / (17 / 60), 1)
    assert (m["long_pauses"], m["longest_pause_seconds"]) == (1, 3.0)
    assert m["pace"] in {"slow", "typical", "fast"}
    assert "personality" not in m and "confidence" not in m  # nothing inferred about the person


def test_audio_type_detection_uses_magic_bytes() -> None:
    assert detect_audio_type(FAKE_WEBM) == "webm"
    assert detect_audio_type(b"OggS" + b"\x00" * 20) == "ogg"
    assert detect_audio_type(b"RIFF\x00\x00\x00\x00WAVE" + b"\x00" * 8) == "wav"
    assert detect_audio_type(b"\x00\x00\x00\x20ftypM4A " + b"\x00" * 8) == "mp4"


def test_general_transcription_endpoint(client: TestClient) -> None:
    register(client)
    assert (
        client.post(
            "/api/speech/transcribe",
            files={"audio": ("a.webm", FAKE_WEBM, "audio/webm")},
            headers=CSRF,
        ).status_code
        == 503
    )
    set_stt(FakeSTT(text="مرحبا، عايز أعرف تقريري", language="ar"))
    ok = client.post(
        "/api/speech/transcribe",
        data={"language": "ar-EG"},
        files={"audio": ("a.webm", FAKE_WEBM, "audio/webm")},
        headers=CSRF,
    )
    assert ok.status_code == 200 and ok.json()["language"] == "ar"
    assert (
        client.post(
            "/api/speech/transcribe",
            data={"language": "fr"},
            files={"audio": ("a.webm", FAKE_WEBM, "audio/webm")},
            headers=CSRF,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/speech/synthesize", json={"text": "hello", "language": "en"}, headers=CSRF
        ).status_code
        == 501
    )


def test_non_english_answers_skip_english_only_layers() -> None:
    result = evaluate(
        question_text="ما هو الفهرس في قاعدة البيانات؟",
        question_type="technical",
        is_follow_up=False,
        competencies=["technical_knowledge"],
        skills=["SQL"],
        rubric_points=[{"id": "p", "text": "speed", "keywords": ["faster"]}],
        reference_answer="An index speeds up reads.",
        answer="الفهرس بيخلي البحث أسرع لأنه بيرتب القيم، بس الكتابة بتبقى أبطأ.",
        language="ar",
    )
    assert (
        result.metrics["rubric"]["applicable"] is False
        and result.metrics["rubric"]["ratio"] is None
    )
    assert result.ml is None  # the English ML model isn't applied to Arabic text
    assert result.nlp["embedding_model"] == "multilingual"
    assert result.feedback is not None and "only work for English" in result.feedback["assessment"]


def test_ai_assessment_keeps_only_scores_backed_by_real_quotes() -> None:
    data = AssessmentInput(
        "en",
        "Backend",
        "What is an index?",
        "technical",
        ["speed"],
        None,
        "An index is a sorted structure that makes lookups faster.",
    )
    out = AnswerAssessmentOut(
        verdict="correct",
        scores=[
            {
                "dimension": "technical_accuracy",
                "score": 4,
                "evidence": "makes lookups faster",
                "justification": "Correct.",
            },
            {
                "dimension": "clarity",
                "score": 5,
                "evidence": "a beautifully structured essay",
                "justification": "Invented quote.",
            },
            {
                "dimension": "technical_accuracy",
                "score": 1,
                "evidence": "sorted structure",
                "justification": "Duplicate dimension.",
            },
        ],
    )
    kept = _verify(data, out).scores
    assert [(s.dimension, s.score) for s in kept] == [("technical_accuracy", 4)]


def _complete_interview(client: TestClient) -> str:
    job = client.post("/api/jobs", json={"role_key": "backend_engineer"}, headers=CSRF).json()["id"]
    draft = client.post(
        "/api/interviews",
        json={"job_id": job, "interview_type": "technical", "num_questions": 3},
        headers=CSRF,
    ).json()
    interview = client.post(f"/api/interviews/{draft['id']}/start", headers=CSRF).json()
    import uuid

    while interview["status"] != "completed":
        interview = client.post(
            f"/api/interviews/{interview['id']}/answers",
            json={
                "question_id": interview["current_question"]["id"],
                "text": (
                    "An index makes lookups faster but writes slower, and it uses extra storage."
                ),
            },
            headers={**CSRF, "Idempotency-Key": uuid.uuid4().hex},
        ).json()
    return interview["id"]


def test_report_includes_ai_scores_with_evidence(client: TestClient) -> None:
    def assessment(system: str, user: str) -> dict:
        return {
            "verdict": "partially_correct",
            "scores": [
                {
                    "dimension": "technical_accuracy",
                    "score": 4,
                    "evidence": "makes lookups faster",
                    "justification": "Correct core idea.",
                },
                {
                    "dimension": "completeness",
                    "score": 2,
                    "evidence": "uses extra storage",
                    "justification": "Misses when to use one.",
                },
            ],
            "strengths": ["Names the trade-off."],
            "weaknesses": ["No example."],
            "missing_points": ["When an index is worth adding."],
            "improved_answer": "An index makes lookups faster ...",
            "skill_gaps": ["Database Design"],
        }

    set_llm_provider(
        FakeAIProvider(
            {
                "AnswerAssessmentOut": assessment,
                "InterviewerTurnOut": {
                    "acknowledgement": "Thanks.",
                    "follow_up_question": None,
                    "probe": "none",
                },
            }
        )
    )
    register(client)
    interview_id = _complete_interview(client)
    report = client.get(f"/api/interviews/{interview_id}/report")
    assert report.status_code == 200, report.text
    content = report.json()["content"]
    ai = content["ai_scores"]
    assert ai["available"] and ai["provider"] == "fake-ai"
    by_key = {d["key"]: d for d in ai["dimensions"]}
    assert by_key["technical_accuracy"]["score"] == 75 and by_key["completeness"]["score"] == 25
    assert ai["overall"] == 50
    assert by_key["technical_accuracy"]["evidence"][0]["quote"] == "makes lookups faster"
    assert content["readiness"] == {"level": "developing", "basis": "ai_rubric"}
    assert {"skill": "Database Design", "source": "ai_assessment"} in content["skill_gaps"]
    assert all(
        r["url"].startswith("https://") for r in content["resources"]
    )  # catalogue links only
    assert content["incomplete_answers"]


def test_report_without_model_explains_missing_ai_scores(client: TestClient) -> None:
    register(client)
    interview_id = _complete_interview(client)
    content = client.get(f"/api/interviews/{interview_id}/report").json()["content"]
    assert content["ai_scores"] == {
        "available": False,
        "provider": None,
        "overall": None,
        "dimensions": [],
        "reason_unavailable": "no_model",
    }
    assert content["readiness"]["basis"] == "measured"
    # A second comparable interview gets a comparison with the first.
    second = _complete_interview(client)
    comparison = client.get(f"/api/interviews/{second}/report").json()["content"]["comparison"]
    assert (
        comparison["metric"] == "rubric_coverage"
        and comparison["previous_interview_id"] == interview_id
    )


def test_real_audio_is_decoded_in_the_sandbox() -> None:
    """Regression: the decoder child must fit in its memory cap (it once imported too much)."""
    import io
    import math
    import struct
    import wave

    from app.speech.stt import SAMPLE_RATE, decode_in_sandbox

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        tone = (int(8000 * math.sin(2 * math.pi * 440 * i / 22050)) for i in range(22050))
        w.writeframes(b"".join(struct.pack("<h", s) for s in tone))
    samples = decode_in_sandbox(buffer.getvalue())
    assert abs(len(samples) - SAMPLE_RATE) < SAMPLE_RATE * 0.05  # one second, resampled
    assert 0.1 < float(abs(samples).max()) <= 1.0
