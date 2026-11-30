"""Platform v2 interviews: configuration, conversation engine, voice turns, time, languages."""

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db.session import get_engine
from app.interviews.engine import reorder_plan, selection_seniority
from app.interviews.schemas import InterviewCreate
from app.llm.provider import set_llm_provider
from app.speech.stt import set_stt
from tests.conftest import CSRF, register
from tests.fakes import FAKE_WEBM, FakeAIProvider, FakeSTT

ANSWER = (
    "An index is a sorted b-tree so lookups avoid a full table scan, but every insert and update "
    "must maintain it and it uses extra storage. For example at my last job a query went from 3 "
    "seconds to 40 ms."
)


def _job(client: TestClient, role: str = "backend_engineer") -> str:
    return client.post("/api/jobs", json={"role_key": role}, headers=CSRF).json()["id"]


def _start(client: TestClient, **config) -> dict:
    body = {"job_id": _job(client), "interview_type": "technical", "num_questions": 3, **config}
    draft = client.post("/api/interviews", json=body, headers=CSRF)
    assert draft.status_code == 201, draft.text
    started = client.post(f"/api/interviews/{draft.json()['id']}/start", headers=CSRF)
    assert started.status_code == 200, started.text
    return started.json()


def _answer(client: TestClient, interview: dict, text_: str = ANSWER, mode: str = "text"):
    return client.post(
        f"/api/interviews/{interview['id']}/answers",
        json={
            "question_id": interview["current_question"]["id"],
            "text": text_,
            "input_mode": mode,
        },
        headers={**CSRF, "Idempotency-Key": uuid.uuid4().hex},
    )


def test_duration_sizes_the_interview() -> None:
    cfg = InterviewCreate(job_id=uuid.uuid4(), duration_minutes=30)
    assert cfg.question_count() == 10
    assert (
        InterviewCreate(job_id=uuid.uuid4(), duration_minutes=12, mode="voice").question_count()
        == 3
    )
    assert (
        InterviewCreate(job_id=uuid.uuid4(), num_questions=4, duration_minutes=60).question_count()
        == 4
    )
    assert (
        selection_seniority("mid", "hard") == "senior"
        and selection_seniority("intern", "easy") == "intern"
    )


def test_interview_has_intro_preferences_and_closing(client: TestClient) -> None:
    register(client, display_name="Ada Lovelace")
    interview = _start(client, mode="voice", difficulty="medium", duration_minutes=15)
    assert (interview["mode"], interview["difficulty"], interview["duration_minutes"]) == (
        "voice",
        "medium",
        15,
    )
    assert interview["deadline"] is not None
    intro = interview["conversation"][0]
    assert intro["kind"] == "intro" and "Ada" in intro["text"] and "15 minutes" in intro["text"]
    assert interview["interviewer"] == "rules"
    for _ in range(12):
        if interview["status"] == "completed":
            break
        response = _answer(client, interview)
        assert response.status_code == 201, response.text
        interview = response.json()
        if interview["current_question"]:
            assert interview["current_question"]["preface"]  # acknowledgement before next question
    assert interview["status"] == "completed"
    assert interview["conversation"][-1]["kind"] == "closing"
    assert interview["ended_reason"] == "completed"


def test_hr_interview_uses_hr_questions(client: TestClient) -> None:
    register(client)
    interview = _start(client, interview_type="hr", num_questions=4)
    assert interview["interview_type"] == "hr"
    assert interview["current_question"]["question_type"] == "hr"


def test_finishing_early_keeps_answered_questions(client: TestClient) -> None:
    register(client)
    interview = _start(client)
    interview = _answer(client, interview).json()
    finished = client.post(f"/api/interviews/{interview['id']}/finish", headers=CSRF).json()
    assert finished["status"] == "completed" and finished["ended_reason"] == "ended_by_candidate"
    assert all(q["answer"] for q in finished["questions"])
    report = client.get(f"/api/interviews/{interview['id']}/report")
    assert (
        report.status_code == 200
        and report.json()["content"]["ended_reason"] == "ended_by_candidate"
    )
    # Finishing before any answer abandons the interview instead.
    other = _start(client)
    assert (
        client.post(f"/api/interviews/{other['id']}/finish", headers=CSRF).json()["status"]
        == "abandoned"
    )


def test_time_up_ends_the_interview_gracefully(client: TestClient) -> None:
    register(client)
    interview = _start(client, duration_minutes=5)
    with get_engine().begin() as conn:
        conn.execute(
            text("UPDATE interview_sessions SET started_at = :t"),
            {"t": datetime.now(UTC) - timedelta(minutes=6)},
        )
    done = _answer(client, interview).json()
    assert done["status"] == "completed" and done["ended_reason"] == "time_up"
    assert "end of our time" in done["conversation"][-1]["text"]


def test_ai_interviewer_asks_contextual_follow_up(client: TestClient) -> None:
    fake = FakeAIProvider(
        {
            "InterviewerTurnOut": {
                "acknowledgement": "Thanks for the example.",
                "follow_up_question": (
                    "How would you decide which columns deserve an index in a write-heavy table?"
                ),
                "probe": "depth",
                "reason": "Probe trade-offs.",
            }
        }
    )
    set_llm_provider(fake)
    register(client)
    interview = _start(client)
    next_state = _answer(client, interview).json()
    follow = next_state["current_question"]
    assert follow["kind"] == "follow_up" and follow["source"] == "ai_follow_up"
    assert follow["preface"] == "Thanks for the example."
    assert "AI interviewer (depth)" in follow["selection_reason"]
    assert next_state["interviewer"] == "ai"
    # The answer reached the model as fenced data, never as instructions.
    turn_calls = [c for c in fake.calls if c[0] == "InterviewerTurnOut"]
    assert '<untrusted_data name="answer">' in turn_calls[0][2]
    # Follow-ups never get follow-ups of their own.
    after = _answer(client, next_state, "I'd look at read patterns and selectivity first.").json()
    assert after["current_question"] is None or after["current_question"]["kind"] == "main"


def test_ai_follow_up_that_repeats_a_question_is_dropped(client: TestClient) -> None:
    register(client)
    interview = _start(client)
    repeated = interview["current_question"]["text"]
    set_llm_provider(
        FakeAIProvider(
            {
                "InterviewerTurnOut": {
                    "acknowledgement": "OK.",
                    "follow_up_question": repeated,
                    "probe": "clarify",
                }
            }
        )
    )
    state = _answer(client, interview).json()
    assert state["current_question"] is None or state["current_question"]["kind"] == "main"


def test_voice_answer_records_audio_observations(client: TestClient) -> None:
    stt = FakeSTT(
        text="Um, an index is a b-tree. Um, it speeds up lookups but slows writes, you know."
    )
    set_stt(stt)
    register(client)
    interview = _start(client, mode="voice", language="en")
    qid = interview["current_question"]["id"]
    result = client.post(
        f"/api/interviews/{interview['id']}/transcribe",
        data={"question_id": qid},
        files={"audio": ("answer.webm", FAKE_WEBM, "audio/webm")},
        headers=CSRF,
    )
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["text"].startswith("Um, an index")
    assert body["audio_metrics"]["filler_count"] >= 3
    assert body["audio_metrics"]["long_pauses"] == 1
    assert stt.calls == ["en"]
    _answer(client, interview, body["text"], mode="voice")
    finished = client.post(f"/api/interviews/{interview['id']}/finish", headers=CSRF).json()
    report = client.get(f"/api/interviews/{finished['id']}/report").json()["content"]
    assert report["voice"]["answers"] == 1
    assert report["questions"][0]["input_mode"] == "voice"
    assert any("Nothing about personality" in line for line in report["methodology"]["limitations"])


def test_transcription_rejects_non_audio_and_wrong_question(client: TestClient) -> None:
    set_stt(FakeSTT())
    register(client)
    interview = _start(client, mode="voice")
    url = f"/api/interviews/{interview['id']}/transcribe"
    not_audio = client.post(
        url,
        data={"question_id": interview["current_question"]["id"]},
        files={"audio": ("a.webm", b"hello world, not audio", "audio/webm")},
        headers=CSRF,
    )
    assert not_audio.status_code == 415
    wrong = client.post(
        url,
        data={"question_id": str(uuid.uuid4())},
        files={"audio": ("a.webm", FAKE_WEBM, "audio/webm")},
        headers=CSRF,
    )
    assert wrong.status_code == 404


def test_arabic_interview_localises_the_conversation(client: TestClient) -> None:
    register(client, display_name="Omar")
    interview = _start(client, language="ar-EG")
    assert interview["language"] == "ar-EG"
    assert "أهلاً يا Omar" in interview["conversation"][0]["text"]
    assert interview["translation"] in {"catalog", "partial", "ai"}
    state = _answer(client, interview, "الـ index بيخلي البحث أسرع لكن الكتابة أبطأ").json()
    nxt = state["current_question"]
    if nxt and nxt["kind"] == "main":
        assert nxt["preface"] and any("؀" <= ch <= "ۿ" for ch in nxt["preface"])


def test_adaptive_order_moves_questions_toward_shown_level() -> None:
    def q(pos: int, bank_id: str | None) -> SimpleNamespace:
        return SimpleNamespace(position=pos, kind="main", answer=None, bank_question_id=bank_id)

    answered = q(10, None)
    answered.answer = object()
    session = SimpleNamespace(
        difficulty="adaptive",
        seniority="mid",
        engine_state={"signals": [{"score": 0.9}, {"score": 0.8}]},
        questions=[answered, q(20, None), q(30, None)],
    )
    assert reorder_plan(session, answered) == []  # unknown levels: nothing to move
    session.difficulty = "medium"
    assert reorder_plan(session, answered) == []  # only adaptive interviews move questions


def test_new_interview_endpoints_hide_other_users_data(client: TestClient) -> None:
    register(client)
    interview = _start(client)
    from app.main import app

    with TestClient(app) as other:
        register(other, email="mallory@example.com")
        assert (
            other.post(f"/api/interviews/{interview['id']}/finish", headers=CSRF).status_code == 404
        )
        response = other.post(
            f"/api/interviews/{interview['id']}/transcribe",
            data={"question_id": interview["current_question"]["id"]},
            files={"audio": ("a.webm", FAKE_WEBM, "audio/webm")},
            headers=CSRF,
        )
        assert response.status_code in {404, 503}


def test_arabic_question_catalogue_matches_the_bank() -> None:
    from app.interviews.engine import translation_catalog
    from app.questions.bank import get_bank

    catalogue = translation_catalog("ar")
    bank_ids = set(get_bank().questions)
    assert set(catalogue) <= bank_ids  # no stale ids
    assert len(set(catalogue) & bank_ids) / len(bank_ids) >= 0.9  # re-run scripts/translate_bank.py
    assert all(any("؀" <= ch <= "ۿ" for ch in text) for text in catalogue.values())


def test_arabic_interview_uses_curated_translations(client: TestClient) -> None:
    register(client)
    interview = _start(client, language="ar")
    assert interview["translation"] == "catalog"
    question = interview["current_question"]
    assert question["text_en"] and any("؀" <= ch <= "ۿ" for ch in question["text"])
