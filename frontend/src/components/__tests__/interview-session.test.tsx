import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { InterviewSession } from "@/components/interview-session";
import type { Interview, InterviewQuestion } from "@/lib/api";

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "int-1" }),
}));

const question = (id: string, number: number, text: string): InterviewQuestion => ({
  id,
  number,
  kind: "main",
  parent_id: null,
  source: "bank",
  question_type: "technical",
  text,
  competencies: ["technical_knowledge"],
  skills: ["SQL"],
  selection_reason: "Chosen because it is written for this role.",
  answer: null,
  reference_answer: null,
  rubric_points: null,
});

function interview(current: InterviewQuestion | null, answered = 0): Interview {
  return {
    id: "int-1",
    status: current ? "in_progress" : "completed",
    interview_type: "technical",
    mode: "text",
    language: "en",
    difficulty: "adaptive",
    duration_minutes: null,
    deadline: null,
    conversation: [],
    ended_reason: null,
    translation: null,
    interviewer: "rules",
    num_questions: 3,
    seniority: null,
    job_title: "Data Analyst",
    job_id: "job-1",
    used_cv: false,
    bank_version: "bank-x",
    created_at: "2026-10-16T10:00:00Z",
    started_at: "2026-10-16T10:00:00Z",
    ended_at: null,
    progress: { main_answered: answered, main_total: 3, follow_ups: 0 },
    current_question: current,
    questions: current ? [current] : [],
  };
}

const q1 = question("q1", 1, "What is a JOIN?");
const q2 = question("q2", 2, "What is HAVING?");

beforeEach(() => {
  window.localStorage.clear();
  window.sessionStorage.clear();
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("InterviewSession", () => {
  it("shows the current question and moves on after submitting", async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) =>
      Promise.resolve(
        Response.json(init?.method === "POST" ? interview(q2, 1) : interview(q1), {
          status: init?.method === "POST" ? 201 : 200,
        }),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
    render(<InterviewSession />);

    expect(await screen.findByRole("heading", { name: "What is a JOIN?" })).toBeTruthy();
    await userEvent.type(screen.getByLabelText("Your answer"), "It combines rows.");
    await userEvent.click(screen.getByRole("button", { name: "Submit answer" }));

    expect(await screen.findByRole("heading", { name: "What is HAVING?" })).toBeTruthy();
    const [, init] = fetchMock.mock.calls.find(([, i]) => i?.method === "POST")!;
    expect((init!.headers as Record<string, string>)["Idempotency-Key"]).toBeTruthy();
  });

  it("reuses the same idempotency key when retrying after a network error", async () => {
    let posts = 0;
    const keys: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string, init?: RequestInit) => {
        if (init?.method !== "POST") return Promise.resolve(Response.json(interview(q1)));
        keys.push((init.headers as Record<string, string>)["Idempotency-Key"]);
        posts += 1;
        if (posts === 1) return Promise.reject(new TypeError("Failed to fetch"));
        return Promise.resolve(Response.json(interview(q2, 1), { status: 201 }));
      }),
    );
    render(<InterviewSession />);
    await screen.findByRole("heading", { name: "What is a JOIN?" });
    await userEvent.type(screen.getByLabelText("Your answer"), "It combines rows.");
    await userEvent.click(screen.getByRole("button", { name: "Submit answer" }));

    expect(await screen.findByText(/can't reach intervo/i)).toBeTruthy();
    // The typed answer is still there, so nothing is lost.
    expect((screen.getByLabelText("Your answer") as HTMLTextAreaElement).value).toBe("It combines rows.");

    await userEvent.click(screen.getByRole("button", { name: "Submit answer" }));
    await screen.findByRole("heading", { name: "What is HAVING?" });
    expect(keys).toHaveLength(2);
    expect(keys[0]).toBe(keys[1]);
  });

  it("restores an unsent draft after a page reload", async () => {
    window.localStorage.setItem("intervo:draft:q1", "Half-written answer");
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(Response.json(interview(q1)))));
    render(<InterviewSession />);
    const box = (await screen.findByLabelText("Your answer")) as HTMLTextAreaElement;
    expect(box.value).toBe("Half-written answer");
  });

  it("doesn't submit an empty answer", async () => {
    const fetchMock = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(() =>
      Promise.resolve(Response.json(interview(q1))),
    );
    vi.stubGlobal("fetch", fetchMock);
    render(<InterviewSession />);
    await screen.findByRole("heading", { name: "What is a JOIN?" });
    const submit = screen.getByRole("button", { name: "Submit answer" }) as HTMLButtonElement;
    expect(submit.disabled).toBe(true); // nothing to send yet
    await userEvent.click(submit);
    expect(fetchMock.mock.calls.every(([, init]) => init?.method !== "POST")).toBe(true);
  });
});
