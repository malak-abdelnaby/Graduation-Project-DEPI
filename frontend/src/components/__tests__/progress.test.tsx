import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ProgressPage } from "@/components/progress";
import type { ProgressSummary } from "@/lib/api";

const empty: ProgressSummary = {
  methodology_version: "eval-1",
  model_version: "20261016-random_forest",
  counts: { draft: 0, in_progress: 0, completed: 0, abandoned: 0 },
  completed: 0,
  excluded_sessions: 0,
  coverage_trend: [],
  ml_trend: [],
  competencies: [],
};

const withData: ProgressSummary = {
  ...empty,
  counts: { draft: 0, in_progress: 1, completed: 2, abandoned: 0 },
  completed: 2,
  excluded_sessions: 1,
  coverage_trend: [
    { interview_id: "a", date: "2026-10-01T10:00:00Z", job_title: "Data Analyst", interview_type: "mixed", value: 0.25 },
    { interview_id: "b", date: "2026-10-08T10:00:00Z", job_title: "Data Analyst", interview_type: "mixed", value: 0.6 },
  ],
  ml_trend: [],
  competencies: [
    { key: "communication", label: "Communication", sessions: 2, questions: 3, average: 0.5, latest: 0.75 },
  ],
};

function mockFetch(progress: ProgressSummary) {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) => Promise.resolve(Response.json(url === "/api/progress" ? progress : []))),
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("ProgressPage", () => {
  it("shows an empty state before any interview is completed", async () => {
    mockFetch(empty);
    render(<ProgressPage />);
    expect(await screen.findByText("Complete an interview to see your progress.")).toBeTruthy();
    expect(screen.queryByRole("img")).toBeNull();
  });

  it("charts comparable interviews and offers the same data as a table", async () => {
    mockFetch(withData);
    render(<ProgressPage />);
    const chart = await screen.findByRole("img", { name: "Key points covered per interview" });
    expect(chart).toBeTruthy();
    // Every point is reachable by keyboard and has a text label.
    expect(screen.getByRole("graphics-symbol", { name: /#2,.*Data Analyst.*60%/ })).toBeTruthy();
    expect(screen.getByText(/1 older report\(s\) use a different method/)).toBeTruthy();
    expect(screen.queryByText("ML estimate per interview")).toBeNull(); // no comparable ML points

    await userEvent.click(screen.getByRole("button", { name: "Show as table" }));
    const rows = screen.getAllByRole("row");
    expect(rows).toHaveLength(3); // header + 2 interviews
    expect(rows[2].textContent).toContain("60%");
  });

  it("shows competency averages with the latest value", async () => {
    mockFetch(withData);
    render(<ProgressPage />);
    expect(await screen.findByText(/Average 50% · Latest 75%/)).toBeTruthy();
    expect(screen.getByRole("progressbar", { name: "Communication" }).getAttribute("aria-valuenow")).toBe("50");
  });
});
