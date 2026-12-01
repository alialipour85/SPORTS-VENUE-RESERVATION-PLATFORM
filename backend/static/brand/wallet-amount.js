const ones = ["", "یک", "دو", "سه", "چهار", "پنج", "شش", "هفت", "هشت", "نه"];
const teens = ["ده", "یازده", "دوازده", "سیزده", "چهارده", "پانزده", "شانزده", "هفده", "هجده", "نوزده"];
const tens = ["", "", "بیست", "سی", "چهل", "پنجاه", "شصت", "هفتاد", "هشتاد", "نود"];
const hundreds = ["", "صد", "دویست", "سیصد", "چهارصد", "پانصد", "ششصد", "هفتصد", "هشتصد", "نهصد"];

function persianWords(number) {
  if (!number) return "صفر";
  const chunks = [];
  for (const scale of ["", " هزار", " میلیون"]) {
    const group = number % 1000;
    if (group) {
      const rest = group % 100;
      const words = [hundreds[Math.floor(group / 100)]];
      if (rest >= 10 && rest < 20) words.push(teens[rest - 10]);
      else words.push(tens[Math.floor(rest / 10)], ones[rest % 10]);
      chunks.unshift(words.filter(Boolean).join(" و ") + scale);
    }
    number = Math.floor(number / 1000);
  }
  return chunks.join(" و ");
}

const input = document.querySelector("[data-wallet-amount]");
const output = document.querySelector("[data-amount-words]");
const arabicDigits = "٠١٢٣٤٥٦٧٨٩";
const persianDigits = "۰۱۲۳۴۵۶۷۸۹";
const max = Number(input.dataset.maxAmount);
const format = new Intl.NumberFormat("fa-IR");

function updateAmount() {
  const raw = input.value.trim().replace(/[۰-۹٠-٩]/g, digit =>
    String(persianDigits.includes(digit) ? persianDigits.indexOf(digit) : arabicDigits.indexOf(digit))
  ).replaceAll("٬", ",");
  const valid = /^(?:\d+|\d{1,3}(?:,\d{3})+)$/.test(raw);
  const amount = valid ? Number(raw.replaceAll(",", "")) : NaN;
  let message = "";
  if (raw && !valid) message = "مبلغ را به‌شکل عدد صحیح وارد کن.";
  else if (valid && amount > max) message = `سقف هر شارژ ${format.format(max)} تومان است.`;
  else if (valid) message = `${persianWords(amount)} تومان`;
  output.textContent = message;
  output.classList.toggle("amount-entered", valid && amount <= max);
  document.querySelectorAll("[data-quick-amount]").forEach(button => {
    button.setAttribute("aria-pressed", String(valid && Number(button.dataset.quickAmount) === amount));
  });
}

input.addEventListener("input", updateAmount);
document.querySelectorAll("[data-quick-amount]").forEach(button => {
  button.addEventListener("click", () => {
    input.value = format.format(Number(button.dataset.quickAmount));
    updateAmount();
    input.focus();
  });
});
updateAmount();
