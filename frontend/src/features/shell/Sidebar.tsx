import type { ReactNode } from "react";

import { useDocuments } from "../../api/hooks";
import { CardIcon, ChatIcon, CloseIcon, MoonIcon, PlusIcon, SunIcon } from "../../components/icons";
import { Button, buttonClass, cx } from "../../components/ui";
import { Link, paths, useRouter } from "../../lib/router";
import { useTheme } from "../../lib/theme";

export function Brand() {
  return (
    <Link
      to={paths.home}
      aria-label="Licence reader, home"
      className="flex items-center gap-2.5 rounded-lg focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
    >
      <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-primary-fg">
        <CardIcon className="h-5 w-5" />
      </span>
      <span className="text-base font-semibold tracking-tight text-fg">Licence reader</span>
    </Link>
  );
}

export function ThemeToggle({ withLabel = false }: { withLabel?: boolean }) {
  const { theme, toggle } = useTheme();
  const next = theme === "dark" ? "light" : "dark";
  return (
    <Button
      variant="ghost"
      onClick={toggle}
      aria-label={`Switch to ${next} theme`}
      title={`Switch to ${next} theme`}
      className={withLabel ? "w-full justify-start" : "px-2.5"}
    >
      {theme === "dark" ? <SunIcon /> : <MoonIcon />}
      {withLabel && <span>{theme === "dark" ? "Light theme" : "Dark theme"}</span>}
    </Button>
  );
}

function NavItem({
  to,
  active,
  icon,
  count,
  children,
}: {
  to: string;
  active: boolean;
  icon: ReactNode;
  count?: number;
  children: ReactNode;
}) {
  return (
    <Link
      to={to}
      aria-current={active ? "page" : undefined}
      className={cx(
        "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
        "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary",
        active ? "bg-primary-soft text-primary-text" : "text-muted hover:bg-surface-2 hover:text-fg",
      )}
    >
      {icon}
      <span className="flex-1">{children}</span>
      {count !== undefined && (
        <span
          className={cx(
            "rounded-full px-2 py-0.5 text-xs font-medium tabular-nums",
            active ? "bg-primary/15 text-primary-text" : "bg-surface-2 text-muted",
          )}
        >
          {count}
        </span>
      )}
    </Link>
  );
}

interface Props {
  /** Mobile only: whether the slide-over is showing. On large screens the panel is always there. */
  open: boolean;
  onClose: () => void;
}

/** Navigation only: where am I, where can I go. The list itself lives on the home page. */
export function Sidebar({ open, onClose }: Props) {
  const { route } = useRouter();
  const documents = useDocuments();

  return (
    <>
      {open && (
        <div
          data-testid="sidebar-backdrop"
          className="fixed inset-0 z-30 bg-overlay lg:hidden"
          onClick={onClose}
        />
      )}
      <aside
        aria-label="Main navigation"
        className={cx(
          "fixed inset-y-0 left-0 z-40 flex w-72 max-w-[85vw] flex-col border-r border-line bg-surface",
          "transition-transform lg:static lg:z-auto lg:w-64 lg:translate-x-0",
          open ? "translate-x-0" : "-translate-x-full",
        )}
      >
        <div className="flex items-center justify-between px-4 py-4">
          <Brand />
          <Button variant="ghost" aria-label="Close menu" className="px-2.5 lg:hidden" onClick={onClose}>
            <CloseIcon />
          </Button>
        </div>

        <div className="px-3 pb-3">
          <Link to={paths.upload} className={buttonClass("primary", "w-full")}>
            <PlusIcon /> Upload licence
          </Link>
        </div>

        <nav aria-label="Primary" className="flex flex-1 flex-col gap-1 px-3">
          <NavItem
            to={paths.home}
            active={route.name === "home" || route.name === "licence"}
            icon={<CardIcon />}
            count={documents.data?.length}
          >
            Licences
          </NavItem>
          <NavItem to={paths.ask} active={route.name === "ask"} icon={<ChatIcon />}>
            Ask your licences
          </NavItem>
        </nav>

        <div className="flex flex-col gap-1 border-t border-line p-3">
          <ThemeToggle withLabel />
          <p className="px-3 pt-1 text-xs text-subtle">
            Drafts are removed automatically unless you save them.
          </p>
        </div>
      </aside>
    </>
  );
}
