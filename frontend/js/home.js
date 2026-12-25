/*
  The home page: the story of the cards (story.js) and its numbers, where to use
  a card the visitor has, and what points are worth.
*/

import { pickFrom } from "./card-picker.js";
import { startConverter } from "./converter.js";
import { loadCatalog, sayNoCards } from "./data.js";
import { CARD_TYPES, choiceNote, forOneRiyal, inWhole, minimumNote, notCash, useNotes, usesList, usesOf } from "./explain.js";
import { face } from "./face.js";
import { kindIcon } from "./icons.js";
import { mineButton } from "./mine-button.js";
import { paintSlider } from "./slider.js";
import { my } from "./store.js";
import { createStory } from "./story.js";
import { at, cardLink, draw, html, link, listed, pct, sar, say, spokenSar } from "./words.js";

const $ = (id) => document.getElementById(id);

/* ---------- the story ---------- */

const range = $("range");
let kind = "groceries";

function howItPays(catalog, { card, month }) {
  const [line] = month.lines;
  const name = catalog.kind[kind].toLowerCase();
  if (!line?.rate) return html`${say(`لا ترجع لك شيئاً على ${name}.`, `It pays nothing on ${name}.`)}`;
  const cap = catalog.engine.capOf(line.rule, month.total);
  const program = catalog.program[card.program];
  const what = program ? listed([html`${pct(line.rate)} ${say("على", "on")} ${name}`, notCash(program)])
    : html`${pct(line.rate)} ${say("كاش باك على", "cashback on")} ${name}`;
  return html`${listed([what, cap !== null && html`${say("بحد أقصى", "at most")} ${sar(cap)} ${say("في الشهر", "a month")}`])}.
    ${program && program.unit !== "riyal" && html`${say(`كل ${forOneRiyal(program)} بريال`, `${forOneRiyal(program)} make one riyal`)}${program.basis === "estimate" ? say(" (تقديرنا)", " (our estimate)") : ""}.`}
    ${choiceNote(catalog, month.chosen)} ${minimumNote(card)}`;
}

/* The best card of every bank that pays something, the best bank first. */
function bestOfBanks(catalog, amount) {
  const banks = new Set();
  return catalog.engine.rank(catalog.cards, { [kind]: amount })
    .filter((result) => {
      if (result.fee === null || inWhole(result).net <= 0 || banks.has(result.card.bank)) return false;
      banks.add(result.card.bank);
      return true;
    })
    .map((result) => {
      const { net } = inWhole(result), bank = catalog.bank[result.card.bank];
      return {
        card: result.card, bank, net, result,
        over: sar(net),
        label: listed([result.card.name[at], bank, say(`الصافي لك ${spokenSar(net)} في السنة`, `you keep ${spokenSar(net)} a year`)]),
      };
    });
}

/* Three kinds of spending, the best card of each, and which of those cards to
   take out for each of them. */
function threePurchases(catalog, amount) {
  const kinds = [kind, ...["groceries", "fuel", "online_shopping"].filter((one) => one !== kind)].slice(0, 3);
  const best = kinds.map((one) => catalog.engine.rank(catalog.cards, { [one]: amount })[0].card);
  const { lines } = catalog.engine.split([...new Set(best)], Object.fromEntries(kinds.map((one) => [one, amount])));
  const steps = kinds.map((one) => {
    const line = lines.find((l) => l.category === one), card = line.card ?? best[0];
    return {
      kind: one, card, bank: catalog.bank[card.bank],
      text: html`<b>${card.name[at]}</b> <span>${catalog.bank[card.bank]}</span>
        <span class="gives">${say("يرجع لك", "Pays you back")} ${sar(line.kept)} ${say("في الشهر", "a month")}</span>`,
    };
  });
  const used = [...new Set(steps.map((step) => catalog.byId.get(step.card.id)))];
  const back = lines.reduce((sum, line) => sum + Math.round(line.kept * 12), 0);
  const fees = used.reduce((sum, card) => sum + Math.round(catalog.engine.year(card, {}).fee), 0);
  return { steps, net: back - fees, cards: used.length };
}

/* The sums of one card, counted up as the page is scrolled. */
let figures = { back: 0, fee: 0, net: 0 };

function drawSums(catalog, entry) {
  if (!entry) return;
  const { card } = entry;
  figures = inWhole(entry.result);
  draw($("sums"), html`<h3>${card.name[at]}</h3>
    <p class="by">${listed([entry.bank, CARD_TYPES[card.type]])}</p>
    <p class="how">${howItPays(catalog, entry.result)}</p>
    <dl class="bill">
      <div><dt>${say("يرجع لك في السنة", "Pays back in a year")}</dt><dd id="sum-back"></dd></div>
      <div><dt>${say("نطرح الرسوم السنوية", "Less the yearly fee")}</dt><dd id="sum-fee"></dd></div>
      <div class="net"><dt>${say("الصافي لك", "You keep")}</dt><dd id="sum-net"></dd></div>
    </dl>
    <a class="quiet" href="${cardLink(card)}">${say("تفاصيل البطاقة", "Card details")}</a>`);
}

function countSums(far) {
  const part = (from, to) => Math.min(1, Math.max(0, (far - from) / (to - from)));
  const { back, fee, net } = figures;
  if (!$("sum-back")) return;
  draw($("sum-back"), sar(Math.round(back * part(0, 0.4))));
  draw($("sum-fee"), fee ? sar(-Math.round(fee * part(0.4, 0.65))) : say("بدون رسوم", "No fee"));
  draw($("sum-net"), sar(Math.round(net * part(0.65, 1))));
  [...$("sums").querySelectorAll(".bill div")].forEach((row, i) => row.classList.toggle("on", far > [0, 0.4, 0.65][i]));
}

function paintAmount() {
  paintSlider(range, Number(range.value));
  draw($("amount"), sar(Number(range.value)));
}

function startStory(catalog) {
  const story = createStory({
    read(one, amount) {
      const till = threePurchases(catalog, amount);
      draw($("steps"), html`${till.steps.map((step) => html`<li><span class="kind-place">${kindIcon(step.kind)}</span><span>${catalog.kind[step.kind]}</span></li>`)}`);
      const names = till.steps.map((step) => catalog.kind[step.kind]);
      const kinds = say(names.join(" و"), names.join(" and "));
      draw($("end-says"), html`${say("إذا صرفت", "Spend")} ${sar(amount)} ${say(`في الشهر على كل من ${kinds}، يبقى لك`, `a month on each of ${kinds.toLowerCase()}, and you keep`)}
        <b>${sar(till.net)}</b> ${say(till.cards === 1 ? "في السنة بهذه البطاقة، بعد الرسوم." : "في السنة بهذه البطاقات، بعد الرسوم.", till.cards === 1 ? "a year with this card, after the fee." : "a year with these cards, after the fees.")}`);
      $("to-compare").href = link(`/compare?${one}=${amount}`);
      return { entries: bestOfBanks(catalog, amount), till };
    },
    sums: (entry) => drawSums(catalog, entry),
    counted: countSums,
  });
  const deal = () => story.show(kind, Number(range.value));
  range.addEventListener("input", () => { paintAmount(); deal(); });
  $("kinds").addEventListener("click", (event) => {
    const button = event.target.closest(".kind");
    if (!button) return;
    kind = button.dataset.kind;
    for (const other of $("kinds").children) other.setAttribute("aria-pressed", String(other === button));
    deal();
  });
  deal();
  document.fonts.ready.then(() => story.start());
}

/* ---------- "Have a card?" ---------- */

function startMine(catalog) {
  pickFrom(catalog, $("mine-bank"), $("mine-card"), (card) => {
    const photo = html`<figure>${face(card, catalog.bank[card.bank], { lazy: true })}</figure>`;
    if (card.reward === "none") {
      draw($("mine-result"), html`${photo}<p class="uses"><b>${say("ليس في هذه البطاقة كاش باك ولا نقاط، وهي للدفع فقط.", "This card has no cashback and no points. It is only for paying.")}</b></p>`);
      return;
    }
    const uses = usesOf(catalog, card);
    const notes = useNotes(catalog, card, uses);
    draw($("mine-result"), html`${photo}<div>
      ${usesList(catalog, card, uses, 4)}
      ${notes.length > 0 && html`<div class="not-for">${notes.map((note) => html`<p>${note}</p>`)}</div>`}
      <div class="after">${mineButton(card)}
        <a class="quiet" href="${cardLink(card)}">${say("تفاصيل البطاقة", "Card details")}</a></div></div>`);
  }, { first: catalog.byId.get(my.cards[0]) });
}

/* ---------- start ---------- */

function start() {
  loadCatalog().then((catalog) => {
    startStory(catalog);
    startMine(catalog);
    startConverter(catalog);
  }).catch(() => {
    sayNoCards($("no-cards"));
  });
}

paintAmount();
start();
