import "@fontsource-variable/inter";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import App from "./App";
import { ToastProvider } from "./components/Toast";
import "./index.css";
import { RouterProvider } from "./lib/router";
import { followSystemTheme } from "./lib/theme";

const queryClient = new QueryClient({
  defaultOptions: {
    // Refetching on focus could replace what the user is editing; data only changes via actions.
    queries: { refetchOnWindowFocus: false, staleTime: 30_000 },
  },
});

followSystemTheme();

createRoot(document.getElementById("root") as HTMLElement).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider>
        <ToastProvider>
          <App />
        </ToastProvider>
      </RouterProvider>
    </QueryClientProvider>
  </StrictMode>,
);
