import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";

import { ToastProvider } from "../components/Toast";
import { RouterProvider } from "../lib/router";

/** Render with everything the app provides: data cache, router and toasts. */
export function renderWithClient(ui: ReactElement) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <RouterProvider>
        <ToastProvider>{ui}</ToastProvider>
      </RouterProvider>
    </QueryClientProvider>,
  );
}
