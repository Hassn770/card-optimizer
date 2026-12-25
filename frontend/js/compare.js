/*
  "Compare": a month of spending on a receipt, and every card ranked by what it
  leaves in a year of such months.
*/

import { loadCatalog, sayNoCards } from "./data.js";
import { choiceNote, inWhole, limitNote, minimumNote, notCash, pointsNote } from "./explain.js";
import { picture } from "./face.js";
import { kindIcon } from "./icons.js";
import { mineButton } from "./mine-button.js";
import { paintSlider } from "./slider.js";
import { HIGHEST_LIMIT, my, onChange, saveLimit, saveMonth, USUAL_MONTH } from "./store.js";
import { at, cardLink, draw, html, listed, number, pct, readNumber, sar, say } from "./words.js";

const $ = (id) => document.getElementById(id);
const calm = matchMedia("(prefers-reduced-motion: reduce)");

/* A slider moves over these: small steps where most people are, large ones above. */
const STEPS = [0, 100, 200, 300, 400, 500, 600, 800, 1000, 1200, 1500, 2000, 2500, 3000, 4000, 5000, 7500, 10000];
const MOST = 200000; // a month
const nearest = (amount) => STEPS.reduce(
  (best, step, i) => (Math.abs(step - amount) < Math.abs(STEPS[best] - amount) ? i : best), 0);

const EXAMPLES = {
  single: { groceries: 800, dining: 1200, fuel: 400, online_shopping: 500, travel: 0, other: 600 },
  family: { groceries: 3000, dining: 1200, fuel: 800, online_shopping: 800, travel: 500, other: 2000 },
  flyer: { groceries: 1000, dining: 1500, fuel: 300, online_shopping: 800, travel: 3000, other: 800, international: 2000 },
};

let catalog;
let month = {};
const wants = { type: "", bank: "", reward: "", fee: "" };

/* ---------- the month ---------- */

/* Theirs, or the usual one, with what the address asks for on top:
   /compare?dining=3000 is how the home page brings its choice along. */
function startingMonth() {
  const known = my.month ?? USUAL_MONTH;
  const start = {};
  for (const { code } of catalog.categories) {
    if (known[code] > 0 || code in USUAL_MONTH) start[code] = known[code] ?? 0;
  }
  for (const [code, text] of new URLSearchParams(location.search)) {
    const amount = readNumber(text);
    if (code in catalog.kind && amount !== null) start[code] = Math.min(amount, MOST);
  }
  return start;
}

/* Under the title: whose month this is, and where it is kept. */
function sayWhose() {
  $("whose").textContent = my.month === null
    ? say("هذي أرقام مثال. حرّكها لين تصير مثل صرفك.", "Example amounts. Set them to yours.")
    : my.signedIn ? say("محفوظ في حسابك.", "Saved in your account.") : say("محفوظ في هذا المتصفح.", "Saved in this browser.");
}

let saving = null;
function changed() {
  drawResults();
  clearTimeout(saving);
  saving = setTimeout(save, 700);
}
function save() {
  if (saving === null) return;
  clearTimeout(saving);
  saving = null;
  history.replaceState(null, "", location.pathname); // it is in their month now
  saveMonth(month);
}
addEventListener("pagehide", save);

function drawLines() {
  // In the order the site uses everywhere, "all the rest" last.
  const codes = catalog.categories.map((category) => category.code);
  draw($("lines"), codes.filter((code) => code in month).map((code) => html`<div class="line" data-kind="${code}">
    ${kindIcon(code)}<label for="line-${code}">${catalog.kind[code]}</label>
    <input type="range" id="line-${code}" min="0" max="${STEPS.length - 1}" value="${nearest(month[code])}">
    <input class="value" inputmode="numeric" autocomplete="off" aria-label="${say(`${catalog.kind[code]}، ريال بالشهر`, `${catalog.kind[code]}, riyals a month`)}" value="${number(month[code])}"></div>`));
  for (const line of $("lines").children) paintSlider(line.querySelector("[type=range]"), month[line.dataset.kind]);
  draw($("add-line"), [html`<option value="">${say("زد بند", "Add a line")}</option>`,
    ...codes.filter((code) => !(code in month)).map((code) => html`<option value="${code}">${catalog.kind[code]}</option>`)]);
}

function listenToTheBill() {
  const amountOf = (target) => target.closest(".line").dataset.kind;
  $("lines").addEventListener("input", ({ target }) => {
    const [slider, value] = target.closest(".line").querySelectorAll("input");
    const kind = amountOf(target);
    if (target === slider) {
      month[kind] = STEPS[slider.value];
      value.value = number(month[kind]);
    } else {
      month[kind] = Math.min(readNumber(value.value) ?? 0, MOST);
      slider.value = nearest(month[kind]);
    }
    paintSlider(slider, month[kind]);
    changed();
  });
  $("lines").addEventListener("focusout", ({ target }) => {
    if (target.matches(".value")) target.value = number(month[amountOf(target)]);
  });
  $("add-line").addEventListener("change", ({ target }) => {
    const kind = target.value;
    if (!kind) return;
    month[kind] = 500;
    drawLines();
    changed();
    $("line-" + kind).focus();
  });
  $("examples").addEventListener("click", ({ target }) => {
    const example = EXAMPLES[target.dataset.example];
    if (!example) return;
    month = { ...example };
    drawLines();
    changed();
  });
}

/* ---------- the credit limit ---------- */

const limitField = $("limit");
const showLimit = () => { limitField.value = my.limit === null ? "" : number(my.limit); };

function listenToTheLimit() {
  limitField.addEventListener("input", () => saveLimit(Math.min(readNumber(limitField.value) ?? 0, HIGHEST_LIMIT)));
  limitField.addEventListener("blur", showLimit);
}

/* ---------- which cards ---------- */

const fits = (card) =>
  (!wants.type || (card.type === "credit") === (wants.type === "credit")) &&
  (!wants.bank || card.bank === wants.bank) &&
  (!wants.reward || card.reward === wants.reward) &&
  (!wants.fee || card.fee === 0);

function listenToTheSentence() {
  $("wants").addEventListener("change", ({ target }) => {
    wants[target.dataset.want] = target.value;
    target.previousElementSibling.textContent = target.selectedOptions[0].textContent;
    shown = FIRST_SHOWN;
    drawResults();
  });
}

/* ---------- the ranking ---------- */

const FIRST_SHOWN = 8;
let shown = FIRST_SHOWN;
let open = null; // the id of the card whose sums are open
let rows = new Map(); // card id -> its <li>

const yearlyFee = (fee) => (fee === null ? say("البنك ما نشرها", "Not published")
  : fee ? sar(-fee) : say("بدون رسوم", "No fee"));

function summary({ back, fee }) {
  if (fee === null) return html`${say("ترجّع", "Pays")} ${sar(back)}${say("، ورسومها غير منشورة", ", fee not published")}`;
  if (fee === 0) return html`${say("ترجّع", "Pays")} ${sar(back)}${say("، بدون رسوم", ", no fee")}`;
  return html`${say("ترجّع", "Pays")} ${sar(back)}${say("، رسومها", ", costs")} ${sar(fee)}`;
}

function lineNote(card, line) {
  if (line.excluded) return say("مستثناة من البنك", "left out by the bank");
  if (!line.rate) return say("ما ترجّع شي", "pays nothing");
  const { min_purchase: minimum, purchase_cap: each } = line.rule;
  return listed([
    html`${pct(line.rate)} ${say("من", "of")} ${sar(line.earning)} ${say("بالشهر", "a month")}`,
    line.earning < line.amount && say("والباقي فوق حدك الائتماني", "the rest is above your credit limit"),
    line.capped && each == null && say("وصلت السقف", "limit reached"),
    minimum != null && html`${say("للعمليات من", "on purchases of")} ${sar(minimum)} ${say("وفوق", "or more")}`,
    each != null && html`${say("أقصى شي", "at most")} ${sar(each, 2)} ${say("للعملية", "a purchase")}`,
    line.abroad > 0 && html`${say("بعد رسوم العمليات الدولية", "after the foreign purchase fee of")} ${pct(card.abroad_fee)}`,
  ]);
}

function sums(result) {
  const { card } = result, { lines, back, fee, net } = inWhole(result);
  const program = catalog.program[card.program];
  const notes = [choiceNote(catalog, result.month.chosen), limitNote(card, my.limit, result.month), program && pointsNote(program)];
  return html`<div class="detail"><table><tbody>
    ${lines.map((line) => html`<tr><th scope="row">${catalog.kind[line.category]}<small>${lineNote(card, line)}</small></th><td>${sar(line.year)}</td></tr>`)}
    <tr class="line-above"><th scope="row">${say("ترجّع بالسنة", "Pays back in a year")}</th><td>${sar(back)}</td></tr>
    <tr><th scope="row">${say("الرسوم السنوية", "Yearly fee")}</th><td>${yearlyFee(fee)}</td></tr>
    <tr class="line-above"><th scope="row">${say("يبقى لك بالسنة", "You keep in a year")}</th><td>${sar(net)}</td></tr></tbody></table>
    ${minimumNote(card) && html`<p class="note">${minimumNote(card)}${result.month.belowMinimum ? say(" وصرفك أقل، فما ترجّع شي.", " Your month is below that, so it pays nothing.") : ""}</p>`}
    ${notes.filter(Boolean).map((note) => html`<p class="note">${note}</p>`)}
    <div class="after">${mineButton(card)}<a class="quiet" href="${cardLink(card)}">${say("كل تفاصيلها", "All its details")}</a></div></div>`;
}

function rowHead({ card, whole }, longest) {
  const kept = Math.max(0, Math.min(whole.back, whole.net)), cost = Math.max(0, whole.back - kept);
  const program = catalog.program[card.program];
  return html`${picture(card, catalog.bank[card.bank])}
    <span class="name">${card.name[at]}<span class="bank">${listed([catalog.bank[card.bank], program && notCash(program)])}</span></span>
    <strong class="net ${whole.net < 0 ? "loss" : ""}">${sar(whole.net)}</strong>
    <span class="meter" aria-hidden="true"><i class="keep" style="width:${(kept / longest) * 100}%"></i><i class="cost" style="width:${(cost / longest) * 100}%"></i></span>
    <span class="why">${summary(whole)}</span>`;
}

function newRow(card) {
  const row = document.createElement("li");
  row.className = "rank";
  draw(row, html`<button type="button" aria-expanded="false"></button><div class="more"><div></div></div>`);
  row.querySelector("button").addEventListener("click", () => {
    const before = rows.get(open);
    open = open === card.id ? null : card.id;
    if (before) setOpen(before, false);
    if (open !== null) setOpen(row, true);
  });
  return row;
}

function setOpen(row, isOpen) {
  if (isOpen) draw(row.querySelector(".more > div"), sums(row.result));
  row.getBoundingClientRect(); // so that it grows from closed
  row.classList.toggle("open", isOpen);
  row.firstElementChild.setAttribute("aria-expanded", String(isOpen));
}

function drawResults() {
  const total = Object.values(month).reduce((sum, amount) => sum + amount, 0);
  draw($("total"), sar(total));
  const results = total > 0 ? catalog.engine.rank(catalog.cards, month, my.limit).filter(({ card }) => fits(card)) : [];
  const top = results.slice(0, shown).map((result) => ({ ...result, whole: inWhole(result) }));
  $("show-more").hidden = results.length <= shown;
  drawWinner(top[0]);

  const places = new Map([...rows].map(([id, row]) => [id, row.getBoundingClientRect().top]));
  rows.forEach((row) => row.getAnimations().forEach((animation) => animation.cancel()));
  if (!top.length) {
    rows = new Map();
    draw($("ranking"), html`<li class="none">${total > 0
      ? say("ما فيه بطاقة بهالشروط. وسّع اختيارك فوق.", "No card fits. Widen your choice above.")
      : say("اكتب كم تصرف بالشهر، وترتب البطاقات هنا.", "Write what you spend in a month, and the cards line up here.")}</li>`);
    return;
  }
  const longest = Math.max(1, ...top.map(({ whole }) => Math.max(whole.back, whole.fee ?? 0)));
  const next = new Map();
  top.forEach((result, i) => {
    const row = rows.get(result.card.id) ?? newRow(result.card);
    row.result = result;
    row.classList.toggle("first", i === 0);
    draw(row.firstElementChild, rowHead(result, longest));
    if (open === result.card.id) draw(row.querySelector(".more > div"), sums(result));
    next.set(result.card.id, row);
  });
  if (!next.has(open)) open = null;
  rows = next;
  $("ranking").replaceChildren(...rows.values());
  move(places);
}

/* A card that changed its place slides there; a new one fades in. */
function move(places) {
  if (calm.matches || !places.size) return;
  rows.forEach((row, id) => {
    const was = places.get(id), now = row.getBoundingClientRect().top;
    if (was === undefined) {
      row.animate([{ opacity: 0, transform: "translateY(10px)" }, { opacity: 1, transform: "none" }],
        { duration: 220, easing: "cubic-bezier(.23,1,.32,1)" });
    } else if (Math.abs(was - now) > 1) {
      row.animate([{ transform: `translateY(${was - now}px)` }, { transform: "none" }],
        { duration: 280, easing: "cubic-bezier(.23,1,.32,1)" });
    }
  });
}

/* On a phone the ranking is below the receipt, so the receipt ends with its first. */
function drawWinner(best) {
  draw($("winner"), best && html`${picture(best.card, catalog.bank[best.card.bank])}
    <p>${say("أعلى بطاقة لصرفك", "Best card for your spending")}: ${best.card.name[at]}
      <strong>${sar(best.whole.net)} <small>${say("بالسنة", "a year")}</small></strong></p>`);
  $("winner").hidden = !best;
}

/* ---------- start ---------- */

loadCatalog().then((loaded) => {
  catalog = loaded;
  month = startingMonth();
  drawLines();
  showLimit();
  drawResults();
  sayWhose();
  listenToTheBill();
  listenToTheLimit();
  listenToTheSentence();
  $("show-more").addEventListener("click", () => { shown += 12; drawResults(); });
  // Changed in another tab, or on another device and brought by the account.
  let seen = JSON.stringify(my.month), limit = my.limit;
  onChange(() => {
    sayWhose();
    if (my.limit !== limit) {
      limit = my.limit;
      if (document.activeElement !== limitField) showLimit(); // they may still be typing it
      drawResults();
    }
    const now = JSON.stringify(my.month);
    if (now === seen || saving !== null) return;
    seen = now;
    if (now === JSON.stringify(month)) return;
    month = startingMonth();
    drawLines();
    drawResults();
  });
}).catch(() => sayNoCards($("ranking")));
