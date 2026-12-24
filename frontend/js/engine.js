/*
  What a month of spending pays back, worked out in the browser.

  The same rules as backend/recommend.py and backend/savings.py. They are
  written twice because 152 cards have to be ranked again at every step of a
  slider, which a trip to the server cannot do. tests/test_engine_parity.py
  runs both on the real cards and fails if they ever disagree, so a change in
  one has to be made in the other.

  Cards come from /api/catalog (see backend/catalog.py). A "mix" is a month of
  spending: { groceries: 2000, fuel: 400 }.
*/

// JavaScript numbers are not exact: 0.29 * 100 is 28.999999999999996. The tiny
// nudge keeps such a number from losing a halala when it is rounded.
const NUDGE = 1e-6;
const roundDown = (riyals) => Math.floor(riyals * 100 + NUDGE) / 100;
const roundUp = (riyals) => Math.ceil(riyals * 100 - NUDGE) / 100;
const round = (riyals) => Math.round(riyals * 100) / 100;

export function createEngine(catalog) {
  const widerThan = {};
  catalog.categories.forEach((category) => { widerThan[category.code] = category.wider; });

  /* The card's rule for a category, for a wider one, or for everything.
     amount: a purchase below a rule's minimum does not get that rule. */
  function ruleFor(card, category, amount = null) {
    const wanted = [];
    for (let code = category; code; code = widerThan[code]) wanted.push(code);
    wanted.push(undefined); // the rule for every category has no category
    for (const code of wanted) {
      for (const rule of card.rules ?? []) {
        if (rule.shops || rule.category !== code) continue;
        if (amount === null || rule.min_purchase == null || amount >= rule.min_purchase) return rule;
      }
    }
    return null;
  }

  /* The rate and the caps can depend on how much goes on the card in a month. */
  function rateOf(rule, monthTotal) {
    if (!rule.tiers) return rule.rate;
    let rate = 0;
    for (const [from, tierRate] of rule.tiers) if (monthTotal >= from) rate = tierRate;
    return rate;
  }

  function capOf(rule, monthTotal) {
    let cap = rule.cap ?? null;
    for (const [from, , tierCap] of rule.tiers ?? []) {
      if (monthTotal >= from && tierCap != null) cap = tierCap;
    }
    return cap;
  }

  function cardCapOf(card, monthTotal) {
    let cap = card.cap ?? null;
    for (const [from, tierCap] of card.cap_tiers ?? []) if (monthTotal >= from) cap = tierCap;
    return cap;
  }

  const capKey = (rule) => (rule.group ? "group " + rule.group : "rule " + rule.category);
  const isExcluded = (card, category) => (card.excluded ?? []).includes(category);

  /* What each cap has already paid out, from what was spent so far. */
  function earnedSoFar(card, spent, monthTotal) {
    const earned = {};
    for (const [category, amount] of Object.entries(spent)) {
      if (isExcluded(card, category)) continue;
      const rule = ruleFor(card, category);
      // Capped per purchase: how many purchases there were is not known.
      if (!rule || rule.purchase_cap != null) continue;
      const key = capKey(rule);
      earned[key] = (earned[key] ?? 0) + amount * rateOf(rule, monthTotal) / 100;
    }
    for (const rule of card.rules ?? []) {
      const key = capKey(rule);
      const cap = capOf(rule, monthTotal);
      if (!rule.shops && key in earned && cap !== null) earned[key] = Math.min(earned[key], cap);
    }
    return earned;
  }

  /* One category of the month on one card, after what is already on it. */
  function line(card, category, amount, spent, monthTotal) {
    const rule = ruleFor(card, category, amount);
    const excluded = isExcluded(card, category);
    const rate = rule && !excluded ? rateOf(rule, monthTotal) : 0;

    const earned = earnedSoFar(card, spent, monthTotal);
    const cardCap = cardCapOf(card, monthTotal);
    let left = Infinity;
    const ruleCap = rule ? capOf(rule, monthTotal) : null;
    if (ruleCap !== null) left = Math.max(0, ruleCap - (earned[capKey(rule)] ?? 0));
    if (cardCap !== null) {
      const all = Object.values(earned).reduce((sum, value) => sum + value, 0);
      left = Math.min(left, Math.max(0, cardCap - Math.min(all, cardCap)));
    }

    let full = amount * rate / 100;
    if (rule?.purchase_cap != null) full = Math.min(full, rule.purchase_cap);
    full = roundDown(full);
    const back = roundDown(Math.max(0, Math.min(full, left)));
    const abroad = category === "international" ? roundUp(amount * (card.abroad_fee ?? 0) / 100) : 0;
    return {
      category, amount, rate, back, abroad, excluded, rule,
      kept: back - abroad,
      capped: full > back + 0.004, // the cap cut it
    };
  }

  /* Largest first, then by name: whichever category is counted first uses a
     shared cap first, so the order has to be fixed. */
  function inOrder(mix) {
    return Object.entries(mix)
      .filter(([, amount]) => amount > 0)
      .sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1));
  }

  const totalOf = (spending) => spending.reduce((sum, [, amount]) => sum + amount, 0);
  const missesMinimum = (card, total) => card.min_month != null && total < card.min_month;

  /* A month with this one card paying for everything. Below the card's minimum
     it returns nothing, but the bank still takes its fee on purchases abroad. */
  function month(card, mix) {
    const spending = inOrder(mix);
    const total = totalOf(spending);
    const belowMinimum = missesMinimum(card, total);
    const spent = {};
    const lines = spending.map(([category, amount]) => {
      const result = line(card, category, amount, spent, total);
      spent[category] = amount;
      return belowMinimum ? { ...result, back: 0, kept: -result.abroad, capped: false } : result;
    });
    return { back: round(lines.reduce((sum, l) => sum + l.kept, 0)), lines, total, belowMinimum };
  }

  /* Twelve such months, less the card's fee. An unknown fee is not taken off:
     check card.fee before calling such a card the best. */
  function year(card, mix) {
    const oneMonth = month(card, mix);
    const back = round(oneMonth.back * 12);
    return { card, month: oneMonth, back, fee: card.fee ?? null, net: round(back - (card.fee ?? 0)) };
  }

  /* Cards by what they leave in a year, best first. A card with an unknown fee
     cannot be called the best, so those come last. */
  function rank(cards, mix) {
    return cards
      .filter((card) => card.reward !== "none")
      .map((card) => year(card, mix))
      .sort((a, b) => (a.fee === null) - (b.fee === null) || b.net - a.net ||
        a.fee - b.fee || a.card.id - b.card.id);
  }

  function splitOnce(cards, spending) {
    const spentOn = new Map(cards.map((card) => [card.id, {}]));
    const lines = spending.map(([category, amount]) => {
      let best = null;
      for (const card of cards) {
        const spent = spentOn.get(card.id);
        const monthSoFar = Object.values(spent).reduce((sum, value) => sum + value, 0) + amount;
        const result = line(card, category, amount, spent, monthSoFar);
        const kept = round(result.kept);
        if (kept > 0 && (!best || kept > best.kept)) best = { ...result, card, kept };
      }
      if (best) spentOn.get(best.card.id)[category] = amount;
      return best ?? { category, amount, card: null, kept: 0 };
    });
    return { lines, spentOn };
  }

  /* The same month shared between the cards a person has: each category on the
     card that pays most for it. A card that would miss its minimum spend pays
     nothing, so it is left out and the month is shared again. */
  function split(cards, mix) {
    const spending = inOrder(mix);
    let usable = cards.filter((card) => card.reward !== "none").sort((a, b) => a.id - b.id);
    for (;;) {
      const { lines, spentOn } = splitOnce(usable, spending);
      const returned = (card) => round(lines.reduce(
        (sum, l) => sum + (l.card === card ? l.kept : 0), 0));
      const short = usable.filter((card) => {
        const total = Object.values(spentOn.get(card.id)).reduce((sum, value) => sum + value, 0);
        return total > 0 && missesMinimum(card, total);
      });
      if (short.length === 0) {
        return { lines, back: round(lines.reduce((sum, l) => sum + l.kept, 0)) };
      }
      const out = short.reduce((a, b) => (returned(b) < returned(a) ? b : a));
      usable = usable.filter((card) => card !== out);
    }
  }

  return { ruleFor, rateOf, capOf, cardCapOf, isExcluded, month, year, rank, split };
}
