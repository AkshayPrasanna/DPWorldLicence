import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { describe, expect, it, vi } from "vitest";

import { DOC_ID, summary } from "../../test/fixtures";
import { renderWithClient } from "../../test/render";
import { server } from "../../test/server";
import { MobileBar } from "./MobileBar";
import { Sidebar } from "./Sidebar";

const setup = (path = "/", open = false) => {
  window.history.pushState({}, "", path);
  const onClose = vi.fn();
  renderWithClient(<Sidebar open={open} onClose={onClose} />);
  return { onClose, user: userEvent.setup() };
};

describe("Sidebar navigation", () => {
  it("offers home, upload, and a way back via the logo", () => {
    setup();
    expect(screen.getByRole("link", { name: "Licence reader, home" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "Upload licence" })).toHaveAttribute("href", "/upload");
    expect(screen.getByRole("link", { name: /^Licences/ })).toHaveAttribute("href", "/");
  });

  it("leads to asking questions across all licences, and marks it when you are there", () => {
    setup("/ask");
    const link = screen.getByRole("link", { name: "Ask your licences" });
    expect(link).toHaveAttribute("href", "/ask");
    expect(link).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: /^Licences/ })).not.toHaveAttribute("aria-current");
  });

  it("shows how many licences there are", async () => {
    server.use(http.get("*/api/documents", () => HttpResponse.json([summary(), summary({ id: "b".repeat(32) })])));
    setup();
    expect(await screen.findByText("2", { selector: "span" })).toBeInTheDocument();
  });

  it.each([
    ["/", true],
    [`/licences/${DOC_ID}`, true], // a licence belongs to the Licences section
    ["/upload", false],
  ])("marks Licences as the current section on %s: %s", (path, active) => {
    setup(path);
    const link = screen.getByRole("link", { name: /^Licences/ });
    if (active) expect(link).toHaveAttribute("aria-current", "page");
    else expect(link).not.toHaveAttribute("aria-current");
  });

  it("navigates", async () => {
    const { user } = setup(`/licences/${DOC_ID}`);
    await user.click(screen.getByRole("link", { name: /^Licences/ }));
    expect(window.location.pathname).toBe("/");
    await user.click(screen.getByRole("link", { name: "Upload licence" }));
    expect(window.location.pathname).toBe("/upload");
    await user.click(screen.getByRole("link", { name: "Licence reader, home" }));
    expect(window.location.pathname).toBe("/");
  });

  it("switches between light and dark themes and says which it will switch to", async () => {
    const { user } = setup();
    const toggle = screen.getByRole("button", { name: "Switch to dark theme" });

    await user.click(toggle);

    expect(document.documentElement).toHaveClass("dark");
    expect(screen.getByRole("button", { name: "Switch to light theme" })).toHaveTextContent("Light theme");
    await user.click(screen.getByRole("button", { name: "Switch to light theme" }));
    expect(document.documentElement).not.toHaveClass("dark");
  });
});

describe("Sidebar on small screens", () => {
  it("closes from the backdrop and the close button", async () => {
    const { onClose, user } = setup("/", true);
    await user.click(screen.getByTestId("sidebar-backdrop"));
    await user.click(screen.getByRole("button", { name: "Close menu" }));
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it("has no backdrop while closed", () => {
    setup("/", false);
    expect(screen.queryByTestId("sidebar-backdrop")).not.toBeInTheDocument();
  });
});

describe("MobileBar", () => {
  it("carries the menu, a home link and the theme toggle", async () => {
    window.history.pushState({}, "", "/upload");
    const onMenu = vi.fn();
    renderWithClient(<MobileBar onMenu={onMenu} />);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Open menu" }));
    expect(onMenu).toHaveBeenCalledOnce();

    await user.click(screen.getByRole("link", { name: "Licence reader, home" }));
    expect(window.location.pathname).toBe("/");

    await user.click(screen.getByRole("button", { name: "Switch to dark theme" }));
    expect(document.documentElement).toHaveClass("dark");
  });
});

