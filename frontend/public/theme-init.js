// Runs before the page paints so a dark-mode user never sees a white flash. It is an external file
// (not inline) because the app's Content-Security-Policy only allows same-origin scripts.
(function () {
  try {
    var stored = localStorage.getItem("theme");
    var dark = stored ? stored === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    if (dark) document.documentElement.classList.add("dark");
  } catch (e) {
    /* storage or matchMedia unavailable: stay light */
  }
})();
