const form = document.querySelector("[data-password-checks-url]");
if (form) {
  const password = form.elements.namedItem("password1");
  const icons = [...form.querySelectorAll("[data-rule-icon]")];
  const announcement = form.querySelector("[data-rule-announcement]");
  let controller;
  let timer;
  let revision = 0;

  function show(checks) {
    icons.forEach((icon, index) => {
      const passed = checks?.[index];
      icon.textContent = passed === undefined ? "…" : passed ? "✓" : "×";
      icon.parentElement.classList.toggle("is-met", passed === true);
      icon.parentElement.classList.toggle("is-pending", passed === undefined);
    });
    if (checks) {
      const format = new Intl.NumberFormat("fa-IR");
      announcement.textContent = `${format.format(checks.filter(Boolean).length)} از ${format.format(icons.length)} شرط رعایت شده است.`;
    }
  }

  function schedule() {
    clearTimeout(timer);
    controller?.abort();
    const current = ++revision;
    if (!password.value) {
      show(icons.map(() => false));
      return;
    }
    show(null);
    timer = setTimeout(async () => {
      controller = new AbortController();
      const body = new URLSearchParams({ password1: password.value });
      try {
        const response = await fetch(form.dataset.passwordChecksUrl, {
          method: "POST",
          headers: { "X-CSRFToken": form.elements.namedItem("csrfmiddlewaretoken").value },
          body,
          signal: controller.signal,
        });
        if (!response.ok) throw new Error("Password checks unavailable");
        const { checks } = await response.json();
        if (current === revision) show(checks);
      } catch (error) {
        if (current === revision) announcement.textContent = "بررسی زنده در دسترس نیست.";
      }
    }, 180);
  }

  password.addEventListener("input", schedule);
  if (password.value) schedule();
}
