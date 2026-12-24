/*
  Offers, for whoever runs the site. The password is kept in this tab only
  (sessionStorage) and sent in a header; the server checks it against the
  ADMIN_PASSWORD environment variable. A new offer starts as "pending_review"
  and people see it only after it is approved here.
*/

import { draw, html } from "./words.js";

const $ = (id) => document.getElementById(id);
const KEY = "cardOptimizer.admin";
const STATUS = { pending_review: "قيد المراجعة", approved: "معتمد", rejected: "مرفوض" };
let password = sessionStorage.getItem(KEY) ?? "";
let banks = [];

async function ask(path, data) {
  const isAdmin = path.startsWith("admin/");
  let response;
  try {
    response = await fetch("/api/" + path, {
      method: data ? "POST" : "GET",
      headers: { ...(isAdmin && { "X-Admin-Password": password }), ...(data && { "Content-Type": "application/json" }) },
      body: data && JSON.stringify(data),
    });
  } catch (error) {
    throw new Error("ما فيه اتصال بالخادم.");
  }
  const answer = await response.json().catch(() => null);
  if (response.ok) return answer;
  throw new Error(typeof answer?.detail === "string" ? answer.detail : "صار خطأ. تأكد من الخانات وجرّب مرة ثانية.");
}

/* ---------- the form ---------- */

const options = (items, chosen) => items.map(({ id, name }) => html`<option value="${id}" ${id === chosen ? html`selected` : ""}>${name}</option>`);

function drawCards() {
  const bank = banks.find(({ id }) => id === Number($("bank").value));
  draw($("cards"), (bank?.cards ?? []).map((card) => html`<label class="check"><input type="checkbox" value="${card.id}"> ${card.name_ar}</label>`));
}
$("bank").addEventListener("change", drawCards);

async function findMerchant(name, chosen) {
  const found = await ask("merchants/search?limit=5&q=" + encodeURIComponent(name)).catch(() => []);
  draw($("merchant"), options(found.map((one) => ({ id: one.id, name: `${one.name_ar} (${one.name_en})` })), chosen));
}
let typing;
$("merchant-search").addEventListener("input", ({ target }) => {
  clearTimeout(typing);
  if (target.value.trim()) typing = setTimeout(findMerchant, 250, target.value.trim());
});

function fill(offer) {
  const values = {
    title: offer.title_ar, percent: offer.discount_percent, max: offer.max_discount_sar, min: offer.min_spend_sar,
    start: offer.start_date, end: offer.end_date, code: offer.promo_code,
  };
  for (const [id, value] of Object.entries(values)) $(id).value = value ?? "";
  $("stacks").checked = offer.stacks_with_cashback === true;
  for (const box of $("cards").querySelectorAll("input")) box.checked = offer.suggested_card_ids.includes(Number(box.value));
  if (offer.merchant_name) {
    $("merchant-search").value = offer.merchant_name;
    findMerchant(offer.merchant_name, offer.suggested_merchant_id);
  }
}

$("extract").addEventListener("click", async () => {
  const place = $("extracted");
  place.textContent = "نقرأ النص...";
  try {
    const offers = await ask("admin/offers/extract", { bank_id: Number($("bank").value), text: $("text").value });
    draw(place, offers.length ? offers.map((offer, i) => html`<div class="found"><b>${offer.title_ar || "عرض بدون عنوان"}</b>
      ${offer.unclear.map((one) => html`<p class="error">${one.field}: ${one.reason}</p>`)}
      <button type="button" class="second" data-offer="${i}">املأ النموذج بهذا العرض</button></div>`) : "ما لقينا عرض في النص.");
    place.onclick = ({ target }) => target.dataset.offer && fill(offers[target.dataset.offer]);
  } catch (error) {
    place.textContent = error.message;
  }
});

$("offer").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("offer-error").textContent = "";
  const text = (id) => $(id).value.trim() || null;
  try {
    await ask("admin/offers", {
      bank_id: Number($("bank").value),
      merchant_id: Number($("merchant").value),
      card_ids: [...$("cards").querySelectorAll("input:checked")].map((box) => Number(box.value)),
      title_ar: text("title"),
      discount_percent: text("percent"),
      max_discount_sar: text("max"),
      min_spend_sar: text("min"),
      start_date: text("start"),
      end_date: text("end"),
      promo_code: text("code"),
      stacks_with_cashback: $("stacks").checked,
      source_url: text("source"),
    });
    $("offer").reset();
    drawCards();
    await drawOffers();
  } catch (error) {
    $("offer-error").textContent = error.message;
  }
});

/* ---------- the lists ---------- */

async function drawOffers() {
  const offers = await ask("admin/offers");
  draw($("offers"), offers.map((offer) => html`<li><b>${offer.title_ar}</b>
    <p>${offer.bank_name_ar}، ${offer.merchant_name_ar}. ${STATUS[offer.status]}.
      خصم ${Number(offer.discount_percent)}% من ${offer.start_date} إلى ${offer.end_date}</p>
    <p><a href="${offer.source_url}" target="_blank" rel="noopener noreferrer"><bdi>${offer.source_url}</bdi></a></p>
    ${offer.status !== "approved" && html`<button type="button" data-id="${offer.id}" data-status="approved">اعتمد</button>`}
    ${offer.status !== "rejected" && html`<button type="button" class="second" data-id="${offer.id}" data-status="rejected">ارفض</button>`}</li>`));
}
$("offers").addEventListener("click", async ({ target }) => {
  const { id, status } = target.dataset;
  if (!status) return;
  target.disabled = true;
  try {
    await ask(`admin/offers/${id}/status`, { status });
    await drawOffers();
  } catch (error) {
    target.disabled = false;
    target.textContent = error.message;
  }
});

async function drawStale() {
  const cards = await ask("admin/stale-cards");
  draw($("stale"), cards.length ? cards.map((card) => html`<li><a href="/card/${card.id}">${card.name_ar}</a>،
    ${card.bank_name_ar}، آخر مراجعة ${card.oldest_verified_at}</li>`) : html`<li>كل البطاقات محدّثة.</li>`);
}

async function drawUsage() {
  const totals = {};
  for (const { event, count } of await ask("admin/usage")) totals[event] = (totals[event] ?? 0) + count;
  const name = (event) => ({ recommendation: "توصيات", correction: "تصحيحات تصنيف" })[event] ?? event.replace("view:", "زيارات صفحة ");
  draw($("usage"), html`<tr><th>الحدث</th><th>المجموع</th></tr>
    ${Object.keys(totals).sort().map((event) => html`<tr><td>${name(event)}</td><td>${totals[event]}</td></tr>`)}`);
}

/* ---------- entering ---------- */

async function enter() {
  await drawOffers(); // fails on a wrong password
  sessionStorage.setItem(KEY, password);
  $("login").hidden = true;
  $("inside").hidden = false;
  banks = (await ask("banks")).filter((bank) => bank.cards.length > 0);
  draw($("bank"), options(banks.map((bank) => ({ id: bank.id, name: bank.name_ar }))));
  drawCards();
  await Promise.all([drawStale(), drawUsage()]);
}

$("login").addEventListener("submit", async (event) => {
  event.preventDefault();
  password = $("password").value;
  $("login-error").textContent = "";
  try {
    await enter();
  } catch (error) {
    sessionStorage.removeItem(KEY);
    $("login-error").textContent = error.message;
  }
});

if (password) enter().catch(() => sessionStorage.removeItem(KEY));
