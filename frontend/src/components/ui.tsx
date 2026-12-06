import type { ButtonHTMLAttributes, ReactNode } from "react";

export const cx = (...parts: (string | false | null | undefined)[]) => parts.filter(Boolean).join(" ");

export type Tone = "green" | "amber" | "blue" | "slate" | "red";

const TONES: Record<Tone, { badge: string; banner: string }> = {
  green: {
    badge: "bg-success-soft text-success-text ring-success-line",
    banner: "border-success-line bg-success-soft text-success-text",
  },
  amber: {
    badge: "bg-warn-soft text-warn-text ring-warn-line",
    banner: "border-warn-line bg-warn-soft text-warn-text",
  },
  blue: {
    badge: "bg-info-soft text-info-text ring-info-line",
    banner: "border-info-line bg-info-soft text-info-text",
  },
  slate: {
    badge: "bg-neutral-soft text-neutral-text ring-neutral-line",
    banner: "border-neutral-line bg-neutral-soft text-neutral-text",
  },
  red: {
    badge: "bg-danger-soft text-danger-text ring-danger-line",
    banner: "border-danger-line bg-danger-soft text-danger-text",
  },
};

export function Badge({
  tone,
  title,
  children,
}: {
  tone: Tone;
  title?: string;
  children: ReactNode;
}) {
  return (
    <span
      title={title}
      className={cx(
        "inline-flex items-center whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset",
        TONES[tone].badge,
      )}
    >
      {children}
    </span>
  );
}

export function Banner({
  tone,
  children,
  role,
  className,
}: {
  tone: Tone;
  children: ReactNode;
  role?: "alert" | "status";
  className?: string;
}) {
  return (
    <div
      role={role}
      className={cx("rounded-lg border px-3.5 py-2.5 text-sm", TONES[tone].banner, className)}
    >
      {children}
    </div>
  );
}

export type Variant = "primary" | "secondary" | "ghost" | "danger" | "danger-solid";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-primary text-primary-fg shadow-sm hover:bg-primary-hover",
  secondary: "border border-line-strong bg-surface text-fg shadow-sm hover:bg-surface-2",
  ghost: "text-muted hover:bg-surface-2 hover:text-fg",
  danger: "border border-danger-line bg-surface text-danger-text hover:bg-danger-soft",
  "danger-solid": "bg-danger text-white shadow-sm hover:bg-danger-hover",
};

/** Button styling as a class string, so a router <Link> can look exactly like a <Button>. */
export function buttonClass(variant: Variant = "secondary", className?: string): string {
  return cx(
    "inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-lg px-3.5 py-2 text-sm font-medium",
    "transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-bg",
    "disabled:cursor-not-allowed disabled:opacity-50",
    VARIANTS[variant],
    className,
  );
}

export function Button({
  variant = "secondary",
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return <button type="button" {...props} className={buttonClass(variant, className)} />;
}

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <div className={cx("rounded-xl border border-line bg-surface shadow-[var(--shadow-card)]", className)}>
      {children}
    </div>
  );
}

export function Spinner({ label }: { label: string }) {
  return (
    <div role="status" className="flex items-center gap-2 text-sm text-muted">
      <span
        aria-hidden="true"
        className="h-4 w-4 animate-spin rounded-full border-2 border-line-strong border-t-primary"
      />
      {label}
    </div>
  );
}
