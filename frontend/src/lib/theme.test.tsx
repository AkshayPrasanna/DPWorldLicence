import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { followSystemTheme, toggleTheme, useTheme } from "./theme";

const isDark = () => document.documentElement.classList.contains("dark");

function Probe() {
  const { theme, toggle } = useTheme();
  return <button onClick={toggle}>theme: {theme}</button>;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("theme", () => {
  it("toggles the dark class and remembers the choice", () => {
    toggleTheme();
    expect(isDark()).toBe(true);
    expect(localStorage.getItem("theme")).toBe("dark");

    toggleTheme();
    expect(isDark()).toBe(false);
    expect(localStorage.getItem("theme")).toBe("light");
  });

  it("keeps every component showing the current theme in step", async () => {
    render(
      <>
        <Probe />
        <Probe />
      </>,
    );
    expect(screen.getAllByRole("button", { name: "theme: light" })).toHaveLength(2);

    await userEvent.click(screen.getAllByRole("button")[0]);

    expect(screen.getAllByRole("button", { name: "theme: dark" })).toHaveLength(2);
  });

  it("starts from whatever the page already applied (set before paint)", () => {
    document.documentElement.classList.add("dark");
    render(<Probe />);
    expect(screen.getByRole("button", { name: "theme: dark" })).toBeInTheDocument();
  });
});

describe("followSystemTheme", () => {
  function fakeMediaQuery() {
    let handler: (() => void) | undefined;
    const query = {
      matches: false,
      addEventListener: (_: string, fn: () => void) => (handler = fn),
      removeEventListener: () => (handler = undefined),
    };
    vi.stubGlobal("matchMedia", () => query);
    return {
      change(dark: boolean) {
        query.matches = dark;
        handler?.();
      },
    };
  }

  it("follows the operating system until the user chooses", () => {
    const system = fakeMediaQuery();
    const stop = followSystemTheme();

    act(() => system.change(true));
    expect(isDark()).toBe(true);
    act(() => system.change(false));
    expect(isDark()).toBe(false);
    stop();
  });

  it("stops following once the user has picked a theme", () => {
    const system = fakeMediaQuery();
    followSystemTheme();
    act(() => toggleTheme()); // the user picks dark
    expect(isDark()).toBe(true);

    act(() => system.change(false)); // the OS says light, but the user's choice wins

    expect(isDark()).toBe(true);
  });

  it("does nothing where matchMedia does not exist", () => {
    vi.stubGlobal("matchMedia", undefined);
    expect(() => followSystemTheme()()).not.toThrow();
  });
});
