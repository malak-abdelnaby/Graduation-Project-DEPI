import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { InterviewReport } from "@/components/report";
import type { AnswerEvaluation, Report } from "@/lib/api";

vi.mock("next/navigation", () => ({ useParams: () => ({ id: "int-1" }) }));

const baseEvaluation: AnswerEvaluation = {
  methodology_version: "eval-1",
  metrics: {
    word_count: 30,
    sentence_count: 2,
    rubric: {
      covered: 1,
      total: 2,
      ratio: 0.5,
      points: [
        { id: "a", text: "how an index speeds up lookups", covered: true, matched_keyword: "scan" },
        { id: "b", text: "the cost on writes", covered: false, matched_keyword: null },
      ],
    },
    has_example: false,
    has_numbers: false,
  },
  nlp: {
    relevance_to_question: { similarity: 0.62, level: "high" },
    similarity_to_reference: 0.55,
    skills_mentioned: ["PostgreSQL"],
    question_skills_mentioned: [],
  },
  ml: {
    label: "partial",
    probabilities: { correct: 0.3, partial: 0.5, incorrect: 0.2 },
    expected_correctness: 0.55,
    method: "ml_prediction",
    model_version: "20261016-random_forest",
  },
  feedback: {
    assessment: "Your answer touched on 1 of the 2 key points.",
    strengths: ["You covered how an index speeds up lookups."],
    improvements: ["Add the cost on writes."],
    example_answer: "Reference text.",
    example_answer_source: "reference_answer",
    practice: ["Practise explaining the cost on writes."],
    structure_tip: null,
  },
  feedback_error: null,
  llm_provider: "mock-v1",
};

const report: Report = {
  interview_id: "int-1",
  created_at: "2026-10-16T12:00:00Z",
  methodology_version: "eval-1",
  content: {
    job_title: "Software Engineer (Backend)",
    interview_type: "mixed",
    overview: {
      main_questions_answered: 2,
      follow_ups_answered: 0,
      rubric_coverage: 0.5,
      technical_estimates: { partial: 1 },
      ml_method: "ml_prediction",
    },
    competencies: [{ key: "technical_knowledge", label: "Technical knowledge", questions: 1, rubric_coverage: 0.5 }],
    strongest: [],
    weakest: ["Technical knowledge"],
    recurring_gaps: ["the cost on writes"],
    job_requirements: { addressed: ["PostgreSQL"], not_discussed: ["Docker"] },
    summary: { summary: "You answered 2 questions.", learning_priorities: ["Review the cost on writes."], next_practice: [] },
    summary_source: "mock-v1",
    questions: [
      {
        question_id: "q1",
        number: 1,
        kind: "main",
        parent_id: null,
        question_type: "technical",
        text: "What is a database index?",
        competencies: ["technical_knowledge"],
        answer: "It makes lookups faster.",
        reference_answer: "Reference text.",
        final_rubric_coverage: 0.5,
        evaluation: baseEvaluation,
        evaluation_status: "completed",
      },
      {
        question_id: "q2",
        number: 2,
        kind: "main",
        parent_id: null,
        question_type: "behavioral",
        text: "Tell me about a mistake.",
        competencies: ["ownership"],
        answer: "Once I broke the build.",
        reference_answer: null,
        final_rubric_coverage: 0.25,
        evaluation: { ...baseEvaluation, ml: null },
        evaluation_status: "completed",
      },
    ],
    methodology: {
      methodology_version: "eval-1",
      bank_version: "bank-x",
      model_versions: ["20261016-random_forest"],
      llm_provider: "mock-v1",
      limitations: ["Intervo is a practice tool."],
    },
  },
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("InterviewReport", () => {
  it("labels every result with the layer that produced it", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(Response.json(report))));
    render(<InterviewReport />);

    const first = (await screen.findByText("What is a database index?")).closest("li")!;
    const card = within(first);
    expect(card.getAllByText("Measured").length).toBeGreaterThan(0);
    expect(card.getByText("Language analysis")).toBeTruthy();
    expect(card.getByText("ML estimate")).toBeTruthy();
    expect(card.getByText("Template feedback")).toBeTruthy();
    expect(card.getByText("partly matches")).toBeTruthy();
    // Without a local model, the report explains why there are no AI rubric scores.
    expect(screen.getByText(/AI rubric scores need a local AI model/)).toBeTruthy();
  });

  it("leaves out the ML layer when there is no reference answer", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(Response.json(report))));
    render(<InterviewReport />);
    const second = (await screen.findByText("Tell me about a mistake.")).closest("li")!;
    expect(within(second).queryByText("ML estimate")).toBeNull();
    expect(within(second).getByText("Language analysis")).toBeTruthy();
  });

  it("explains when the report isn't available yet", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          Response.json(
            { error: { code: "report_not_available", message: "A report is available once the interview is completed." } },
            { status: 409 },
          ),
        ),
      ),
    );
    render(<InterviewReport />);
    expect((await screen.findByRole("alert")).textContent).toContain("once the interview is completed");
  });
});

describe("InterviewReport while it is being prepared", () => {
  it("shows evaluation progress and then the report", async () => {
    let calls = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(() => {
        calls += 1;
        return Promise.resolve(
          calls === 1 ? Response.json({ status: "processing", evaluated: 1, total: 3 }, { status: 202 }) : Response.json(report),
        );
      }),
    );
    vi.useFakeTimers({ shouldAdvanceTime: true });
    render(<InterviewReport />);
    expect(await screen.findByText(/Evaluating your answers \(1 of 3\)/)).toBeTruthy();
    await vi.advanceTimersByTimeAsync(3100);
    expect(await screen.findByText("What is a database index?")).toBeTruthy();
    vi.useRealTimers();
  });
});
