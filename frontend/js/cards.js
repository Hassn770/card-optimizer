/*
  All cards: finding one by its name or its bank, and marking the ones they
  have. The cards themselves are already in the page (templates/cards.html).
*/

import { my, onChange, setCard } from "./store.js";
import { count, say } from "./words.js";

const $ = (id) => document.getElementById(id);
const input = $("find"), keys = [...$("banks").children];

/* ---------- finding ---------- */

const plain = (text) => text.toLowerCase()
  .replace(/[\u064b-\u0652\u0640]/g, "") // vowel marks and stretching
  .replace(/[أإآ]/g, "ا").replace(/ة/g, "ه").replace(/ى/g, "ي").replace(/ؤ/g, "و").replace(/ئ/g, "ي")
  .replace(/[٠-٩]/g, (digit) => digit.charCodeAt(0) - 0x660);

/* The banks themselves write "إنفينيت", "إنفينت" and "انفنيت", and people write
   "سيجنتشر" with a ج, a ق or a غ. Without the vowels, and with those three as
   one letter, they are the same. */
const bones = (text) => text.replace(/[اويaeiouy]/g, "").replace(/[غق]/g, "ج");

const groups = [...document.querySelectorAll(".group")].map((node) => ({
  node,
  tiles: [...node.querySelectorAll(".tile")].map((tile) => {
    const text = plain(`${node.dataset.find} ${tile.dataset.find}`);
    return { tile, text, bones: bones(text) };
  }),
}));
const all = groups.flatMap((group) => group.tiles);

/* A test for each tile: as they wrote it, or if that finds nothing, by its bones. */
function wanted() {
  const words = plain(input.value).split(/\s+/).filter(Boolean);
  const asWritten = ({ text }) => words.every((word) => text.includes(word));
  if (all.some(asWritten)) return asWritten;
  const bare = words.map(bones).filter((word) => word.length > 1);
  return (one) => bare.length > 0 && bare.every((word) => one.bones.includes(word));
}

let bank = new URLSearchParams(location.search).get("bank") ?? "";
if (!keys.some((key) => key.dataset.bank === bank)) bank = "";

function show() {
  const isWanted = wanted();
  let found = 0;
  for (const { node, tiles } of groups) {
    let inGroup = 0;
    for (const one of tiles) {
      one.tile.hidden = !isWanted(one);
      inGroup += !one.tile.hidden;
    }
    node.hidden = inGroup === 0 || (bank !== "" && node.id !== bank);
    if (!node.hidden) found += inGroup;
  }
  $("none-found").hidden = found > 0;
  keys.forEach((key) => key.setAttribute("aria-pressed", String(key.dataset.bank === bank)));
}

function choose(code) {
  bank = code;
  const address = new URL(location.href);
  if (bank) address.searchParams.set("bank", bank);
  else address.searchParams.delete("bank");
  history.replaceState(null, "", address);
  show();
}

$("banks").addEventListener("click", (event) => {
  const key = event.target.closest("[data-bank]");
  if (key) choose(key.dataset.bank === bank ? "" : key.dataset.bank);
});

input.addEventListener("input", () => {
  // Someone who writes a name wants it wherever it is.
  if (bank && input.value.trim()) choose("");
  else show();
});

show();

/* ---------- the ones they have ---------- */

const owns = [...document.querySelectorAll("[data-own]")];

function mark() {
  owns.forEach((button) => button.setAttribute("aria-pressed", String(my.has(Number(button.dataset.own)))));
  $("have").hidden = my.cards.length === 0;
  $("have-count").textContent = say("عندك ", "You have ") +
    count(my.cards.length, ["بطاقة وحدة", "بطاقتين", "بطاقات", "بطاقة"], ["card", "cards"]);
}

document.querySelector(".wrap .group").parentElement.addEventListener("click", (event) => {
  const button = event.target.closest("[data-own]");
  if (!button) return;
  const id = Number(button.dataset.own);
  setCard(id, !my.has(id));
});
onChange(mark);
mark();
