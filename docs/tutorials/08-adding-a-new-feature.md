# Tutorial 08: Adding a new feature end to end

## Learning objectives

- Plan a feature across the backend, frontend, tests and docs before writing code.
- Learn from a real example: the **progress page** added in Phase 6.
- Add a small feature of your own and verify it properly.

## Prerequisites

[Tutorial 02](02-understanding-the-codebase.md) and [Tutorial 07](07-adding-a-new-api-endpoint.md) (the backend endpoint pattern).

## Relevant files (the worked example)

| Layer | File |
|---|---|
| Rules | [SCORING_AND_FEEDBACK.md §7](../SCORING_AND_FEEDBACK.md#7-comparing-sessions) |
| Backend logic | [`backend/app/reports/progress.py`](../../backend/app/reports/progress.py) |
| Route | [`backend/app/reports/router.py`](../../backend/app/reports/router.py) (`progress_router`) |
| Backend tests | [`backend/tests/test_progress.py`](../../backend/tests/test_progress.py) |
| API client | [`frontend/src/lib/api.ts`](../../frontend/src/lib/api.ts) (`ProgressSummary`, `api.getProgress`) |
| Chart | [`frontend/src/components/trend-chart.tsx`](../../frontend/src/components/trend-chart.tsx) |
| Page | [`frontend/src/components/progress.tsx`](../../frontend/src/components/progress.tsx), `frontend/src/app/progress/page.tsx` |
| UI tests | [`frontend/src/components/__tests__/progress.test.tsx`](../../frontend/src/components/__tests__/progress.test.tsx) |

## How the progress page was built

### 1. Decide what's true before deciding what's shown

The first question wasn't "which chart?" but "**which numbers can honestly be compared?**". The answer became three rules, written down before any code:

1. Read from the **frozen session reports**, so the dashboard always agrees with the reports.
2. Plot only reports with the **current methodology version**, and count the others as `excluded_sessions`.
3. Plot the ML trend only for sessions scored entirely by the **current model version**.

*Lesson:* for anything that shows numbers, the rules come first. They're a product decision as much as a technical one.

### 2. Backend logic in a plain function

`get_progress(db, user)` in `progress.py` loads the user's completed interviews (filtered by `user_id`, as always), makes sure each has a report (`ensure_report`), and aggregates. It knows nothing about HTTP. The Pydantic `ProgressOut` documents the response shape and feeds `/api/docs`.

### 3. A thin route

```python
@progress_router.get("", response_model=ProgressOut)
def get_progress(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ProgressOut:
    return progress.get_progress(db, user)
```

Then it's registered in `main.py`.

### 4. Tests that check the rules, not just the happy path

`test_progress.py` covers: an empty state for a new user; two interviews in the right order; **an old-methodology report excluded** (by changing its version in the database); and **privacy** (another user sees zero).

### 5. The UI follows the data-viz rules

- **Form:** a trend over interviews is a line chart. A single value (the latest coverage) is a stat tile, not a chart.
- **One axis per chart:** key-point coverage and the ML estimate are different measures, so they get **two charts**, never one chart with two y-axes.
- **One series** means no legend box: the title names it. The series colour was checked with the palette validator on both themes.
- **Accessibility:** every point is keyboard-focusable with a text label, the tooltip appears on focus as well as hover, and "Show as table" offers the same numbers without the chart.
- **Labels by layer:** the coverage chart is badged "Measured", and the ML chart "ML estimate".

### 6. UI tests and an accessibility scan

`progress.test.tsx` checks the empty state, the table toggle and the meter values. In the browser, an axe-core scan of `/progress` reported no violations in light or dark mode.

### 7. Docs in the same change

API guide, FAQ ("Why does my progress chart leave out some interviews?"), the implementation plan, and this tutorial.

## Your turn: an "abandoned interviews" tile

**Goal:** show how many interviews were abandoned, next to "In progress".

The data is already in `ProgressOut.counts`, so this is frontend-only.

1. In `frontend/src/components/progress.tsx`, add a `StatTile` with `label="Abandoned"` and `value={String(progress.counts.abandoned)}`.
2. Change the tile grid to `sm:grid-cols-2 lg:grid-cols-4` so four tiles fit.
3. Add a test to `progress.test.tsx` that renders the page with `counts.abandoned = 2` and finds the text "Abandoned".
4. Run the checks:

```bash
cd frontend
npm test
npm run typecheck
npx eslint
```

5. Rebuild and look at it: `docker compose up --build -d --wait`, then http://localhost:3000/progress. Check a phone width too (the browser's device toolbar), with no sideways scrolling.

## Expected behaviour

A fourth tile shows the number of abandoned interviews, the new test passes, and the layout wraps cleanly on narrow screens.

## Troubleshooting

- **Type error on `counts.abandoned`:** check that `ProgressSummary.counts` is typed `Record<InterviewStatus, number>` in `api.ts`.
- **Test can't find the text:** the page loads data asynchronously, so use `await screen.findByText(...)`, not `getByText`.

## Exercise (harder)

Add a "best competency" line to the summary tiles: the competency with the highest `average`, but **only if it covers at least 3 questions** (so one lucky answer doesn't count). Decide where the rule belongs, backend or frontend, and explain why in your pull request.

## Verify completion

All frontend tests pass, and you can explain why the progress page has two charts instead of one chart with two axes.
