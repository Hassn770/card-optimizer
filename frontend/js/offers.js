/*
  The offers: finding one by the shop, the card or the bank, copying a code,
  and opening the coupon a link points to. The offers themselves are already in
  the page (templates/offers.html).
*/

import { loadCatalog } from "./data.js";
import { notify } from "./notice.js";
import { searchable, wanted } from "./search.js";
import { my, onChange } from "./store.js";
import { say } from "./words.js";

const $ = (id) => document.getElementById(id);
const input = $("find"), keys = [...$("banks").children];

/* ---------- finding ---------- */

/* An offer on a card is of one bank. A shop can have offers of several, each in
   its own row on the coupon and in the terms inside it. */
const all = [...document.querySelectorAll("[data-find]")].map((node) => ({
  node, rows: [...node.querySelectorAll("[data-bank]")], ...searchable(node.dataset.find),
}));
const parts = [...document.querySelectorAll("[data-part]")];

let bank = new URLSearchParams(location.search).get("bank") ?? ""; // "": all, "mine": the banks of their cards
if (!keys.some((key) => key.dataset.bank === bank) || (bank === "mine" && !my.cards.length)) bank = "";
let mine = new Set();

const isChosen = ({ dataset }) => !bank || (bank === "mine" ? mine.has(dataset.bank) : dataset.bank === bank);

function show() {
  const isWanted = wanted(input.value, all);
  let found = 0;
  for (const one of all) {
    for (const row of one.rows) row.hidden = !isChosen(row);
    one.node.hidden = !isWanted(one) || !(one.rows.length ? one.rows : [one.node]).some(isChosen);
    found += !one.node.hidden;
  }
  for (const part of parts) part.hidden = !part.querySelector("[data-find]:not([hidden])");
  for (const to of $("jump").children) to.hidden = $(to.hash.slice(1)).hidden;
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
input.addEventListener("input", show);

/* Which banks are theirs. The key for them shows only when they have a card. */
async function findMine() {
  if (!my.cards.length) {
    if (bank === "mine") choose("");
    return;
  }
  const { byId } = await loadCatalog();
  mine = new Set(my.cards.map((id) => byId.get(id)?.bank));
  if (bank === "mine") show();
}

onChange(() => findMine().catch(() => {}));
findMine().catch(() => {}); // the other keys still work
show();

/* ---------- a code ---------- */

document.addEventListener("click", async (event) => {
  const code = event.target.closest("[data-code]")?.dataset.code;
  if (!code) return;
  try {
    await navigator.clipboard.writeText(code);
    notify(say(`تم نسخ الكود ${code}`, `Copied the code ${code}`));
  } catch (error) {
    notify(say(`لم نتمكن من النسخ. الكود: ${code}`, `We could not copy it. The code: ${code}`));
  }
});

/* ---------- a link to one coupon: /offers#costa-coffee ---------- */

function openLinked() {
  const coupon = $(location.hash.slice(1));
  if (coupon?.matches("details")) coupon.open = true;
}
addEventListener("hashchange", openLinked);
openLinked();
