const MIN = 60_000;
const HOUR = 60 * MIN;
const DAY = 24 * HOUR;

/** "just now", "5 min ago", "2 h ago", "3 d ago". */
export function timeAgo(iso: string, now: number = Date.now()): string {
  const elapsed = Math.max(now - new Date(iso).getTime(), 0);
  if (elapsed < MIN) return "just now";
  if (elapsed < HOUR) return `${Math.floor(elapsed / MIN)} min ago`;
  if (elapsed < DAY) return `${Math.floor(elapsed / HOUR)} h ago`;
  return `${Math.floor(elapsed / DAY)} d ago`;
}

/** How long a draft has before it is removed: "23 h left", "45 min left", "expiring". */
export function timeLeft(iso: string, now: number = Date.now()): string {
  const remaining = new Date(iso).getTime() - now;
  if (remaining < MIN) return "expiring";
  if (remaining < HOUR) return `${Math.floor(remaining / MIN)} min left`;
  return `${Math.floor(remaining / HOUR)} h left`;
}

/** "5 Dec 2026, 14:03" in the viewer's own timezone. */
export function formatDateTime(iso: string): string {
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(
    new Date(iso),
  );
}
