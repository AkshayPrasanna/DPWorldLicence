import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { Link, RouterProvider, parseRoute, paths, useRouter } from "./router";

const ID = "a".repeat(32);

describe("parseRoute", () => {
  it.each([
    ["/", "", { name: "home" }],
    ["/upload", "", { name: "upload" }],
    ["/upload/", "", { name: "upload" }],
    ["/ask", "", { name: "ask" }],
    ["/ask/", "", { name: "ask" }],
    [`/licences/${ID}`, "", { name: "licence", id: ID }],
    [`/licences/${ID}/`, "", { name: "licence", id: ID }],
    ["/licences", "", { name: "notfound" }],
    ["/licences/not-a-real-id", "", { name: "notfound" }],
    [`/licences/${"A".repeat(32)}`, "", { name: "notfound" }],
    ["/licences/../../etc/passwd", "", { name: "notfound" }],
    ["/nope", "", { name: "notfound" }],
  ])("%s%s", (pathname, search, expected) => {
    expect(parseRoute(pathname, search)).toEqual(expected);
  });

  it("understands links from the first version of the UI", () => {
    expect(parseRoute("/", `?doc=${ID}`)).toEqual({ name: "licence", id: ID });
    expect(parseRoute("/", "?doc=garbage")).toEqual({ name: "home" });
  });

  it("builds the same paths it parses", () => {
    expect(parseRoute(paths.home)).toEqual({ name: "home" });
    expect(parseRoute(paths.upload)).toEqual({ name: "upload" });
    expect(parseRoute(paths.ask)).toEqual({ name: "ask" });
    expect(parseRoute(paths.licence(ID))).toEqual({ name: "licence", id: ID });
  });
});

function Probe() {
  const { route, navigate } = useRouter();
  return (
    <div>
      <p data-testid="route">{route.name === "licence" ? `licence:${route.id}` : route.name}</p>
      <Link to="/upload">Go upload</Link>
      <Link to={`/licences/${ID}`} target="_blank">
        New tab
      </Link>
      <button onClick={() => navigate("/", { replace: true })}>replace home</button>
    </div>
  );
}

const renderProbe = () =>
  render(
    <RouterProvider>
      <Probe />
    </RouterProvider>,
  );

describe("RouterProvider and Link", () => {
  it("starts on the current URL", () => {
    window.history.pushState({}, "", "/upload");
    renderProbe();
    expect(screen.getByTestId("route")).toHaveTextContent("upload");
  });

  it("navigates without a page load and updates the address bar", async () => {
    renderProbe();
    await userEvent.click(screen.getByRole("link", { name: "Go upload" }));
    expect(screen.getByTestId("route")).toHaveTextContent("upload");
    expect(window.location.pathname).toBe("/upload");
  });

  it("renders a real link, so copy-link and middle-click work", () => {
    renderProbe();
    expect(screen.getByRole("link", { name: "Go upload" })).toHaveAttribute("href", "/upload");
  });

  it("leaves modified clicks and new-tab links to the browser", async () => {
    renderProbe();
    const user = userEvent.setup();

    await user.keyboard("{Control>}");
    await user.click(screen.getByRole("link", { name: "Go upload" }));
    await user.keyboard("{/Control}");
    await user.click(screen.getByRole("link", { name: "New tab" }));

    expect(screen.getByTestId("route")).toHaveTextContent("home"); // we did not intercept them
  });

  it("follows the browser's back button", async () => {
    renderProbe();
    await userEvent.click(screen.getByRole("link", { name: "Go upload" }));
    expect(screen.getByTestId("route")).toHaveTextContent("upload");

    await act(async () => {
      window.history.back();
      await new Promise((resolve) => setTimeout(resolve, 20));
    });

    expect(screen.getByTestId("route")).toHaveTextContent("home");
  });

  it("can replace instead of push, so back does not return to a transient URL", async () => {
    window.history.pushState({}, "", "/upload");
    renderProbe();
    const before = window.history.length;
    await userEvent.click(screen.getByRole("button", { name: "replace home" }));
    expect(window.history.length).toBe(before);
    expect(window.location.pathname).toBe("/");
  });

  it("tidies a legacy ?doc= link into a proper URL", () => {
    window.history.pushState({}, "", `/?doc=${ID}`);
    renderProbe();
    expect(screen.getByTestId("route")).toHaveTextContent(`licence:${ID}`);
    expect(window.location.pathname).toBe(`/licences/${ID}`);
    expect(window.location.search).toBe("");
  });

  it("refuses to be used without a provider", () => {
    expect(() => render(<Probe />)).toThrow(/RouterProvider/);
  });
});
