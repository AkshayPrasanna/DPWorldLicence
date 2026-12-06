export type ExpiryState = "none" | "expired" | "soon" | "ok";

export interface ExpiryInfo {
  state: ExpiryState;
  /** Whole days until expiry (negative once expired). */
  days: number;
  /** Short text for a badge, e.g. "Expires in 12 d". Empty when there is nothing to flag. */
  badge: string;
}

export const EXPIRING_SOON_DAYS = 90;

/** How close a licence is to expiring, from its ISO date (YYYY-MM-DD) and the viewer's today. */
export function expiryInfo(iso: string | null | undefined, now: Date = new Date()): ExpiryInfo {
  if (!iso || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return { state: "none", days: 0, badge: "" };
  const end = Date.UTC(Number(iso.slice(0, 4)), Number(iso.slice(5, 7)) - 1, Number(iso.slice(8, 10)));
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  const days = Math.round((end - today) / 86_400_000);
  if (days < 0) return { state: "expired", days, badge: "Expired" };
  if (days <= EXPIRING_SOON_DAYS) {
    return { state: "soon", days, badge: days === 0 ? "Expires today" : `Expires in ${days} d` };
  }
  return { state: "ok", days, badge: "" };
}
