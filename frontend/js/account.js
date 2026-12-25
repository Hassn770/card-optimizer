/*
  The account: signing in, what is kept in it, taking it all out, and deleting
  it. The page works the same after signing in here or from the header.
*/

import { ApiError, loadCatalog, said } from "./data.js";
import { notify } from "./notice.js";
import { signInForm } from "./sign-in.js";
import { deleteAccount, my, onChange, refresh, signOut, today } from "./store.js";
import { at, count, draw, html, link, say } from "./words.js";

const $ = (id) => document.getElementById(id);
const place = $("account");

function drawAccount(account) {
  const contact = account.email ?? account.phone;
  draw(place, html`<h2>${say("حسابك", "Your account")}</h2>
    <p><bdi dir="ltr" class="contact">${contact}</bdi></p>
    <ul class="kept">
      <li><a href="${link("/my-cards")}">${my.cards.length ? count(my.cards.length, ["بطاقة واحدة", "بطاقتان", "بطاقات", "بطاقة"], ["card", "cards"]) : say("أضف بطاقاتك", "Add your cards")}</a></li>
      <li><a href="${link("/my-cards#history")}">${my.purchases.length ? count(my.purchases.length, ["عملية واحدة", "عمليتان", "عمليات", "عملية"], ["purchase", "purchases"]) : say("لا توجد مشتريات في السجل", "No purchases yet")}</a></li>
    </ul>
    <p class="after"><button class="button" type="button" data-do="out">${say("تسجيل الخروج", "Sign out")}</button>
      <button class="quiet" type="button" data-do="everywhere">${say("تسجيل الخروج من كل الأجهزة", "Sign out everywhere")}</button></p>
    <div class="line-above">
      <h3>${say("بياناتك", "Your data")}</h3>
      <p class="links"><button class="quiet" type="button" data-do="download">${say("تحميل كل بياناتك", "Download all of it")}</button>
        <button class="quiet loss" type="button" data-do="ask">${say("حذف الحساب", "Delete the account")}</button></p>
      <div id="sure" hidden><p>${say("سيُحذف بريدك أو رقمك وبطاقاتك وسجلك كله، ولا يمكننا استرجاعها.", "Your email or number, your cards and your whole history will be deleted, and we cannot bring them back.")}</p>
        <p class="after"><button class="button danger" type="button" data-do="delete">${say("حذف نهائي", "Delete it for good")}</button>
          <button class="quiet" type="button" data-do="keep">${say("لا، أبقِ الحساب", "No, keep it")}</button></p></div>
      <p class="fine"><a href="${link("/privacy")}">${say("ماذا نحفظ عنك ولماذا", "What we keep about you, and why")}</a></p>
    </div>`);
  place.onclick = (event) => {
    const button = event.target.closest("[data-do]");
    if (button) act(button, account);
  };
}

async function act(button, account) {
  const { do: what } = button.dataset;
  if (what === "ask" || what === "keep") {
    $("sure").hidden = what === "keep";
    place.querySelector(what === "ask" ? "[data-do=delete]" : "[data-do=ask]").focus();
    return;
  }
  if (what === "download") return download(account);
  button.disabled = true;
  try {
    if (what === "delete") {
      await deleteAccount();
      notify(say("تم حذف حسابك.", "Your account is deleted."));
    } else {
      await signOut({ everywhere: what === "everywhere" });
      notify(say("تم تسجيل خروجك.", "You are signed out."));
    }
  } catch (error) {
    notify(said(error));
    button.disabled = false;
  }
}

/* With the names of the cards: a number means nothing outside this site. */
async function download(account) {
  const catalog = await loadCatalog().catch(() => null);
  const nameOf = (id) => catalog?.byId.get(id)?.name[at] ?? null;
  const data = {
    email: account.email,
    phone: account.phone,
    cards: my.cards.map((id) => ({ id, name: nameOf(id) })),
    monthly_spending: my.month ?? {},
    purchases: my.purchases.map((purchase) => ({ ...purchase, card: nameOf(purchase.card_id) })),
  };
  const file = document.createElement("a");
  file.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  file.download = `bestcard-${today()}.json`;
  file.click();
  setTimeout(() => URL.revokeObjectURL(file.href), 1000);
}

let isIn = null; // what the page shows

async function show() {
  if (my.signedIn === isIn) return;
  isIn = my.signedIn;
  if (!isIn) {
    draw(place, "");
    if ($("signing-in")) signInForm($("signing-in"), show);
    return;
  }
  try {
    const account = await refresh();
    if (account) drawAccount(account);
  } catch (error) {
    draw(place, html`<p>${said(error instanceof ApiError ? error : null)}</p>
      <button class="button" type="button">${say("حاول مرة أخرى", "Try again")}</button>`);
    place.querySelector("button").addEventListener("click", () => location.reload());
  }
}

show();
onChange(show);
