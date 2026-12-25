/*
  "Which to use": a shop or a kind of shop goes into the card terminal, and the
  answer is one of their own cards. The server works it out, because it also
  knows the offers, the shops with a rate of their own and what each bank
  leaves out (POST /api/recommendations).
*/

import { addingPicker } from "./card-picker.js";
import { ask, loadCatalog, said, sayNoCards } from "./data.js";
import { picture } from "./face.js";
import { checkSign, plusSign } from "./icons.js";
import { addPurchase, my, onChange, removePurchase, spentThisMonth, today, USUAL_MONTH } from "./store.js";
import { at, cardLink, draw, html, link, longDate, number, readNumber, sar, say, spokenSar } from "./words.js";

const $ = (id) => document.getElementById(id);
const TYPICAL = 100; // the amount until they write one
const MOST = 1000000;

let catalog;
let shop = null; // from the search
let kind = null; // or from the keys
const abroad = $("abroad");

const amount = () => {
  const typed = readNumber($("paid").value);
  return typed > 0 ? Math.min(Math.round(typed * 100) / 100, MOST) : null;
};

/* ---------- the shop ---------- */

const input = $("shop"), list = $("shops"), note = $("shop-note");
let found = [], active = -1, waiting, search = 0;

function drawShops() {
  list.hidden = found.length === 0;
  input.setAttribute("aria-expanded", String(found.length > 0));
  draw(list, found.map((one, i) => html`<li role="option" id="shop-${i}" aria-selected="${String(i === active)}" data-place="${i}">
    <b>${[one.name_ar, one.name_en][at]}</b> <span lang="${say("en", "ar")}">${[one.name_ar, one.name_en][1 - at]}</span></li>`));
  if (active >= 0) input.setAttribute("aria-activedescendant", "shop-" + active);
  else input.removeAttribute("aria-activedescendant");
}

function closeShops() {
  clearTimeout(waiting);
  search += 1; // an answer still on its way is not wanted any more
  found = [];
  active = -1;
  drawShops();
}

function choose(one) {
  shop = one;
  kind = null;
  input.value = [one.name_ar, one.name_en][at];
  note.textContent = "";
  closeShops();
  drawKeys();
  answer();
}

input.addEventListener("input", () => {
  closeShops();
  note.textContent = "";
  if (shop) { // the answer was for the name that stood here
    shop = null;
    answer();
  }
  const text = input.value.trim();
  if (text.length < 2) return;
  const mine = search;
  waiting = setTimeout(async () => {
    let shops;
    try {
      shops = await ask("GET", "/api/merchants/search?q=" + encodeURIComponent(text.slice(0, 100)));
    } catch (error) {
      if (mine === search) note.textContent = said(error);
      return;
    }
    if (mine !== search) return; // they typed on
    found = shops;
    drawShops();
    if (!shops.length) note.textContent = say("هذا المتجر ليس في قائمتنا. اختر نوعه من الأزرار.", "This shop is not in our list. Choose its kind below.");
  }, 250);
});

input.addEventListener("keydown", (event) => {
  if (event.key === "Escape") closeShops();
  if (event.key === "Enter") {
    event.preventDefault();
    if (found.length) choose(found[Math.max(0, active)]);
  }
  const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
  if (!step || !found.length) return;
  event.preventDefault();
  active = (active + step + found.length) % found.length;
  drawShops();
});
// Before the field loses its focus, which would close the list first.
list.addEventListener("pointerdown", (event) => event.preventDefault());
list.addEventListener("click", (event) => {
  const row = event.target.closest("[data-place]");
  if (row) choose(found[row.dataset.place]);
});
input.addEventListener("blur", closeShops);

/* ---------- the keys, the amount, abroad ---------- */

function drawKeys() {
  for (const key of $("keys").children) key.setAttribute("aria-pressed", String(key.dataset.kind === kind));
}

$("keys").addEventListener("click", (event) => {
  const key = event.target.closest(".key");
  if (!key) return;
  kind = key.dataset.kind;
  shop = null;
  input.value = "";
  note.textContent = "";
  drawKeys();
  answer();
});
let typing;
$("paid").addEventListener("input", () => {
  clearTimeout(typing);
  typing = setTimeout(answer, 350);
});
$("paid").addEventListener("blur", () => { $("paid").value = amount() === null ? "" : number(amount(), 2); });
abroad.addEventListener("change", answer);

/* ---------- the answer ---------- */

const place = $("answer");
let asked = 0;

const own = () => my.cards.map((id) => catalog.byId.get(id)).filter(Boolean);

/* How to set the cards that let them choose, as "My cards" tells them to. */
const chosenRates = () => catalog.engine.split(own(), my.month ?? USUAL_MONTH, my.limit).chosen;

async function answer() {
  if (!catalog || !my.cards.length) return;
  if (!shop && !kind && !abroad.checked) return drawIdle();
  const mine = ++asked;
  const purchase = { amount: amount(), shop, kind, isAbroad: abroad.checked };
  place.classList.add("wait");
  try {
    const result = await ask("POST", "/api/recommendations", {
      merchant_id: shop?.id ?? null,
      category_code: kind,
      amount_sar: purchase.amount ?? TYPICAL,
      card_ids: own().map((card) => card.id),
      is_international: purchase.isAbroad,
      spent_this_month: spentThisMonth(),
      credit_limit_sar: my.limit,
      chosen_rates: chosenRates(),
    });
    if (mine === asked) drawAnswer(result, purchase);
  } catch (error) {
    if (mine !== asked) return;
    draw(place, html`<div class="lost"><p>${said(error)}</p>
      <button class="button" type="button">${say("حاول مرة أخرى", "Try again")}</button></div>`);
    place.querySelector("button").addEventListener("click", answer);
  } finally {
    if (mine === asked) place.classList.remove("wait");
  }
}

function drawIdle() {
  asked += 1;
  lights(false);
  draw(place, html`<p class="idle">${say("اكتب اسم المتجر أو اختر نوعه، وتظهر لك أفضل بطاقة لديك.", "Enter the shop or choose its kind to see which of your cards to pay with.")}</p>`);
}

/* The four lights of a terminal go on when it has read a card. */
function lights(isOn) {
  $("terminal").classList.toggle("read", isOn);
}

const returned = (result) => Number(result.amount_returned_sar);

/* "at Danube", "for groceries", "abroad" */
function whereOf({ shop: chosen, kind: code, isAbroad }) {
  if (chosen) return say(`في ${chosen.name_ar}`, `at ${chosen.name_en}`);
  if (isAbroad) return say("خارج السعودية", "abroad");
  const name = catalog.kind[code];
  return say("ل" + name.replace(/^ال/, "ل"), "for " + name.toLowerCase()); // المطاعم -> للمطاعم
}

function returnLine(value, given) {
  const of = given === null ? html`${say("من كل", "of every")} ${sar(TYPICAL)}` : html`${say("من", "of")} ${sar(given, 2)}`;
  if (value < 0) return html`${say("تدفع بها زيادة", "It costs you an extra")} ${sar(-value, 2)}. ${say("رسوم العمليات الدولية أعلى مما ترجعه لك.", "Its foreign purchase fee is higher than what it pays back.")}`;
  return html`${say("ترجع لك", "paid back")} ${of}`;
}

const offerOf = (result) => result.offer_title && html`<p class="offer"><b lang="ar">${result.offer_title}</b>
  ${result.promo_code && html`<br>${say("كود الخصم:", "Code:")} <bdi class="promo">${result.promo_code}</bdi>`}
  ${result.offer_end_date && html`<br>${say("ينتهي في", "Ends on")} ${longDate(result.offer_end_date)}`}</p>`;

const more = (result) => html`<p>${[result.reason, result.reason_en][at]}.</p>
  ${[result.conditions, result.conditions_en][at].map((text) => html`<p class="fine">${text}.</p>`)}${offerOf(result)}`;

function drawAnswer(data, purchase) {
  const [best, ...others] = data.results.map((result) => ({ ...result, card: catalog.byId.get(result.card_id) }));
  const nothing = returned(best) <= 0 && others.length > 0;
  const title = nothing
    ? say("بطاقاتك لا ترجع لك شيئاً هنا", "None of your cards pays back here")
    : others.length ? say(`أفضل بطاقة لديك ${whereOf(purchase)}`, `Your best card ${whereOf(purchase)}`)
      : say("بطاقتك", "Your card");
  $("spoken").textContent = `${title}: ${best.card.name[at]}. ${spokenSar(returned(best))}.`;
  draw(place, html`<article class="best">
      ${picture(best.card, catalog.bank[best.card.bank], { small: false })}
      <div class="about"><p class="fine">${title}</p>
        <h2><a href="${cardLink(best.card)}">${best.card.name[at]}</a></h2>
        <p class="bank">${catalog.bank[best.card.bank]}</p></div>
      <div class="pays">${returned(best) >= 0 && html`<p class="worth">${sar(returned(best), 2)}</p>`}
        <p>${returnLine(returned(best), purchase.amount)}</p>
        ${more(best)}<div class="after" data-paid="0"></div></div></article>
    ${others.length > 0 && html`<h3>${say("بطاقاتك الأخرى", "Your other cards")}</h3>
      <ol class="ranking">${others.map((result, i) => html`<li class="rank other">${picture(result.card, catalog.bank[result.card.bank])}
        <span class="name"><a href="${cardLink(result.card)}">${result.card.name[at]}</a><span class="bank">${catalog.bank[result.card.bank]}</span></span>
        <strong class="net ${returned(result) < 0 ? "loss" : ""}">${sar(returned(result), 2)}</strong>
        <div class="because">${more(result)}<div class="links" data-paid="${i + 1}"></div></div></li>`)}</ol>`}
    ${data.is_estimated && data.merchant && html`<details class="guess"><summary>${say(
      `نوع ${data.merchant.name_ar} في موقعنا: ${catalog.kind[data.merchant.category_code]}، وهذا تقديرنا. هل يظهر نوع آخر في كشف حسابك؟`,
      `We count ${data.merchant.name_en} as ${catalog.kind[data.merchant.category_code].toLowerCase()}, which is our estimate. Does your statement show another kind?`)}</summary></details>`}`);
  for (const spot of place.querySelectorAll("[data-paid]")) {
    drawPaid(spot, [best, ...others][spot.dataset.paid], purchase, data);
  }
  place.querySelector(".guess")?.addEventListener("toggle", (event) => drawCorrection(event.target, data.merchant), { once: true });
  lights(true);
}

/* ---------- "I paid with it" ---------- */

function drawPaid(spot, result, purchase, data) {
  draw(spot, html`<button class="${spot.dataset.paid === "0" ? "button" : "quiet"}" type="button">${say("دفعت بها", "I paid with it")}</button>
    <span class="fine" role="status"></span>`);
  spot.querySelector("button").addEventListener("click", () => {
    if (purchase.amount === null) {
      spot.querySelector(".fine").textContent = say("اكتب المبلغ أولاً.", "Enter the amount first.");
      $("paid").focus();
      return;
    }
    const id = addPurchase({
      card_id: result.card.id,
      merchant_id: data.merchant?.id ?? null,
      shop: data.merchant && [data.merchant.name_ar, data.merchant.name_en],
      category_code: data.merchant?.category_code ?? purchase.kind ?? "other",
      is_international: purchase.isAbroad,
      amount_sar: purchase.amount,
      returned_sar: returned(result),
      bought_on: today(),
    });
    draw(spot, html`<span class="mine-yes">${checkSign} ${say("تم التسجيل", "Recorded")}</span>
      <a class="quiet" href="${link("/my-cards#history")}">${say("سجل مشترياتك", "Your purchases")}</a>
      <button class="quiet" type="button">${say("تراجع", "Undo")}</button>`);
    const undo = spot.querySelector("button");
    undo.focus({ preventScroll: true });
    undo.addEventListener("click", () => { removePurchase(id); drawPaid(spot, result, purchase, data); });
  });
}

/* ---------- a shop we put in the wrong kind ---------- */

const DEVICE = "cardOptimizer.deviceId.v1"; // a random name, so one browser counts once
function deviceId() {
  let id = null;
  try {
    id = localStorage.getItem(DEVICE);
    if (!id) localStorage.setItem(DEVICE, id = crypto.randomUUID());
  } catch (error) {
    // the storage is blocked: this vote counts on its own
  }
  return id ?? crypto.randomUUID();
}

function drawCorrection(details, merchant) {
  const form = document.createElement("form");
  draw(form, html`<label for="right-kind">${say("ما النوع في كشف حسابك؟", "Which kind does your statement show?")}</label>
    <div class="pick"><span class="select"><select id="right-kind">${catalog.categories.map(({ code }) => html`<option value="${code}" ${code === merchant.category_code ? html`selected` : ""}>${catalog.kind[code]}</option>`)}</select></span>
    <button class="button" type="submit">${say("إرسال", "Send")}</button></div><p class="fine" role="status"></p>`);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = form.querySelector("button"), status = form.querySelector(".fine");
    button.disabled = true;
    try {
      await ask("POST", `/api/merchants/${merchant.id}/corrections`, { category_code: form.querySelector("select").value, device_id: deviceId() });
      status.textContent = say("وصلنا تصحيحك، شكراً لك. سنراجعه قبل تغيير نوع المتجر.", "We got it, thank you. We check it before we change the shop's kind.");
    } catch (error) {
      status.textContent = said(error);
      button.disabled = false;
    }
  });
  details.append(form);
}

/* ---------- their cards ---------- */

function drawOwn() {
  const section = $("own"), mine = own();
  section.hidden = false;
  if (!mine.length) {
    asked += 1;
    lights(false);
    draw(place, "");
    draw(section, html`<h2 id="own-title">${say("ما البطاقات التي لديك؟", "Which cards do you have?")}</h2>
      <p>${say("أضف بطاقاتك لتعرف أي بطاقة تستخدم في كل متجر. نحتاج اسم البطاقة فقط، وليس رقمها.", "Add your cards to see which one to use in each shop. We need only the card's name, never its number.")}</p>
      <div class="adding"></div>`);
    addingPicker(section.querySelector(".adding"), catalog, []);
    return;
  }
  draw(section, html`<h3 id="own-title">${say("بطاقاتك", "Your cards")}</h3>
    <div class="small-deck">${mine.map((card) => html`<a href="${cardLink(card)}" aria-label="${card.name[at]}">${picture(card, catalog.bank[card.bank])}</a>`)}<button class="add-tile" type="button" aria-expanded="false" aria-label="${say("أضف بطاقة", "Add a card")}">${plusSign}</button></div>
    <div class="adding" hidden></div>
    <p class="fine"><a href="${link("/my-cards")}">${say("تعديل بطاقاتك", "Change your cards")}</a></p>`);
  section.querySelector(".add-tile").addEventListener("click", (event) => {
    const adding = section.querySelector(".adding");
    adding.hidden = !adding.hidden;
    event.currentTarget.setAttribute("aria-expanded", String(!adding.hidden));
    if (!adding.hidden) { addingPicker(adding, catalog, mine.map((card) => card.id)); adding.querySelector("select").focus(); }
  });
}

/* ---------- start ---------- */

loadCatalog().then((loaded) => {
  catalog = loaded;
  const whatCounts = () => JSON.stringify([my.cards, my.limit]);
  let before = whatCounts();
  drawOwn();
  if (my.cards.length) answer();
  onChange(() => {
    if (whatCounts() === before) return; // only a purchase or the month
    before = whatCounts();
    drawOwn();
    answer();
  });
}).catch(() => sayNoCards(place));
