/*
  The home page: the wallet with the best cards for one kind of spending, where
  to use a card the visitor has, and what points are worth.
*/

import { startConverter } from "./converter.js";
import { loadCatalog } from "./data.js";
import { CARD_TYPES, forOneRiyal, inWhole, minimumNote, notCash, useNotes, usesList, usesOf } from "./explain.js";
import { face } from "./face.js";
import { mineButton } from "./mine-button.js";
import { paintSlider } from "./slider.js";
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
    ? html`<a class="button" id="to-compare" href="${compareLink()}">${say("احسبها على صرفك كله", "Work it out on all my spending")}</a>
        <p>${say("الرقم هو اللي يبقى لك بالسنة بعد رسومها.", "What you keep in a year after the card's fee.")}<span> ${say("اضغط أي بطاقة تشوف حسبتها.", "Tap a card to see its sums.")}</span></p>`
    : html`<a class="button" href="${cardLink(held.card)}">${say("كل تفاصيلها", "All its details")}</a>
        <button class="quiet" type="button" data-put-back>${say("رجّعها للمحفظة", "Put it back")}</button>`),
});

function howItPays(catalog, { card, month }) {
  const [line] = month.lines;
  const name = catalog.kind[kind];
  if (!line?.rate) return html`${say(`ما ترجّع شي على ${name}.`, `Pays nothing on ${name}.`)}`;
  const cap = catalog.engine.capOf(line.rule, month.total);
  const program = catalog.program[card.program];
  const what = program ? listed([html`${pct(line.rate)} ${say("على", "on")} ${name}`, notCash(program)])
    : html`${pct(line.rate)} ${say("كاش باك على", "cashback on")} ${name}`;
  return html`${listed([what, cap !== null && html`${say("وأقصى شي", "at most")} ${sar(cap)} ${say("بالشهر", "a month")}`])}.
    ${program && program.unit !== "riyal" && html`${say(`كل ${forOneRiyal(program)} بريال`, `${forOneRiyal(program)} make one riyal`)}${program.basis === "estimate" ? say(" (تقديرنا)", " (our estimate)") : ""}.`}
    ${minimumNote(card)}`;
}

function slip(catalog, result) {
  const { back, fee, net } = inWhole(result);
  return html`<div class="slip">
    <div><h2>${result.card.name[at]}</h2>
      <p class="by">${listed([catalog.bank[result.card.bank], CARD_TYPES[result.card.type]])}</p>
      <p class="how">${howItPays(catalog, result)}</p></div>
    <dl class="sum">
      <div><dt>${say("ترجّع لك بالسنة", "Pays back in a year")}</dt><dd>${sar(back)}</dd></div>
      <div><dt>${say("رسومها السنوية", "Yearly fee")}</dt><dd>${fee ? sar(fee) : say("بدون رسوم", "No fee")}</dd></div>
      <div class="net"><dt>${say("يبقى لك", "You keep")}</dt><dd>${sar(net)}</dd></div>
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
        label: listed([result.card.name[at], bank, say(`يبقى لك ${spokenSar(net)} بالسنة`, `you keep ${spokenSar(net)} a year`)]),
        slip: () => slip(catalog, result),
      };
    });
}

function paintAmount() {
  paintSlider(range, Number(range.value));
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

/* ---------- "Got a card?" ---------- */

function startMine(catalog) {
  const banks = $("mine-bank"), cards = $("mine-card");
  const ofBank = (bank) => catalog.cards.filter((card) => card.bank === bank);
  const first = catalog.byId.get(my.cards[0]);

  function paintCards() {
    const list = ofBank(banks.value);
    draw(cards, list.map((card) => html`<option value="${card.id}">${card.name[at]}</option>`));
    cards.value = (list.find((card) => card.id === first?.id) ??
      list.find((card) => card.type === "credit" && card.reward === "cashback") ??
      list.find((card) => card.type === "credit" && card.reward !== "none") ?? list[0]).id;
    paint();
  }

  function paint() {
    const card = catalog.byId.get(Number(cards.value));
    const photo = html`<figure>${face(card, catalog.bank[card.bank], { lazy: true })}</figure>`;
    if (card.reward === "none") {
      draw($("mine-result"), html`${photo}<p class="uses"><b>${say("هذي البطاقة ما ترجّع كاش ولا نقاط. مناسبة للدفع بس.", "This card pays no cashback and no points. It is only for paying.")}</b></p>`);
      return;
    }
    const uses = usesOf(catalog, card);
    const notes = useNotes(catalog, card, uses);
    draw($("mine-result"), html`${photo}<div>
      ${usesList(catalog, card, uses, 4)}
      ${notes.length > 0 && html`<div class="not-for">${notes.map((note) => html`<p>${note}</p>`)}</div>`}
      <div class="after">${mineButton(card)}
        <a class="quiet" href="${cardLink(card)}">${say("كل تفاصيلها", "All its details")}</a></div></div>`);
  }

  const sorted = catalog.banks.map((bank) => bank.code)
    .sort((a, b) => catalog.bank[a].localeCompare(catalog.bank[b], document.documentElement.lang));
  draw(banks, sorted.map((code) => html`<option value="${code}">${catalog.bank[code]}</option>`));
  banks.value = first?.bank ?? "RAJHI";
  banks.addEventListener("change", paintCards);
  cards.addEventListener("change", paint);
  paintCards();
}

/* ---------- start ---------- */

function start() {
  loadCatalog().then((catalog) => {
    startWallet(catalog);
    startMine(catalog);
    startConverter(catalog);
  }).catch(() => {
    draw($("face-front"), html`<div class="controls trouble"><p class="ask">${say("ما قدرنا نحمّل البطاقات. تأكد من النت.", "We could not load the cards. Check your connection.")}</p>
      <button class="button" type="button" id="again">${say("جرّب مرة ثانية", "Try again")}</button></div>`);
    $("again").addEventListener("click", () => location.reload());
    wallet.open();
  });
}

paintAmount();
start();
