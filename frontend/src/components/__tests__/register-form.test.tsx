import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/components/auth";
import { RegisterForm } from "@/components/auth-forms";

const push = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, replace: vi.fn() }),
}));

function jsonResponse(body: unknown, status = 200) {
  return Response.json(body, { status });
}

beforeEach(() => {
  push.mockReset();
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function renderForm(fetchMock: ReturnType<typeof vi.fn>) {
  vi.stubGlobal("fetch", fetchMock);
  render(
    <AuthProvider>
      <RegisterForm />
    </AuthProvider>,
  );
}

describe("RegisterForm", () => {
  it("shows field errors without calling the register endpoint", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ error: {} }, 401));
    renderForm(fetchMock);
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByText(/enter the name/i)).toBeTruthy();
    expect(screen.getByLabelText("Email").getAttribute("aria-invalid")).toBe("true");
    const registerCalls = fetchMock.mock.calls.filter(([url]) => url === "/api/auth/register");
    expect(registerCalls).toHaveLength(0);
  });

  it("shows the server's message when the email is taken", async () => {
    const fetchMock = vi.fn((url: string) =>
      Promise.resolve(
        url === "/api/auth/me"
          ? jsonResponse({ error: { code: "not_authenticated" } }, 401)
          : jsonResponse(
              {
                error: {
                  code: "email_taken",
                  message: "An account with this email already exists.",
                },
              },
              409,
            ),
      ),
    );
    renderForm(fetchMock);
    await userEvent.type(screen.getByLabelText("Name"), "Ada");
    await userEvent.type(screen.getByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "correct horse battery");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect((await screen.findByRole("alert")).textContent).toContain("already exists");
    expect(push).not.toHaveBeenCalled();
  });

  it("goes to the dashboard after a successful registration", async () => {
    const fetchMock = vi.fn((url: string) =>
      Promise.resolve(
        url === "/api/auth/me"
          ? jsonResponse({ error: { code: "not_authenticated" } }, 401)
          : jsonResponse({ id: "1", email: "ada@example.com", display_name: "Ada" }, 201),
      ),
    );
    renderForm(fetchMock);
    await userEvent.type(screen.getByLabelText("Name"), "Ada");
    await userEvent.type(screen.getByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "correct horse battery");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));

    await vi.waitFor(() => expect(push).toHaveBeenCalledWith("/dashboard"));
  });
});
