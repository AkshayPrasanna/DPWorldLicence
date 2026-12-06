import { Link, paths } from "../lib/router";
import { ArrowLeftIcon } from "./icons";

/** "← Licences / Name": always a visible way back to the list, and where you are now. */
export function Breadcrumb({ current }: { current: string }) {
  return (
    <nav aria-label="Breadcrumb">
      <ol className="flex min-w-0 items-center gap-2 text-sm text-muted">
        <li>
          <Link
            to={paths.home}
            className="inline-flex items-center gap-1.5 rounded-md py-1 pr-1 font-medium text-primary-text hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <ArrowLeftIcon className="h-3.5 w-3.5" /> Licences
          </Link>
        </li>
        <li aria-hidden="true" className="text-subtle">
          /
        </li>
        <li aria-current="page" className="min-w-0 truncate text-fg">
          {current}
        </li>
      </ol>
    </nav>
  );
}
