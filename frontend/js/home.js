/*
  The home page: the wallet that unrolls the best card of every bank, where
  to use a card the visitor has, and what points are worth.
*/

import { pickFrom } from "./card-picker.js";
import { startConverter } from "./converter.js";
import { loadCatalog, sayNoCards } from "./data.js";
import { choiceNote, forOneRiyal, inWhole, minimumNote, notCash, useNotes, usesList, usesOf } from "./explain.js";
import { face } from "./face.js";
import { mineButton } from "./mine-button.js";
import { paintSlider } from "./slider.js";
import { my } from "./store.js";
import { createUnroll } from "./unroll.js";
import { at, cardLink, draw, html, link, listed, pct, sar, say, spokenSar } from "./words.js";

const $ = (id) => document.getElementById(id);

/* ---------- the wallet ---------- */

const range = $("range");
let kind = "groceries";

const unroll = createUnroll();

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

function backOf(catalog, result) {
  const { back, fee, net } = inWhole(result);
  return html`<h3>${result.card.name[at]}</h3>
    <p>${howItPays(catalog, result)}</p>
    <dl><div><dt>${say("يرجع لك", "Pays back")}</dt><dd>${sar(back)}</dd></div>
      <div><dt>${say("الرسوم", "Fee")}</dt><dd>${fee ? sar(fee) : say("بدون رسوم", "No fee")}</dd></div>
      <div><dt>${say("الصافي لك", "You keep")}</dt><dd>${sar(net)}</dd></div></dl>
    <a class="quiet" href="${cardLink(result.card)}">${say("تفاصيل البطاقة", "Card details")}</a>`;
}

/* The best card of every bank that pays something, the best bank first. */
function bestOfBanks(catalog) {
  const banks = new Set();
  return catalog.engine.rank(catalog.cards, { [kind]: Number(range.value) })
    .filter((result) => {
      if (result.fee === null || inWhole(result).net <= 0 || banks.has(result.card.bank)) return false;
      banks.add(result.card.bank);
      return true;
    })
    .map((result) => {
      const { net } = inWhole(result), bank = catalog.bank[result.card.bank];
      return {
        card: result.card,
        bank,
        over: sar(net),
        label: listed([result.card.name[at], bank, say(`الصافي لك ${spokenSar(net)} في السنة`, `you keep ${spokenSar(net)} a year`)]),
        back: () => backOf(catalog, result),
      };
    });
}

function paintAmount() {
  paintSlider(range, Number(range.value));
  draw($("amount"), sar(Number(range.value)));
}

function startWallet(catalog) {
  const deal = () => {
    unroll.show(bestOfBanks(catalog));
    $("to-compare").href = link(`/compare?${kind}=${range.value}`);
  };
  range.addEventListener("input", () => { paintAmount(); deal(); });
  $("kinds").addEventListener("click", (event) => {
    const button = event.target.closest(".kind");
    if (!button) return;
    kind = button.dataset.kind;
    for (const other of $("kinds").children) other.setAttribute("aria-pressed", String(other === button));
    deal();
  });
  deal();
  document.fonts.ready.then(() => unroll.fall());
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
    startWallet(catalog);
    startMine(catalog);
    startConverter(catalog);
  }).catch(() => {
    sayNoCards($("roll"));
  });
}

paintAmount();
start();
