import { MenuIcon } from "../../components/icons";
import { Button } from "../../components/ui";
import { Brand, ThemeToggle } from "./Sidebar";

/** On small screens the sidebar is hidden, so the top bar carries the menu, home and theme. */
export function MobileBar({ onMenu }: { onMenu: () => void }) {
  return (
    <header className="flex items-center gap-2 border-b border-line bg-surface px-3 py-2 lg:hidden">
      <Button variant="ghost" aria-label="Open menu" className="px-2.5" onClick={onMenu}>
        <MenuIcon />
      </Button>
      <Brand />
      <span className="flex-1" />
      <ThemeToggle />
    </header>
  );
}
