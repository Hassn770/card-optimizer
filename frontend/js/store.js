/*
  What this person told the site: the cards they have, what they usually spend
  in a month, their credit limit, and the purchases they recorded.

  It is kept in this browser. Someone who is signed in has it in their account,
  and the browser holds a copy, so a page opens without waiting for the server:
  a change shows at once and is sent right after. Signing out empties the copy.
  Only the credit limit is never sent to the account: it stays in the browser.

  Reading or writing the browser's storage can fail (private windows, blocked
  by settings, full, edited by hand). Then things are kept for this page only.
*/

import { ask } from "./data.js";

const KEYS = {
  cards: "cardOptimizer.myCards.v1", // the name from the first version; also read by boot.js
  month: "bc.month",
  limit: "bc.limit",
  purchases: "bc.purchases",
  signedIn: "bc.signedIn", // 1, also read by boot.js
  toBring: "bc.toBring", // 1 from signing in until this browser's things reached the account
};

/* The month we assume for someone who has not told us theirs. */
export const USUAL_MONTH = {
  groceries: 2000, dining: 800, fuel: 400, online_shopping: 500, travel: 300, other: 700,
};

export const HIGHEST_LIMIT = 1000000; // riyals, as in backend/schemas.py

/* ---------- the browser's copy ---------- */

const isId = (value) => Number.isInteger(value) && value > 0 && value < 2 ** 31;
const isAmount = (value) => Number.isFinite(value) && value >= 0 && value <= 1000000;
const isPurchase = (p) => p && /^[\da-f]{8}(-[\da-f]{4}){3}-[\da-f]{12}$/i.test(p.id) &&
  /^\d{4}-\d\d-\d\d$/.test(p.bought_on) && typeof p.category_code === "string" &&
  [p.card_id, p.merchant_id].every((id) => (id ?? null) === null || isId(id)) &&
  isAmount(p.amount_sar) && p.amount_sar > 0 && isAmount(Math.abs(p.returned_sar));

/* Everything that is kept goes through one of these, so the pages can trust it
   and the account takes it. The limits are the ones in backend/schemas.py: one
   entry the server refuses would keep all the others out of the account. */
const CLEAN = {
  cards: (value) => (Array.isArray(value)
    ? [...new Set(value.filter(isId))].slice(0, 50) : []),
  month: (value) => {
    if (!value || typeof value !== "object" || Array.isArray(value)) return null;
    const known = Object.entries(value).filter(([, amount]) => isAmount(amount));
    return known.length
      ? Object.fromEntries(known.map(([kind, amount]) => [kind, Math.round(amount * 100) / 100])) : null;
  },
  limit: (value) => (isAmount(value) && value > 0 ? Math.round(value * 100) / 100 || null : null),
  purchases: (value) => (Array.isArray(value) ? value.filter(isPurchase).slice(0, 5000) : []),
};

function read(what) {
  try {
    return CLEAN[what](JSON.parse(localStorage.getItem(KEYS[what])));
  } catch (error) {
    return CLEAN[what](null);
  }
}

function write(what, value) {
  try {
    if (value === null) localStorage.removeItem(KEYS[what]);
    else localStorage.setItem(KEYS[what], JSON.stringify(value));
  } catch (error) {
    // kept in memory for this page
  }
}

function flag(what) {
  try {
    return localStorage.getItem(KEYS[what]) !== null;
  } catch (error) {
    return false;
  }
}

const readAll = () => ({ cards: read("cards"), month: read("month"), limit: read("limit"), purchases: read("purchases") });

/* Safari empties the storage after seven days without a visit. The cookie that
   keeps them signed in stays, and so does this one, which the server sets next
   to it for us to read (see backend/account_api.py). */
const MARK = "__Host-signed-in";
const isMarked = () => document.cookie.split("; ").includes(MARK + "=1");

let state = readAll();
let signedIn = flag("signedIn");
if (!signedIn && isMarked()) { // as right after signing in: nothing here may replace what the account has
  write("signedIn", 1);
  write("toBring", 1);
  signedIn = true;
}

const listeners = new Set();
export const onChange = (listener) => listeners.add(listener);
function tell() {
  document.documentElement.toggleAttribute("data-has-cards", state.cards.length > 0); // see .if-cards in style.css
  listeners.forEach((listener) => listener());
}

function keep(changes) {
  for (const [what, value] of Object.entries(changes)) {
    state = { ...state, [what]: CLEAN[what](value) };
    write(what, state[what]);
  }
  tell();
}

/* Another tab changed something. */
addEventListener("storage", (event) => {
  if (event.key !== null && !Object.values(KEYS).includes(event.key)) return;
  showSignedIn(flag("signedIn"));
  state = readAll();
  tell();
});

function showSignedIn(value) {
  signedIn = value;
  if (value) document.documentElement.dataset.signedIn = ""; // what the header shows
  else delete document.documentElement.dataset.signedIn;
}

/* ---------- what the pages read ---------- */

export const my = {
  get cards() { return state.cards; },
  get month() { return state.month; }, // null until they say
  get limit() { return state.limit; }, // null until they say
  get purchases() { return state.purchases; }, // newest first
  get signedIn() { return signedIn; },
  has: (cardId) => state.cards.includes(cardId),
};

export function today() {
  const now = new Date();
  return [now.getFullYear(), now.getMonth() + 1, now.getDate()]
    .map((part) => String(part).padStart(2, "0")).join("-");
}

/* { cardId: { category: amount } } since the 1st. Some banks count from the
   statement date instead, so near the 1st this is approximate. */
export function spentThisMonth() {
  const month = today().slice(0, 7);
  const spent = {};
  for (const p of state.purchases) {
    if (p.card_id === null || !p.bought_on.startsWith(month)) continue;
    const kind = p.is_international ? "international" : p.category_code;
    spent[p.card_id] ??= {};
    spent[p.card_id][kind] = Math.round(((spent[p.card_id][kind] ?? 0) + p.amount_sar) * 100) / 100;
  }
  return spent;
}

/* ---------- what the pages change ---------- */

let queue = Promise.resolve(); // one after the other: an older list must not arrive last
let changes = 0;
const troubleListeners = new Set();
export const onTrouble = (listener) => troubleListeners.add(listener);

/* request() is called when its turn comes, so it sends what is true by then. */
function send(request) {
  if (!signedIn) return;
  changes += 1;
  queue = queue.then(() => (flag("toBring") ? bring() : request())).catch((error) => {
    if (error.code === "signed_out") forget();
    troubleListeners.forEach((listener) => listener(error));
  });
}

export function setCard(cardId, isMine) {
  keep({ cards: isMine ? [...state.cards, cardId] : state.cards.filter((id) => id !== cardId) });
  send(() => ask("PUT", "/api/me/cards", { card_ids: state.cards }));
}

export function saveMonth(month) {
  keep({ month });
  send(() => ask("PUT", "/api/me/monthly-spending", { monthly_spending: state.month ?? {} }));
}

/* One limit for all their cards: the usual case, and one question instead of
   one for every card. */
export function saveLimit(limit) {
  keep({ limit });
}

/* purchase: { card_id, merchant_id, shop, category_code, is_international,
   amount_sar, returned_sar, bought_on } */
export function addPurchase(purchase) {
  const saved = { id: crypto.randomUUID(), ...purchase };
  keep({ purchases: sorted([saved, ...state.purchases]) });
  const { id, shop, ...body } = saved;
  send(() => ask("PUT", "/api/me/purchases/" + id, body));
  return id;
}

export function removePurchase(id) {
  keep({ purchases: state.purchases.filter((purchase) => purchase.id !== id) });
  send(() => ask("DELETE", "/api/me/purchases/" + id));
}

const sorted = (purchases) =>
  purchases.sort((a, b) => (a.bought_on < b.bought_on ? 1 : a.bought_on > b.bought_on ? -1 : 0));

/* ---------- the account ---------- */

function fromAccount(account) {
  const month = Object.entries(account.monthly_spending).map(([kind, sar]) => [kind, Number(sar)]);
  keep({
    cards: account.card_ids,
    month: month.length ? Object.fromEntries(month) : null,
    purchases: account.purchases.map((purchase) => ({
      ...purchase,
      amount_sar: Number(purchase.amount_sar),
      returned_sar: Number(purchase.returned_sar),
    })),
  });
}

/* On signing in, what this browser had joins what the account has. */
async function bring() {
  const account = await ask("POST", "/api/me/device", {
    card_ids: state.cards,
    monthly_spending: state.month ?? {},
    purchases: state.purchases.map(({ shop, ...purchase }) => purchase),
  });
  write("toBring", null);
  fromAccount(account);
  return account;
}

/* Signed out, here or from another device: what was copied from the account
   does not stay behind. */
function forget() {
  write("signedIn", null);
  write("toBring", null);
  document.cookie = MARK + "=; path=/; secure; max-age=0";
  showSignedIn(false);
  keep({ cards: [], month: null, limit: null, purchases: [] });
}

/* The account as it is now. null when nobody is signed in. */
export async function refresh() {
  await queue;
  if (!signedIn) return null;
  try {
    if (flag("toBring")) return await bring();
    const before = changes;
    const account = await ask("GET", "/api/me");
    if (before === changes) fromAccount(account); // else: they changed something meanwhile
    return account;
  } catch (error) {
    if (error.code !== "signed_out") throw error;
    forget();
    return null;
  }
}

/* If the line drops right after the code was accepted, they are signed in and
   the next page brings their things. */
export async function signIn(challenge, code) {
  await ask("POST", "/api/auth/session", { challenge, code });
  write("signedIn", 1);
  write("toBring", 1);
  showSignedIn(true);
  await refresh().catch(() => {});
  tell();
}

export async function signOut({ everywhere = false } = {}) {
  await queue; // a change made a moment ago still belongs in the account
  try {
    await ask("DELETE", everywhere ? "/api/auth/sessions" : "/api/auth/session");
  } catch (error) {
    if (error.code !== "signed_out") throw error;
  }
  forget();
}

export async function deleteAccount() {
  await queue;
  await ask("DELETE", "/api/me");
  forget();
}
