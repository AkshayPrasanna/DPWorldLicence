import { useSyncExternalStore } from "react";

export type Theme = "light" | "dark";

const KEY = "theme";
const listeners = new Set<() => void>();

const isDark = () => document.documentElement.classList.contains("dark");

function apply(theme: Theme) {
  document.documentElement.classList.toggle("dark", theme === "dark");
  listeners.forEach((listener) => listener());
}

/** Switch theme and remember the choice. An explicit choice stops us following the OS setting. */
export function toggleTheme() {
  const next: Theme = isDark() ? "light" : "dark";
  try {
    localStorage.setItem(KEY, next);
  } catch {
    /* private mode: the choice just will not persist */
  }
  apply(next);
}

/** Follow the operating system's light/dark setting until the user picks one explicitly. */
export function followSystemTheme(): () => void {
  const query = window.matchMedia?.("(prefers-color-scheme: dark)");
  if (!query) return () => {};
  const onChange = () => {
    try {
      if (localStorage.getItem(KEY)) return;
    } catch {
      /* ignore */
    }
    apply(query.matches ? "dark" : "light");
  };
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

export function useTheme(): { theme: Theme; toggle: () => void } {
  const dark = useSyncExternalStore(subscribe, isDark, () => false);
  return { theme: dark ? "dark" : "light", toggle: toggleTheme };
}
