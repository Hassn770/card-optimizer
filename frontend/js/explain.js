/*
  Sentences about what a card pays, used on more than one page.
*/

import { kindIcon } from "./icons.js";
import { at, count, html, listed, pct, sar, say } from "./words.js";

/* ---------- a card's year ---------- */

/* Pages show whole riyals, and what they show has to add up: 1,200 less a fee
   of 288 is 912, not the 913 that rounding the exact result alone would give. */
export function inWhole({ month, fee }) {
  const lines = month.lines.map((line) => ({ ...line, year: Math.round(line.kept * 12) }));
  const back = lines.reduce((sum, line) => sum + line.year, 0);
  const wholeFee = fee === null ? null : Math.round(fee);
  return { lines, back, fee: wholeFee, net: back - (wholeFee ?? 0) };
}

export const CARD_TYPES = {
  credit: say("بطاقة ائتمانية", "credit card"),
  prepaid: say("بطاقة مسبقة الدفع", "prepaid card"),
  mada: say("بطاقة مدى", "mada card"),
};

/* ---------- points ---------- */

/* 0.004 riyals a point: "250 points". */
export function forOneRiyal(program) {
  const exact = 1 / program.value, some = exact < 20 ? Math.round(exact * 10) / 10 : Math.round(exact);
  return program.unit === "mile"
    ? count(some, ["ميل", "ميلين", "أميال", "ميل"], ["mile", "miles"])
    : count(some, ["نقطة", "نقطتين", "نقاط", "نقطة"], ["point", "points"]);
}

export const notCash = (program) => ({
  point: say("نقاط مو كاش", "points, not cash"),
  mile: say("أميال مو كاش", "miles, not cash"),
  riyal: say("رصيد للمسافر بس", "Almosafer credit, not cash"),
})[program.unit];

/* How the points of this card were turned into riyals. */
export function pointsNote(program) {
  if (program.unit === "riyal") {
    return say("هذا رصيد بالريال تستخدمه في المسافر بس، مو كاش.", "This is credit in riyals that you can spend in Almosafer only, not cash.");
  }
  const basis = {
    bank: say("حسب البنك", "as the bank states"),
    partner: say("حسب شركاء البرنامج", "as the programme's partners state"),
    estimate: say("وهذا تقديرنا لأن البنك ما ينشرها", "our estimate, because the bank does not publish it"),
  }[program.basis];
  return say(
    `هذي ${notCash(program)}. حسبنا كل ${forOneRiyal(program)} بريال، ${basis}.`,
    `These are ${notCash(program)}. We count ${forOneRiyal(program)} as one riyal, ${basis}.`);
}

/* ---------- conditions ---------- */

export const minimumNote = (card) => (card.min_month == null ? null : html`${say("الشرط: تصرف بها", "Only if you spend")}
  ${sar(card.min_month)} ${say("على الأقل بالشهر.", "or more a month on it.")}`);

/* What the credit limit does to this month on the card, or null. month comes
   from engine.month(). */
export function limitNote(card, limit, { total, overLimit }) {
  if (overLimit) {
    return html`${card.limit_stops === "local"
      ? say("صرفك داخل السعودية فوق حدك الائتماني، فحسبنا منه", "Your spending in Saudi Arabia is above your credit limit, so we counted only")
      : say("صرفك فوق حدك الائتماني، فحسبنا منه", "Your month is above your credit limit, so we counted only")}
      ${sar(limit)} ${say("بالشهر بس. اللي فوقه ما ترجّع عليه شي.", "of it. The card pays nothing above that.")}`;
  }
  if (card.limit_stops && limit === null) {
    return say("ما ترجّع شي على اللي تصرفه فوق حدك الائتماني بالشهر. اكتب حدك تحت المجموع وينحسب.",
      "It pays nothing on what you spend above your credit limit in a month. Write your limit under the total and it counts.");
  }
  if (card.type === "credit" && !card.limit_stops && limit !== null && total > limit) {
    return say("صرفك فوق حدك الائتماني، وما لقينا في شروطها وش يصير للّي فوقه. حسبناه، بس اسأل البنك قبل تعتمد عليه.",
      "Your month is above your credit limit, and we found nothing in this card's terms about that part. We counted it, but ask the bank before you rely on it.");
  }
  return null;
}

/* How to set a card that lets its owner choose: { dining: 10, travel: 3 }. */
export const choiceNote = (catalog, chosen) => (chosen === null ? null : html`${say("رتّب فئاتها كذا:", "Set its kinds like this:")}
  ${listed(Object.entries(chosen).sort((a, b) => b[1] - a[1]).map(([kind, rate]) => html`${catalog.kind[kind]} ${pct(rate)}`))}.`);

/* ---------- where to use a card ---------- */

const EVERYDAY = ["groceries", "dining", "fuel", "online_shopping", "travel", "food_delivery", "pharmacy",
  "fashion", "telecom", "education", "electronics", "ride_hailing"];
const NORMAL_MONTH = 5000; // decides the rate of a card whose rate depends on the month

/*
  What the card pays on each kind of spending, best first, and where it pays
  nothing: { rows: [{ kinds, shops, rate, cap, purchaseCap, minPurchase, isRest }], nothing: [kinds], abroad }.
  Kinds with the same rate share a row, unless each has a limit of its own.
  Where the owner chooses which kind gets which rate, a row is one of the rates,
  and "chosen" is how many of the kinds get it.
*/
export function usesOf({ engine }, card) {
  const rows = new Map(), nothing = [];
  const limitsOf = (rule) => ({
    cap: engine.capOf(rule, NORMAL_MONTH), purchaseCap: rule.purchase_cap ?? null, minPurchase: rule.min_purchase ?? null,
  });
  for (const kind of EVERYDAY) {
    const rule = engine.ruleFor(card, kind);
    const rate = rule && !engine.isExcluded(card, kind) ? engine.rateOf(rule, NORMAL_MONTH) : 0;
    if (!rate) { nothing.push(kind); continue; }
    if (card.choice?.kinds.includes(rule.category)) continue;
    const limits = limitsOf(rule), isRest = !rule.category;
    const key = isRest ? "rest" : [rate, limits.cap, rule.min_purchase, rule.group ?? (limits.cap === null ? "" : rule.category)].join();
    if (!rows.has(key)) rows.set(key, { kinds: [], shops: [], rate, isRest, ...limits });
    rows.get(key).kinds.push(kind);
  }
  const choices = [...new Set(card.choice?.rates)].map((rate) => ({
    kinds: [], shops: [], rate, isRest: false, ...limitsOf(engine.ruleFor(card, card.choice.kinds[0])),
    chosen: card.choice.rates.filter((one) => one === rate).length,
  }));
  const shops = (card.rules ?? []).filter((rule) => rule.shops).map((rule) => ({
    kinds: [], shops: rule.shops, rate: engine.rateOf(rule, NORMAL_MONTH), isRest: false, ...limitsOf(rule),
  }));
  const abroad = engine.ruleFor(card, "international");
  return {
    rows: [...shops, ...choices, ...rows.values()].sort((a, b) => a.isRest - b.isRest || b.rate - a.rate),
    nothing,
    abroad: abroad ? engine.rateOf(abroad, NORMAL_MONTH) : 0,
  };
}

/* How far a rate goes: until its own limit, or the whole card's. */
export function reach(card, { rate, cap, purchaseCap, minPurchase }) {
  const limit = cap ?? card.cap ?? null;
  const spending = limit === null ? Infinity : Math.round((limit / rate) * 100);
  return listed([
    spending < 20000
      ? html`${say("إلى", "Up to")} ${sar(spending)} ${say("صرف بالشهر، وبعدها ما ترجّع شي", "of spending a month. After that it pays nothing")}`
      : say("بدون سقف", "No limit"),
    minPurchase !== null && html`${say("العمليات من", "purchases of")} ${sar(minPurchase)} ${say("وفوق بس", "or more only")}`,
    purchaseCap !== null && html`${say("أقصى شي", "at most")} ${sar(purchaseCap, 2)} ${say("للعملية", "a purchase")}`,
  ]);
}

export function usesList(catalog, card, { rows }, atMost = Infinity) {
  const isAlone = rows.length === 1 && rows[0].isRest;
  const name = (row) => (isAlone ? say("كل مشترياتك", "Everything you buy") : row.isRest ? catalog.kind.other
    : row.chosen ? count(row.chosen, ["فئة وحدة", "فئتين", "فئات", "فئة"], ["kind", "kinds"]) + say(" تختارها", " that you choose")
      : listed([...row.shops.map((shop) => shop[at]), ...row.kinds.map((code) => catalog.kind[code])]));
  return html`<ul class="uses">${rows.slice(0, atMost).map((row) => html`<li>
    ${kindIcon(row.isRest || row.chosen ? "other" : row.kinds[0] ?? "online_shopping")}
    <span class="rate">${pct(row.rate)}</span>
    <div><b>${name(row)}</b><span class="room">${reach(card, row)}</span></div></li>`)}</ul>`;
}

/* Warnings that belong next to those rows. */
export function useNotes(catalog, card, { nothing, abroad }) {
  const notes = [];
  if (card.choice) {
    notes.push(html`${say("تختار من:", "You choose from:")} ${listed(card.choice.kinds.map((kind) => catalog.kind[kind]))}.`);
  }
  if (nothing.length) {
    notes.push(html`${say("لا تستخدمها في:", "Do not use it for:")} ${listed(nothing.map((kind) => catalog.kind[kind]))}. ${say("ما ترجّع لك فيها شي.", "It pays nothing there.")}`);
  }
  if (card.abroad_fee > abroad) {
    notes.push(html`${say("برا السعودية تاخذ رسوم", "Abroad it charges")} ${pct(card.abroad_fee)} ${say("على كل عملية، وترجّع", "on every purchase and pays back")} ${pct(abroad)}.`);
  }
  if (card.program) notes.push(pointsNote(catalog.program[card.program]));
  notes.push(minimumNote(card));
  return notes.filter(Boolean);
}
