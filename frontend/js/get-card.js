/*
  "Get a card": three answers, and the credit cards that leave this person most
  in a year. The sums are the compare page's. The month they are made on is one
  of the six below, for people who do not want to write down their own.
*/

import { loadCatalog, sayNoCards } from "./data.js";
import { choiceNote, inWhole, minimumNote, pointsNote } from "./explain.js";
import { picture } from "./face.js";
import { kindIcon } from "./icons.js";
import { fillLogos, paintSlider } from "./slider.js";
import { my, USUAL_MONTH } from "./store.js";
import { at, cardLink, draw, html, link, listed, longDate, pct, sar, say } from "./words.js";

const $ = (id) => document.getElementById(id);

/* Where each hundred riyals go, by what a person spends most on. */
const LIVES = {
  groceries: { groceries: 40, dining: 10, fuel: 10, online_shopping: 10, telecom: 5, pharmacy: 5, other: 20 },
  dining: { dining: 35, food_delivery: 15, groceries: 15, fuel: 10, online_shopping: 10, other: 15 },
  travel: { travel: 35, international: 20, dining: 15, groceries: 10, online_shopping: 5, other: 15 },
  online_shopping: { online_shopping: 45, groceries: 15, dining: 15, fuel: 10, other: 15 },
  fuel: { fuel: 35, groceries: 20, dining: 15, online_shopping: 10, other: 20 },
  mixed: { groceries: 25, dining: 15, fuel: 10, online_shopping: 15, travel: 10, other: 25 },
};
const STEPS = [1000, 1500, 2000, 2500, 3000, 3500, 4000, 5000, 6000, 7000, 8000, 10000, 12000, 15000, 20000];
const SHOWN = 3;

/* The cards to choose from, and what the server knows about asking for each:
   { id: { page, condition, offers: [{ deal, until }] } } (backend/pages.py). */
const choices = JSON.parse($("choices").textContent);

/* ---------- the form ---------- */

const form = $("form"), slider = $("month");

/* The answers are in the address, so that they are still there after a look at
   one of the cards, and a link can bring them: /get-card?for=travel */
function readAddress() {
  const given = new URLSearchParams(location.search);
  for (const name of ["for", "reward", "fee"]) {
    const input = [...form.querySelectorAll(`[name="${name}"]`)].find(({ value }) => value === given.get(name));
    if (input) input.checked = true;
  }
  const place = STEPS.indexOf(Number(given.get("month")));
  if (place >= 0) slider.value = place;
}

function writeAddress(answers) {
  const address = new URL(location.href);
  address.search = new URLSearchParams(Object.entries(answers).filter(([, value]) => value));
  history.replaceState(null, "", address);
}

function readForm() {
  const given = new FormData(form);
  return { for: given.get("for"), month: STEPS[slider.value], reward: given.get("reward"), fee: given.get("fee") };
}

function monthOf(answers) {
  return Object.fromEntries(Object.entries(LIVES[answers.for])
    .map(([kind, share]) => [kind, Math.round((answers.month * share) / 100)]));
}

/* ---------- the cards ---------- */

function bestCards(catalog, answers, month) {
  const cards = catalog.cards.filter(({ id, reward, fee }) => id in choices &&
    (!answers.reward || reward === answers.reward) && (!answers.fee || fee === 0));
  return catalog.engine.rank(cards, month)
    .map((result) => ({ ...result, whole: inWhole(result) }))
    .filter(({ whole }) => whole.net > 0)
    .slice(0, SHOWN);
}

/* What it pays back on, the most money first. Kinds that one rule covers, or
   that share a limit, are one line, and "everything else" ends that line. */
function pays(catalog, { card, month }) {
  const { engine, kind } = catalog, rows = new Map();
  for (const line of month.lines) {
    if (line.kept <= 0) continue;
    const key = [line.rate, line.rule.group ?? line.rule.category].join();
    if (!rows.has(key)) rows.set(key, { ...line, kinds: [], kept: 0 });
    rows.get(key).kinds.push(line.category);
    rows.get(key).kept += line.kept;
  }
  const most = [...rows.values()].sort((a, b) => b.kept - a.kept).slice(0, 4);
  const named = (kinds) => [...kinds].sort((a, b) => (a === "other") - (b === "other"));
  return html`<ul class="uses">${most.map(({ kinds, rate, rule }) => {
    const cap = engine.capOf(rule, month.total);
    return html`<li>${kindIcon(kinds[0])}<span class="rate">${pct(rate)}</span><div><b>${listed(named(kinds).map((code) => kind[code]))}</b>
      <span class="room">${listed([
        cap !== null && html`${say("بحد أقصى", "Up to")} ${sar(cap)} ${say("في الشهر", "a month")}`,
        rule.purchase_cap != null && html`${say("بحد أقصى", "Up to")} ${sar(rule.purchase_cap, 2)} ${say("للعملية", "a purchase")}`,
        rule.min_purchase != null && html`${say("للعمليات من", "On purchases of")} ${sar(rule.min_purchase)} ${say("فأكثر", "or more")}`,
      ])}</span></div></li>`;
  })}</ul>`;
}

function notes(catalog, { card, month }) {
  const program = catalog.program[card.program];
  const cap = catalog.engine.cardCapOf(card, month.total);
  const abroad = month.lines.some(({ category }) => category === "international") && card.abroad_fee;
  return [
    choiceNote(catalog, month.chosen),
    minimumNote(card),
    choices[card.id].condition?.[at],
    cap !== null && html`${say("مجموع ما يرجع لك لا يزيد عن", "In all, it pays back up to")} ${sar(cap)} ${say("في الشهر.", "a month.")}`,
    abroad > 0 && html`${say("رسوم الشراء من خارج السعودية", "Buying from abroad costs")} ${pct(abroad)}${say("، وخصمناها من الحساب.", ", which we have taken off.")}`,
    card.limit_stops && say("لا ترجع لك شيئاً على الصرف فوق الحد الائتماني.", "It pays nothing on spending above the credit limit."),
    program && pointsNote(program),
  ].filter(Boolean);
}

function offers(card) {
  const running = choices[card.id].offers ?? [];
  return running.map(({ deal, until }) => html`<p class="now"><b>${say("عرض حالي:", "On offer now:")}</b> ${deal[at]}${say("،", ",")}
    ${say("حتى", "until")} ${longDate(until)}. <a href="${link("/offers#cards")}">${say("شروط العرض", "Its terms")}</a></p>`);
}

function pick(catalog, result, isFirst) {
  const { card, whole } = result, said = notes(catalog, result);
  return html`<li class="pick-card ${isFirst ? "first" : ""}">
    <div class="pick-head">${picture(card, catalog.bank[card.bank])}
      <div><h3><a href="${cardLink(card)}">${card.name[at]}</a></h3>
        <p class="bank">${listed([catalog.bank[card.bank], card.reward === "points" ? say("نقاط أو أميال", "points or miles") : say("كاش باك", "cashback")])}</p></div>
      <p class="net"><strong>${sar(whole.net)}</strong> ${say("في السنة", "a year")}
        <span><small>${say("يرجع لك", "Pays back")} ${sar(whole.back)}</small>
          <small>${whole.fee ? html`${say("الرسوم السنوية", "Yearly fee")} ${sar(whole.fee)}` : say("بدون رسوم سنوية", "No yearly fee")}</small></span></p></div>
    ${pays(catalog, result)}
    ${said.length > 0 && html`<ul class="notes">${said.map((note) => html`<li>${note}</li>`)}</ul>`}
    ${offers(card)}
    <div class="after"><a class="button" href="${choices[card.id].page}" target="_blank" rel="noopener">${say("قدّم من موقع البنك", "Apply on the bank's site")}</a>
      <a class="quiet" href="${cardLink(card)}">${say("تفاصيل البطاقة", "Card details")}</a></div></li>`;
}

/* The compare page starts from their own month or the usual one, so what is
   not in this month has to be told to it as zero. */
function compareLink(month) {
  const none = Object.fromEntries(Object.keys({ ...USUAL_MONTH, ...my.month }).map((kind) => [kind, 0]));
  return link("/compare?" + new URLSearchParams({ ...none, ...month }));
}

function show(catalog) {
  const answers = readForm(), month = monthOf(answers);
  const best = bestCards(catalog, answers, month);
  draw($("picks"), best.length
    ? best.map((result, i) => pick(catalog, result, i === 0))
    : html`<li class="none">${say("لا توجد بطاقة ترجع لك أكثر من رسومها بهذه الإجابات. غيّر إجابة من إجاباتك.", "With these answers, no card pays back more than its fee. Change one of them.")}</li>`);
  draw($("assumed"), html`${say("حسبنا صرفك في الشهر هكذا:", "We counted your month as:")}
    ${listed(Object.entries(month).map(([kind, amount]) => html`${catalog.kind[kind]} ${sar(amount)}`))}.
    <a href="${compareLink(month)}">${say("غيّر المبالغ وقارن كل البطاقات", "Change the amounts and compare every card")}</a>`);
  draw($("winner"), best.length > 0 && html`${picture(best[0].card, catalog.bank[best[0].card.bank])}
    <p>${say("الأنسب لك:", "Your best match:")} <a href="#picks-title">${best[0].card.name[at]}</a>
      <strong>${sar(best[0].whole.net)} <small>${say("في السنة", "a year")}</small></strong></p>`);
}

/* ---------- start ---------- */

function paintAmount() {
  const amount = STEPS[slider.value];
  paintSlider(slider, amount);
  fillLogos(form, slider);
  draw($("amount"), sar(amount));
}

readAddress();
paintAmount();
form.addEventListener("submit", (event) => event.preventDefault());
loadCatalog().then((catalog) => {
  show(catalog);
  form.addEventListener("input", () => {
    paintAmount();
    show(catalog);
    writeAddress(readForm());
  });
}).catch(() => sayNoCards($("picks")));
