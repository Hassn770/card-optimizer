/*
  What every page has: the header's buttons, the sign-in window, the message at
  the bottom when something was not saved, and the page counter.
*/

import { said } from "./data.js";
import { kindIcon } from "./icons.js";
import { my, onTrouble, refresh } from "./store.js";
import { draw, lang, say } from "./words.js";

const root = document.documentElement;

/* ---------- light and dark ---------- */

const theme = document.getElementById("theme");
theme.addEventListener("click", () => window.setTheme(root.dataset.theme === "dark" ? "light" : "dark"));

/* ---------- language ---------- */

/* The other language's page, with the same choices, and remembered: next time
   the bare address opens in it (see home() in backend/pages.py). */
const other = document.getElementById("language");
other.addEventListener("click", () => {
  other.search = location.search;
  other.hash = location.hash;
  document.cookie = `lang=${lang === "ar" ? "en" : "ar"}; path=/; max-age=31536000; samesite=lax`;
});

/* ---------- signing in ---------- */

/* Any link with data-sign-in opens the window where they are. Without a script
   it leads to the account page, which has the same form. */
document.addEventListener("click", async (event) => {
  const opener = event.target.closest("[data-sign-in]");
  if (!opener || my.signedIn || event.ctrlKey || event.metaKey || event.shiftKey) return;
  event.preventDefault();
  const { openSignIn } = await import("./sign-in.js");
  openSignIn();
});

/* What changed in the account on another device. Not a reason to bother anyone
   when it cannot be fetched: the copy in this browser is shown. */
if (my.signedIn) refresh().catch(() => {});

/* ---------- a change that was not saved in the account ---------- */

let hide;
export function notify(text) {
  const box = document.getElementById("notice");
  box.textContent = text;
  box.classList.add("shown");
  clearTimeout(hide);
  hide = setTimeout(() => box.classList.remove("shown"), 6000);
}
onTrouble((error) => notify(say("ما انحفظ في حسابك. ", "Not saved to your account. ") + said(error)));

/* ---------- drawings the server left a place for ---------- */

for (const place of document.querySelectorAll("[data-kind-icon]")) {
  draw(place, kindIcon(place.dataset.kindIcon));
}

/* ---------- the page counter ---------- */

/* Tells the server "this page was opened" and nothing else: no cookie, no
   name, no address. It adds one to today's number for that page. */
const page = root.dataset.page;
if (page) {
  const body = new Blob([JSON.stringify({ page })], { type: "application/json" });
  navigator.sendBeacon?.("/api/usage", body);
}
