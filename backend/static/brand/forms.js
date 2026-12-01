const dialog = document.querySelector("#action-dialog");
let pending;

document.addEventListener("submit", (event) => {
  const form = event.target;
  if (form.method !== "post") return;
  if (navigator.onLine === false) {
    event.preventDefault();
    form.dataset.offline = "yes";
    return;
  }
  delete form.dataset.offline;
  if (form.dataset.busy) {
    event.preventDefault();
    return;
  }
  if (form.dataset.confirm && form.dataset.confirmed !== "yes") {
    if (dialog?.showModal) {
      event.preventDefault();
      pending = { form, submitter: event.submitter };
      dialog.querySelector("[data-confirm-message]").textContent = form.dataset.confirm;
      dialog.returnValue = "";
      dialog.showModal();
      return;
    }
    if (!window.confirm(form.dataset.confirm)) {
      event.preventDefault();
      return;
    }
  }
  delete form.dataset.confirmed;
  form.dataset.busy = "yes";
  form.setAttribute("aria-busy", "true");
});

dialog?.addEventListener("close", () => {
  if (!pending) return;
  const { form, submitter } = pending;
  pending = null;
  if (dialog.returnValue === "confirm") {
    form.dataset.confirmed = "yes";
    form.requestSubmit(submitter || undefined);
  } else {
    submitter?.focus();
  }
});

window.addEventListener("pageshow", () => {
  document.querySelectorAll("form[data-busy]").forEach(form => {
    delete form.dataset.busy;
    form.removeAttribute("aria-busy");
  });
});
