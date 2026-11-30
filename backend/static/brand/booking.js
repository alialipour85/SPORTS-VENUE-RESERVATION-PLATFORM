const hold = document.querySelector("[data-hold-expires]");
if (hold) {
  const initial = performance.now();
  const duration = Number(hold.dataset.holdExpires) - Number(hold.dataset.serverNow);
  const formatter = new Intl.NumberFormat("fa-IR", { minimumIntegerDigits: 2, useGrouping: false });
  const tick = () => {
    const seconds = Math.max(0, Math.ceil(duration - (performance.now() - initial) / 1000));
    hold.textContent = seconds ? formatter.format(Math.floor(seconds / 60)) + ":" + formatter.format(seconds % 60) : "مهلت پایان یافت";
    if (seconds) window.setTimeout(tick, 250);
  };
  tick();
}
