/*
  The home page: the wallet with the best cards for one kind of spending, where
  to use a card the visitor has, and what points are worth.
*/

import { pickFrom } from "./card-picker.js";
import { startConverter } from "./converter.js";
import { loadCatalog, sayNoCards } from "./data.js";
import { CARD_TYPES, choiceNote, forOneRiyal, inWhole, minimumNote, notCash, useNotes, usesList, usesOf } from "./explain.js";
import { face } from "./face.js";
import { mineButton } from "./mine-button.js";
import { fillLogos, paintSlider } from "./slider.js";
import { my } from "./store.js";
import { createWallet } from "./wallet.js";
import { at, cardLink, draw, html, link, listed, pct, sar, say, spokenSar } from "./words.js";

const $ = (id) => document.getElementById(id);

/* ---------- the wallet ---------- */

const range = $("range");
let kind = "groceries";

const compareLink = () => link(`/compare?${kind}=${range.value}`);

const wallet = createWallet({
  floor: (held) => (held === null
    ? html`<a class="button" id="to-compare" href="${compareLink()}">${say("قارن على كل صرفك", "Compare on all my spending")}</a>`
    : html`<a class="button" href="${cardLink(held.card)}">${say("تفاصيل البطاقة", "Card details")}</a>
        <button class="quiet" type="button" data-put-back>${say("أعدها إلى المحفظة", "Put it back")}</button>`),
});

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

function slip(catalog, result) {
  const { back, fee, net } = inWhole(result);
  return html`<div class="slip">
    <div><h2>${result.card.name[at]}</h2>
      <p class="by">${listed([catalog.bank[result.card.bank], CARD_TYPES[result.card.type]])}</p>
      <p class="how">${howItPays(catalog, result)}</p></div>
    <dl class="sum">
      <div><dt>${say("يرجع لك", "Pays back")}</dt><dd>${sar(back)}</dd></div>
      <div><dt>${say("الرسوم السنوية", "Yearly fee")}</dt><dd>${fee ? sar(fee) : say("بدون رسوم", "No fee")}</dd></div>
      <div class="net"><dt>${say("الصافي لك في السنة", "You keep in a year")}</dt><dd>${sar(net)}</dd></div>
    </dl></div>`;
}

function bestCards(catalog) {
  return catalog.engine.rank(catalog.cards, { [kind]: Number(range.value) })
    .filter((result) => result.fee !== null)
    .slice(0, 5)
    .map((result) => {
      const { net } = inWhole(result), bank = catalog.bank[result.card.bank];
      return {
        card: result.card,
        bank,
        over: sar(net),
        label: listed([result.card.name[at], bank, say(`الصافي لك ${spokenSar(net)} في السنة`, `you keep ${spokenSar(net)} a year`)]),
        slip: () => slip(catalog, result),
      };
    });
}

function paintAmount() {
  paintSlider(range, Number(range.value));
  fillLogos($("kinds"), range);
  draw($("amount"), sar(Number(range.value)));
}

function startWallet(catalog) {
  const deal = () => {
    wallet.show(bestCards(catalog));
    const compare = $("to-compare");
    if (compare) compare.href = compareLink();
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
  // The wallet is closed when the page arrives: let it be seen, then open it.
  document.fonts.ready.then(() => setTimeout(wallet.open, 420));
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
    sayNoCards($("face-front"));
    wallet.open();
  });
}

paintAmount();
start();
