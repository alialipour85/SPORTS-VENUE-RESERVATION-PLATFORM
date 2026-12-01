const root = document.documentElement;
const systemTheme = window.matchMedia("(prefers-color-scheme: dark)");
let preference;
try {
  preference = localStorage.getItem("varzeshyar-theme");
} catch {}

function paintTheme(theme) {
  root.dataset.theme = theme;
  document.querySelectorAll("[data-theme-switch]").forEach(toggle => {
    toggle.setAttribute("aria-checked", String(theme === "dark"));
  });
}

paintTheme(preference || (systemTheme.matches ? "dark" : "light"));
systemTheme.addEventListener("change", event => {
  if (!preference) paintTheme(event.matches ? "dark" : "light");
});
document.addEventListener("DOMContentLoaded", () => {
  const toggle = document.querySelector("[data-theme-switch]");
  if (!toggle) return;
  paintTheme(root.dataset.theme);
  toggle.addEventListener("click", () => {
    preference = root.dataset.theme === "dark" ? "light" : "dark";
    try {
      localStorage.setItem("varzeshyar-theme", preference);
    } catch {}
    const motionAllowed = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (motionAllowed && document.startViewTransition) {
      document.startViewTransition(() => paintTheme(preference));
    } else {
      paintTheme(preference);
    }
  });
});
