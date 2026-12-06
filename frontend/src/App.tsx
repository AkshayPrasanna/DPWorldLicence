import { useEffect, useRef, useState } from "react";

import { Card, buttonClass } from "./components/ui";
import { HomePage } from "./features/home/HomePage";
import { AskPage } from "./features/library/AskPage";
import { LicencePage } from "./features/licence/LicencePage";
import { MobileBar } from "./features/shell/MobileBar";
import { Sidebar } from "./features/shell/Sidebar";
import { UploadPage } from "./features/upload/UploadPage";
import { Link, type Route, paths, useRouter } from "./lib/router";

function NotFound() {
  return (
    <Card className="mx-auto mt-10 flex max-w-md flex-col items-center gap-3 p-8 text-center">
      <h1 className="text-xl font-semibold">Page not found</h1>
      <p className="text-sm text-muted">That address does not lead anywhere in this app.</p>
      <Link to={paths.home} className={buttonClass("primary")}>
        Back to all licences
      </Link>
    </Card>
  );
}

function Page({ route }: { route: Route }) {
  switch (route.name) {
    case "home":
      return <HomePage />;
    case "upload":
      return <UploadPage />;
    case "ask":
      return <AskPage />;
    case "licence":
      return <LicencePage key={route.id} id={route.id} />;
    default:
      return <NotFound />;
  }
}

/**
 * The shell: navigation on the left (a slide-over on small screens) and one page on the right.
 * Where you are is always visible, and the logo, the sidebar and every page's breadcrumb lead home.
 */
export default function App() {
  const { route } = useRouter();
  const [menuOpen, setMenuOpen] = useState(false);
  const mainRef = useRef<HTMLElement>(null);

  const routeKey = route.name === "licence" ? `licence:${route.id}` : route.name;
  useEffect(() => {
    setMenuOpen(false); // choosing something closes the mobile menu
    mainRef.current?.scrollTo?.({ top: 0 }); // and a new page starts at the top
  }, [routeKey]);

  return (
    <div className="flex h-dvh bg-bg text-fg">
      <Sidebar open={menuOpen} onClose={() => setMenuOpen(false)} />
      <div className="flex min-w-0 flex-1 flex-col">
        <MobileBar onMenu={() => setMenuOpen(true)} />
        <main ref={mainRef} className="flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-6xl px-4 py-6 lg:px-10 lg:py-8">
            <Page route={route} />
          </div>
        </main>
      </div>
    </div>
  );
}
