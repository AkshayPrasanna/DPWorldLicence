import {
  type AnchorHTMLAttributes,
  type ReactNode,
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

/**
 * A tiny router. The app has three screens, so a library would be more code than the problem.
 * Real URLs (not hash or query tricks) mean the back button, reloads and shared links all work.
 */
export type Route =
  | { name: "home" }
  | { name: "upload" }
  | { name: "ask" }
  | { name: "licence"; id: string }
  | { name: "notfound" };

const ID = /^[0-9a-f]{32}$/;

export const paths = {
  home: "/",
  upload: "/upload",
  ask: "/ask",
  licence: (id: string) => `/licences/${id}`,
};

export function parseRoute(pathname: string, search = ""): Route {
  const clean = pathname.replace(/\/+$/, "") || "/";
  if (clean === "/") {
    // Links from the first version of the UI looked like /?doc=<id>.
    const legacy = new URLSearchParams(search).get("doc");
    return legacy && ID.test(legacy) ? { name: "licence", id: legacy } : { name: "home" };
  }
  if (clean === "/upload") return { name: "upload" };
  if (clean === "/ask") return { name: "ask" };
  const match = /^\/licences\/([0-9a-f]{32})$/.exec(clean);
  return match ? { name: "licence", id: match[1] } : { name: "notfound" };
}

interface RouterValue {
  route: Route;
  navigate: (to: string, options?: { replace?: boolean }) => void;
}

const RouterContext = createContext<RouterValue | null>(null);

export function RouterProvider({ children }: { children: ReactNode }) {
  const [location, setLocation] = useState(() => ({
    pathname: window.location.pathname,
    search: window.location.search,
  }));

  useEffect(() => {
    const onPop = () =>
      setLocation({ pathname: window.location.pathname, search: window.location.search });
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const navigate = useCallback((to: string, options?: { replace?: boolean }) => {
    const url = new URL(to, window.location.origin);
    const target = url.pathname + url.search;
    if (options?.replace) window.history.replaceState({}, "", target);
    else window.history.pushState({}, "", target);
    setLocation({ pathname: url.pathname, search: url.search });
  }, []);

  const route = useMemo(() => parseRoute(location.pathname, location.search), [location]);

  useEffect(() => {
    if (route.name === "licence" && location.pathname === "/") {
      navigate(paths.licence(route.id), { replace: true }); // tidy a legacy ?doc= link
    }
  }, [route, location.pathname, navigate]);

  const value = useMemo(() => ({ route, navigate }), [route, navigate]);
  return <RouterContext.Provider value={value}>{children}</RouterContext.Provider>;
}

export function useRouter(): RouterValue {
  const value = useContext(RouterContext);
  if (!value) throw new Error("useRouter must be used inside <RouterProvider>");
  return value;
}

/** A real <a href>, so middle-click, copy-link and screen readers work, but navigation stays in-app. */
export function Link({
  to,
  onClick,
  ...rest
}: { to: string } & AnchorHTMLAttributes<HTMLAnchorElement>) {
  const { navigate } = useRouter();
  return (
    <a
      href={to}
      {...rest}
      onClick={(event) => {
        onClick?.(event);
        const modified = event.metaKey || event.ctrlKey || event.shiftKey || event.altKey;
        if (event.defaultPrevented || event.button !== 0 || modified || rest.target === "_blank") {
          return;
        }
        event.preventDefault();
        navigate(to);
      }}
    />
  );
}
