import { describe, expect, it } from "vitest";

import { validateEmail, validateNewPassword, validateRegistration } from "@/lib/validation";

describe("validateEmail", () => {
  it("accepts a normal address", () => {
    expect(validateEmail("ada@example.com")).toBeUndefined();
  });
  it("rejects empty and malformed addresses", () => {
    expect(validateEmail("  ")).toMatch(/enter your email/i);
    expect(validateEmail("ada@example")).toMatch(/valid email/i);
  });
});

describe("validateNewPassword", () => {
  it("requires at least 10 characters, matching the backend rule", () => {
    expect(validateNewPassword("123456789")).toBeDefined();
    expect(validateNewPassword("1234567890")).toBeUndefined();
  });
});

describe("validateRegistration", () => {
  it("returns only the fields that have errors", () => {
    expect(
      validateRegistration({ email: "ada@example.com", password: "short", displayName: "Ada" }),
    ).toEqual({ password: expect.any(String) });
  });
});
