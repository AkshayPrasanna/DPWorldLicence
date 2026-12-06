import type { SVGProps } from "react";

// Small inline icons (24x24 grid, stroke style) so the app needs no icon library.
function Icon(props: SVGProps<SVGSVGElement> & { d: string }) {
  const { d, ...rest } = props;
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className="h-4 w-4 shrink-0"
      {...rest}
    >
      <path d={d} />
    </svg>
  );
}

type P = SVGProps<SVGSVGElement>;

export const PlusIcon = (p: P) => <Icon d="M12 5v14M5 12h14" {...p} />;
export const TrashIcon = (p: P) => (
  <Icon d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6" {...p} />
);
export const MenuIcon = (p: P) => <Icon d="M4 6h16M4 12h16M4 18h16" {...p} />;
export const CloseIcon = (p: P) => <Icon d="M6 6l12 12M18 6L6 18" {...p} />;
export const UploadIcon = (p: P) => (
  <Icon d="M12 16V4M7 9l5-5 5 5M4 16v3a1 1 0 001 1h14a1 1 0 001-1v-3" {...p} />
);
export const CardIcon = (p: P) => (
  <Icon d="M3 6h18v12H3zM7 11h4M7 14h6M15 10h2v3h-2z" {...p} />
);
export const ArrowLeftIcon = (p: P) => <Icon d="M19 12H5M11 6l-6 6 6 6" {...p} />;
export const SearchIcon = (p: P) => <Icon d="M11 18a7 7 0 100-14 7 7 0 000 14zM20 20l-4-4" {...p} />;
export const CheckIcon = (p: P) => <Icon d="M5 12.5l4.5 4.5L19 7.5" {...p} />;
export const SunIcon = (p: P) => (
  <Icon
    d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6L7 7M17 17l1.4 1.4M5.6 18.4L7 17M17 7l1.4-1.4M12 8a4 4 0 100 8 4 4 0 000-8z"
    {...p}
  />
);
export const ChatIcon = (p: P) => (
  <Icon d="M4 5h16v11H9l-5 4zM8 9.5h8M8 12.5h5" {...p} />
);
export const MoonIcon = (p: P) => <Icon d="M20 14.5A8 8 0 019.5 4a8 8 0 1010.5 10.5z" {...p} />;
