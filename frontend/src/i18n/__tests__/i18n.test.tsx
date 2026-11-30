import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { ar } from "@/i18n/ar";
import { en } from "@/i18n/en";
import { I18nProvider, localeFor, translate, useI18n } from "@/i18n";

function keys(obj: object, prefix = ""): string[] {
  return Object.entries(obj).flatMap(([k, v]) => (typeof v === "string" ? [`${prefix}${k}`] : keys(v as object, `${prefix}${k}.`)));
}

afterEach(() => {
  cleanup();
  window.localStorage.clear();
  document.documentElement.lang = "en";
  document.documentElement.dir = "ltr";
});

describe("dictionaries", () => {
  it("Arabic has exactly the English keys, and no empty strings", () => {
    expect(keys(ar).sort()).toEqual(keys(en).sort());
    expect(keys(ar).filter((k) => !translate("ar", k).trim())).toEqual([]);
  });

  it("keeps placeholders in both languages", () => {
    const placeholders = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort();
    const mismatched = keys(en).filter((k) => placeholders(translate("en", k)).join() !== placeholders(translate("ar", k)).join());
    expect(mismatched).toEqual([]);
  });

  it("fills parameters and falls back to English, then to the key", () => {
    expect(translate("en", "dashboard.welcome", { name: "Ada" })).toBe("Welcome, Ada");
    expect(translate("ar", "dashboard.welcome", { name: "عمر" })).toBe("مرحباً، عمر");
    expect(translate("ar", "no.such.key")).toBe("no.such.key");
    expect(localeFor("ar-EG")).toBe("ar");
    expect(localeFor("en")).toBe("en");
  });
});

function Switcher() {
  const { t, setLocale, dir } = useI18n();
  return (
    <div>
      <p>{t("nav.dashboard")}</p>
      <p data-testid="dir">{dir}</p>
      <button onClick={() => setLocale("ar")}>ar</button>
    </div>
  );
}

describe("I18nProvider", () => {
  it("switches to Arabic, right-to-left, and remembers the choice", async () => {
    render(
      <I18nProvider>
        <Switcher />
      </I18nProvider>,
    );
    expect(screen.getByText("Dashboard")).toBeTruthy();
    await act(async () => screen.getByText("ar").click());
    expect(screen.getByText("لوحة التحكم")).toBeTruthy();
    expect(screen.getByTestId("dir").textContent).toBe("rtl");
    expect(document.documentElement.dir).toBe("rtl");
    expect(document.documentElement.lang).toBe("ar");
    expect(window.localStorage.getItem("intervo:locale")).toBe("ar");
  });
});
