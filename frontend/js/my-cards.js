/*
  "My cards": their wallet, which card to use for what, what each one brings,
  and the purchases they recorded.
*/

import { addingPicker } from "./card-picker.js";
import { loadCatalog, sayNoCards } from "./data.js";
import { CARD_TYPES, choiceNote, minimumNote } from "./explain.js";
import { picture } from "./face.js";
import { crossSign, kindIcon } from "./icons.js";
import { notify } from "./notice.js";
import { addPurchase, my, onChange, removePurchase, setCard, spentThisMonth, today, USUAL_MONTH } from "./store.js";
import { createWallet } from "./wallet.js";
import { at, cardLink, draw, html, lang, link, listed, longDate, monthName, pct, sar, sarChange, say, spokenSar } from "./words.js";

const $ = (id) => document.getElementById(id);
const sum = (numbers) => numbers.reduce((total, one) => total + one, 0);

let catalog;
let month = USUAL_MONTH;
let year; // see workOut()
let isAdding = false; // the pocket holds the two lists instead of the year

/* A year with these cards, each kind of spending on the card that pays most
   for it: { lines, shares, back, fees, net }, in whole riyals that add up. */
function workOut(cards) {
  const { lines: shared, chosen } = catalog.engine.split(cards, month, my.limit);
  const lines = shared.map((line) => ({ ...line, year: Math.round(line.kept * 12) }));
  const shares = cards.map((card) => {
    const own = lines.filter((line) => line.card?.id === card.id);
    const back = sum(own.map((line) => line.year)), fee = card.fee == null ? null : Math.round(card.fee);
    return { card, lines: own, back, fee, net: back - (fee ?? 0), chosen: chosen[card.id] ?? null };
  }).sort((a, b) => b.net - a.net || a.card.id - b.card.id);
  const back = sum(shares.map((share) => share.back)), fees = sum(shares.map((share) => share.fee ?? 0));
  return { lines, shares, back, fees, net: back - fees };
}

const mine = () => my.cards.map((id) => catalog.byId.get(id)).filter(Boolean);
const bankOf = (card) => catalog.bank[card.bank];
const rateOn = (line) => html`${catalog.kind[line.category]} ${pct(line.rate)}`;

/* ---------- the wallet ---------- */

const wallet = createWallet({
  floor(held) {
    if (held) {
      return html`<a class="button" href="${cardLink(held.card)}">${say("كل تفاصيلها", "All its details")}</a>
        <button class="quiet" type="button" data-put-back>${say("رجّعها للمحفظة", "Put it back")}</button>`;
    }
    return isAdding ? "" : html`<button class="button" type="button" id="add">${say("زد بطاقة", "Add a card")}</button>`;
  },
});

$("wallet").addEventListener("click", (event) => {
  const button = event.target.closest("#add, #done");
  if (!button) return;
  isAdding = button.id === "add";
  drawPocket();
  $("pocket").querySelector("select")?.focus();
});

function drawPocket() {
  if (isAdding) {
    draw($("pocket"), html`<p class="ask">${my.cards.length ? say("وش عندك بعد؟", "What else do you have?") : say("وش عندك من بطاقات؟", "Which cards do you have?")}</p><div id="picker"></div>
      <p class="hint">${say("نحتاج اسم البطاقة بس، مو رقمها.", "Only the card's name, never its number.")}</p>`);
    addingPicker($("picker"), catalog, my.cards,
      my.cards.length > 0 && html`<button class="quiet" type="button" id="done">${say("خلصت", "Done")}</button>`);
  } else {
    draw($("pocket"), html`<div class="slip">
      <div><p class="ask">${year.net < 0 ? say("بطاقاتك تكلفك بالسنة", "Your cards cost you in a year") : say("يبقى لك بالسنة", "You keep in a year")}</p>
        <p class="worth">${sar(Math.abs(year.net))}</p>
        <p>${say("إذا دفعت بكل بطاقة في مكانها.", "If you use each card where it is best.")}</p></div>
      <dl class="sum">
        <div><dt>${say("ترجّع لك", "Paid back")}</dt><dd>${sar(year.back)}</dd></div>
        <div><dt>${say("رسومها", "Fees")}</dt><dd>${sar(year.fees)}</dd></div>
        <div><dt>${say("صرفك بالشهر", "Monthly spend")}</dt><dd>${sar(sum(Object.values(month)))}</dd></div>
      </dl></div>
      <p class="hint">${say("فوق كل بطاقة: وش تجيب لك بالسنة.", "Above each card: what it brings in a year.")}</p>`);
  }
  wallet.redraw();
}

const slip = ({ card, lines, back, fee, net, chosen }) => html`<div class="slip">
  <div><h2>${card.name[at]}</h2>
    <p class="by">${listed([bankOf(card), CARD_TYPES[card.type]])}</p>
    <p class="how">${lines.length ? html`${say("استخدمها في:", "Use it for:")} ${listed(lines.map(rateOn))}.`
      : card.reward === "none" ? say("ما ترجّع كاش ولا نقاط. مناسبة للدفع بس.", "It pays no cashback and no points. It is only for paying.")
        : mine().length > 1 ? say("باقي بطاقاتك ترجّع أكثر منها في كل شي تصرف عليه.", "Your other cards pay more for everything you spend on.")
          : say("ما ترجّع شي على صرفك.", "It pays nothing on your spending.")} ${choiceNote(catalog, chosen)} ${minimumNote(card)}</p></div>
  <dl class="sum">
    <div><dt>${say("ترجّع لك", "Pays back")}</dt><dd>${sar(back)}</dd></div>
    <div><dt>${say("رسومها", "Fee")}</dt><dd>${fee === null ? say("البنك ما نشرها", "Not published") : fee ? sar(fee) : say("بدون رسوم", "No fee")}</dd></div>
    <div class="net"><dt>${say("يبقى لك بالسنة", "You keep a year")}</dt><dd>${sar(net)}</dd></div>
  </dl></div>`;

const entryOf = (share) => ({
  card: share.card,
  bank: bankOf(share.card),
  over: sar(share.net),
  label: listed([share.card.name[at], bankOf(share.card), say(`يبقى لك ${spokenSar(share.net)} بالسنة`, `you keep ${spokenSar(share.net)} a year`)]),
  slip: () => slip(share),
});

/* ---------- under the wallet ---------- */

function drawRoutes() {
  draw($("month-note"), html`${my.month ? say("على صرفك", "On your spending of") : say("على صرف مثال", "On an example of")}
    ${sar(sum(Object.values(month)))} ${say("بالشهر", "a month")}${my.limit !== null && html`${say("، وحدك الائتماني", ", with a credit limit of")} ${sar(my.limit)}`}. <a href="${link("/compare")}">${say("عدّله", "Change it")}</a>`);
  draw($("routes"), year.lines.map((line) => html`<li>${kindIcon(line.category)}
    <div><b>${catalog.kind[line.category]}</b><span class="fine">${line.card
      ? listed([line.card.name[at], pct(line.rate)]) : say("ما فيه بطاقة عندك ترجّع شي هنا", "None of your cards pays here")}</span></div>
    ${line.card ? picture(line.card, bankOf(line.card)) : html`<span></span>`}
    <strong>${sar(line.year)}</strong></li>`));
}

function drawOwned() {
  draw($("owned"), year.shares.map(({ card, net }) => html`<li>${picture(card, bankOf(card))}
    <div><a href="${cardLink(card)}"><b>${card.name[at]}</b></a><span class="fine">${bankOf(card)}</span></div>
    <strong class="${net < 0 ? "loss" : ""}">${sar(net)}</strong>
    <button class="tool" type="button" data-remove="${card.id}" aria-label="${say(`شيل ${card.name[0]}`, `Remove ${card.name[1]}`)}">${crossSign}</button></li>`));
}

$("owned").addEventListener("click", (event) => {
  const button = event.target.closest("[data-remove]");
  if (!button) return;
  const id = Number(button.dataset.remove);
  setCard(id, false);
  notify(say(`شلنا ${catalog.byId.get(id).name[0]}.`, `${catalog.byId.get(id).name[1]} removed.`),
    { label: say("تراجع", "Undo"), run: () => setCard(id, true) });
});

/* ---------- advice ---------- */

const WORTH_SAYING = 50; // riyals a year

/* The card that would add most to these. */
function bestAddition(cards, net) {
  let best = null;
  for (const card of catalog.cards) {
    if (card.reward === "none" || card.fee == null || my.has(card.id)) continue;
    const gain = workOut([...cards, card]).net - net;
    if (!best || gain > best.gain) best = { card, gain };
  }
  return best;
}

/* The cards whose fees cost more than what they add to the others, worst
   first. Taken out one at a time: the next may be worth its fee once the
   first is gone. */
function notWorthTheirFee(cards) {
  const out = [];
  let kept = cards, net = year.net;
  for (;;) {
    let worst = null;
    for (const card of kept) {
      if (!card.fee) continue;
      const without = kept.filter((other) => other !== card);
      const now = workOut(without).net;
      if (now - net >= WORTH_SAYING && (!worst || now > worst.now)) worst = { card, without, now };
    }
    if (!worst) return { out, kept, net };
    out.push(worst.card);
    kept = worst.without;
    net = worst.now;
  }
}

/* From the purchases recorded this month. */
function* aboutThisMonth(cards) {
  const spent = spentThisMonth();
  for (const card of cards) {
    if (!spent[card.id]) continue;
    const soFar = catalog.engine.month(card, spent[card.id], my.limit);
    if (soFar.overLimit) {
      yield { card, text: say("صرفك عليها هذا الشهر عدّى حدك الائتماني، وفوقه ما ترجّع شي حتى لو سددتها. ادفع بغيرها لين يبدأ الشهر الجديد.", "What you spent on it this month is above your credit limit, and it pays nothing beyond that even if you pay it off. Pay with another card until the new month.") };
    }
    if (soFar.belowMinimum) {
      yield { card, text: html`${say("باقي", "Spend another")} ${sar(card.min_month - soFar.total)} ${say("تصرفها بها هذا الشهر عشان ترجّع لك. قبلها ما ترجّع شي.", "on it this month and it pays you back. Below that it pays nothing.")}` };
    }
    for (const line of soFar.lines) {
      if (line.capped && line.rule.purchase_cap == null) {
        yield { card, text: html`${say(`وصلت سقفها في ${catalog.kind[line.category]} هذا الشهر. ادفع بغيرها لين يبدأ الشهر الجديد.`, `It reached its limit for ${catalog.kind[line.category].toLowerCase()} this month. Pay with another card until the new month.`)}` };
      }
    }
  }
}

function drawAdvice() {
  const cards = mine(), { out, kept, net } = notWorthTheirFee(cards), best = bestAddition(kept, net);
  const notes = [...aboutThisMonth(cards)].map(({ card, text }) => ({ cards: [card], text }));
  if (out.length) {
    notes.push({ cards: out, text: html`${out.length === 1
      ? say("فكّر تلغيها. رسومها أعلى من اللي تضيفه لباقي بطاقاتك، وبدونها يزيد اللي يبقى لك", "Think about cancelling it. Its fee is higher than what it adds to your other cards, and without it you keep")
      : say("فكّر تلغيها. رسومها أعلى من اللي تضيفه لباقي بطاقاتك، وبدونها كلها يزيد اللي يبقى لك", "Think about cancelling them. Their fees are higher than what they add to your other cards, and without them you keep")}
      ${sar(net - year.net)} ${say("بالسنة.", "more a year.")} <span class="fine">${say("حسبنا الكاش والنقاط بس، مو صالات المطار أو التأمين.", "We count cashback and points only, not airport lounges or insurance.")}</span>` });
  }
  if (best?.gain >= WORTH_SAYING) {
    notes.push({ cards: [best.card], text: html`${say("لو تضيف بطاقة وحدة بس، هذي أعلى وحدة. تزيدك", "If you add one card, this is the best one. It brings")} ${sar(best.gain)} ${say("بالسنة بعد رسومها.", "more a year, after its fee.")} ${minimumNote(best.card)}`,
      more: html`<p><a class="quiet" href="${cardLink(best.card)}">${say("شوف تفاصيلها", "See its details")}</a></p>` });
  } else if (!out.length) {
    notes.push({ cards: [], text: say("بطاقاتك تكفيك. ما فيه بطاقة ثانية تزيدك شي يستاهل على صرفك.", "Your cards are enough. No other card adds anything worth having on your spending.") });
  }
  draw($("advice"), notes.map(({ cards: about, text, more }) => html`<li>
    ${about.length > 0 && html`<div class="pile">${about.slice(0, 3).map((card) => picture(card, bankOf(card)))}</div>`}
    <div><b>${listed(about.map((card) => card.name[at]))}</b> <p>${text}</p>${more}</div></li>`));
}

/* ---------- history ---------- */

const PAGE = 60; // purchases of one month drawn at once
const nameOf = (purchase) => (purchase.shop ? purchase.shop[at]
  : purchase.is_international ? catalog.kind.international : catalog.kind[purchase.category_code] ?? catalog.kind.other);

const sentenceOf = (purchases) => html`${say("صرفت", "Spent")} ${sar(sum(purchases.map((p) => p.amount_sar)))}${say("، ورجع لك", ", got back")} ${sar(sum(purchases.map((p) => p.returned_sar)), 2)}`;

const row = (purchase) => {
  const card = catalog.byId.get(purchase.card_id);
  return html`<li>${kindIcon(purchase.is_international ? "international" : purchase.category_code)}
    <div><b>${nameOf(purchase)}</b><span class="fine">${listed([longDate(purchase.bought_on), card?.name[at]])}</span></div>
    <div class="money-back"><span>${sar(purchase.amount_sar, 2)}</span>
      <strong class="${purchase.returned_sar < 0 ? "loss" : "gain"}">${sarChange(purchase.returned_sar, 2)}</strong></div>
    <button class="tool" type="button" data-remove="${purchase.id}" aria-label="${say("احذفها من السجل", "Remove it from the history")}">${crossSign}</button></li>`;
};

function drawHistory() {
  const purchases = my.purchases;
  if (!purchases.length) {
    draw($("months"), html`<div><p class="intro">${say("كل ما دفعت، اختر المتجر في صفحة وش أستخدم؟ واضغط دفعت بها. يطلع لك هنا كم صرفت وكم رجع لك كل شهر.", "Each time you pay, choose the shop on the Pay page and press I paid with it. Here you see what you spent and what came back, month by month.")}</p>
      <p class="after"><a class="button" href="${link("/pay")}">${say("سجّل أول عملية", "Record the first one")}</a></p></div>${invitation()}`);
    return;
  }
  const months = groupByMonth(purchases);
  draw($("months"), html`<div>${[...months].map(([name, list], i) => html`<details class="month" ${i === 0 ? html`open` : ""}>
      <summary><b>${monthName(name)}</b> <span class="fine">${sentenceOf(list)}</span></summary>
      <ul class="purchases">${list.slice(0, PAGE).map(row)}</ul>
      ${list.length > PAGE && html`<p class="fine">${say(`و${list.length - PAGE} عملية ثانية، كلها في الملف.`, `And ${list.length - PAGE} more, all of them in the file.`)}</p>`}</details>`)}</div>
    <div>${months.size > 1 && html`<p class="intro">${sentenceOf(purchases)} ${say("من أول ما سجّلت.", "since you started.")}</p>`}
      ${invitation()}<p class="after"><button class="quiet" type="button" id="download">${say("نزّل السجل كله (Excel)", "Download all of it (Excel)")}</button></p></div>`);
}

function groupByMonth(purchases) {
  const months = new Map();
  for (const purchase of purchases) {
    const name = purchase.bought_on.slice(0, 7);
    if (!months.has(name)) months.set(name, []);
    months.get(name).push(purchase);
  }
  return months;
}

/* The browser may drop what it keeps: Safari does after seven days without a visit. */
const invitation = () => !my.signedIn && document.documentElement.dataset.ways && html`<div class="invite">
  <p>${say("سجلك وبطاقاتك محفوظة في هذا المتصفح بس، وممكن يمسحها. ادخل لحسابك وتلقاها على أي جهاز.", "Your history and cards are kept in this browser only, and it may clear them. Sign in and they are there on any device.")}</p>
  <a class="button" href="${link("/account")}" data-sign-in>${say("ادخل لحسابك", "Sign in")}</a></div>`;

$("months").addEventListener("click", (event) => {
  if (event.target.closest("#download")) return download();
  const button = event.target.closest("[data-remove]");
  if (!button) return;
  const purchase = my.purchases.find((one) => one.id === button.dataset.remove);
  removePurchase(purchase.id);
  notify(say(`حذفنا ${nameOf(purchase)}.`, `${nameOf(purchase)} removed.`),
    { label: say("تراجع", "Undo"), run: () => addPurchase(purchase) });
});

/* A CSV file. The mark at the start tells Excel that it is UTF-8, or Arabic
   letters come out broken. */
function download() {
  const cell = (value) => `"${String(value ?? "").replaceAll('"', '""')}"`;
  const head = lang === "ar" ? ["التاريخ", "المتجر", "النوع", "البطاقة", "برا السعودية", "المبلغ", "رجع لك"]
    : ["Date", "Shop", "Kind", "Card", "Abroad", "Amount", "Paid back"];
  const rows = my.purchases.map((p) => [p.bought_on, p.shop?.[at], catalog.kind[p.category_code], catalog.byId.get(p.card_id)?.name[at],
    p.is_international ? say("نعم", "yes") : say("لا", "no"), p.amount_sar, p.returned_sar]);
  const text = "\ufeff" + [head, ...rows].map((cells) => cells.map(cell).join(",")).join("\r\n");
  const file = document.createElement("a");
  file.href = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
  file.download = `bestcard-${today()}.csv`;
  file.click();
  setTimeout(() => URL.revokeObjectURL(file.href), 1000);
}

/* ---------- start ---------- */

let drawn = null; // the cards, the month and the limit on the page
let advising;

function drawAll() {
  const now = JSON.stringify([my.cards, my.month, my.limit]);
  if (now !== drawn) {
    drawn = now;
    const cards = mine();
    month = my.month ?? USUAL_MONTH;
    year = workOut(cards);
    if (!cards.length) isAdding = true;
    wallet.show(year.shares.map(entryOf));
    drawPocket();
    if (cards.length) { drawRoutes(); drawOwned(); }
  }
  drawHistory();
  // It tries every card there is, so the page is shown first.
  clearTimeout(advising);
  if (my.cards.length) advising = setTimeout(drawAdvice, 50);
}

loadCatalog().then((loaded) => {
  catalog = loaded;
  drawAll();
  onChange(drawAll);
  document.fonts.ready.then(() => setTimeout(wallet.open, 420));
  if (location.hash === "#history") $("history").scrollIntoView();
}).catch(() => { sayNoCards($("pocket")); wallet.open(); });
