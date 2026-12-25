/*
  Two lists, a bank and its cards, to point at one card without leaving the
  page. On the home page, on "which to use" and on "my cards".
*/

import { setCard } from "./store.js";
import { at, draw, html, lang, say } from "./words.js";

/* Fills the two lists and calls onPick(card) now and at every change. first: a
   card to start on. Cards in without are left out. */
export function pickFrom(catalog, bankList, cardList, onPick, { first = null, without = [] } = {}) {
  const cards = catalog.cards.filter((card) => !without.includes(card.id));
  const codes = [...new Set(cards.map((card) => card.bank))]
    .sort((a, b) => catalog.bank[a].localeCompare(catalog.bank[b], lang));

  function fillCards() {
    const ofBank = cards.filter((card) => card.bank === bankList.value);
    draw(cardList, ofBank.map((card) => html`<option value="${card.id}">${card.name[at]}</option>`));
    cardList.value = (ofBank.find((card) => card.id === first?.id) ??
      ofBank.find((card) => card.type === "credit" && card.reward === "cashback") ??
      ofBank.find((card) => card.type === "credit" && card.reward !== "none") ?? ofBank[0]).id;
    picked();
  }
  const picked = () => onPick(catalog.byId.get(Number(cardList.value)));

  draw(bankList, codes.map((code) => html`<option value="${code}">${catalog.bank[code]}</option>`));
  bankList.value = codes.includes(first?.bank) ? first.bank : codes.includes("RAJHI") ? "RAJHI" : codes[0];
  bankList.addEventListener("change", fillCards);
  cardList.addEventListener("change", picked);
  fillCards();
}

/* The two lists with a button that adds the card to theirs. beside: markup to
   put next to that button. */
export function addingPicker(node, catalog, mine, beside = "") {
  let card = null;
  draw(node, html`<div class="pick">
    <span class="select"><select aria-label="${say("البنك", "Bank")}"></select></span>
    <span class="select"><select aria-label="${say("البطاقة", "Card")}"></select></span>
    <button class="button" type="button">${say("إضافة", "Add it")}</button>${beside}</div>`);
  const [banks, cards] = node.querySelectorAll("select");
  pickFrom(catalog, banks, cards, (picked) => { card = picked; }, {
    first: catalog.byId.get(mine.at(-1)) ?? null, // the bank they added from last
    without: mine,
  });
  node.querySelector("button").addEventListener("click", () => setCard(card.id, true));
}
