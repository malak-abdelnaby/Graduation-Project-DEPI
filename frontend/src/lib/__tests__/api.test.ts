import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiFetch, toApiError } from "@/lib/api";

afterEach(() => vi.unstubAllGlobals());

describe("toApiError", () => {
  it("reads the backend's standard error shape, including field errors", async () => {
    const response = Response.json(
      {
        error: {
          code: "validation_error",
          message: "Some fields are invalid.",
          request_id: "abc12345",
          details: [{ field: "email", issue: "value is not a valid email address" }],
        },
      },
      { status: 422 },
    );
    const error = await toApiError(response);
    expect(error.status).toBe(422);
    expect(error.code).toBe("validation_error");
    expect(error.fieldErrors).toEqual({ email: "value is not a valid email address" });
    expect(error.requestId).toBe("abc12345");
  });

  it("falls back to a generic message when the body isn't JSON", async () => {
    const error = await toApiError(new Response("<html>Bad gateway</html>", { status: 502 }));
    expect(error.code).toBe("unknown_error");
    expect(error.message).toContain("502");
  });
});

describe("apiFetch", () => {
  it("calls the same-origin proxy with the CSRF header", async () => {
    const fetchMock = vi.fn().mockResolvedValue(Response.json({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);
    await apiFetch("/auth/login", { method: "POST", body: { email: "a@b.co" } });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/auth/login");
    expect(init.headers["X-Requested-With"]).toBe("intervo");
    expect(init.credentials).toBe("same-origin");
  });

  it("turns a network failure into an ApiError", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(apiFetch("/auth/me")).rejects.toBeInstanceOf(ApiError);
  });
});
