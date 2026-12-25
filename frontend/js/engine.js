/*
  What a month of spending pays back, worked out in the browser.

  The same rules as backend/recommend.py and backend/savings.py. They are
  written twice because 152 cards have to be ranked again at every step of a
  slider, which a trip to the server cannot do. tests/test_engine_parity.py
  runs both on the real cards and fails if they ever disagree, so a change in
  one has to be made in the other.

  Cards come from /api/catalog (see backend/catalog.py). A "mix" is a month of
  spending: { groceries: 2000, fuel: 400 }. "limit" is the credit limit, null
  when it is not known: many cards pay nothing on what goes above it in a month.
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

  /* Whether this kind of spending earns nothing above the credit limit. */
  const countsTowardLimit = (card, category) =>
    card.limit_stops === "all" || (card.limit_stops === "local" && category !== "international");
  const countedOf = (card, spending) => totalOf(spending.filter(([category]) => countsTowardLimit(card, category)));

  /* One category of the month on one card, after what is already on it. room:
     how much of the amount is under the credit limit. */
  function line(card, category, amount, spent, monthTotal, room = Infinity) {
    const rule = ruleFor(card, category, amount);
    const excluded = isExcluded(card, category);
    const rate = rule && !excluded ? rateOf(rule, monthTotal) : 0;

    const ruleCap = rule ? capOf(rule, monthTotal) : null;
    const cardCap = cardCapOf(card, monthTotal);
    const earned = rate && (ruleCap !== null || cardCap !== null) ? earnedSoFar(card, spent, monthTotal) : {};
    let left = Infinity;
    if (ruleCap !== null) left = Math.max(0, ruleCap - (earned[capKey(rule)] ?? 0));
    if (cardCap !== null) {
      const all = Object.values(earned).reduce((sum, value) => sum + value, 0);
      left = Math.min(left, Math.max(0, cardCap - Math.min(all, cardCap)));
    }

    let full = Math.min(amount, room) * rate / 100;
    if (rule?.purchase_cap != null) full = Math.min(full, rule.purchase_cap);
    full = roundDown(full);
    const back = roundDown(Math.max(0, Math.min(full, left)));
    const abroad = category === "international" ? roundUp(amount * (card.abroad_fee ?? 0) / 100) : 0;
    return {
      category, amount, rate, back, abroad, excluded, rule,
      kept: back - abroad,
      capped: full > back + 0.004, // the cap cut it
      earning: Math.min(amount, room), // the rest is above the credit limit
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

  /* A card that lets its owner choose which kind gets which rate, in every
     order they can set; any other card as it is. Only kinds with spending
     count, and they get the highest of the rates. */
  function arrangements(card, spending) {
    if (!card.choice) return [card];
    const kinds = [...new Set(spending.map(([category]) => ruleFor(card, category)?.category))]
      .filter((kind) => card.choice.kinds.includes(kind));
    const rates = [...card.choice.rates].sort((a, b) => b - a).slice(0, kinds.length);
    return ordersOf(rates).map((order) => {
      const chosen = Object.fromEntries(kinds.map((kind, i) => [kind, order[i]]));
      return {
        ...card,
        chosen,
        rules: card.rules.map((rule) => (rule.category in chosen ? { ...rule, rate: chosen[rule.category] } : rule)),
      };
    });
  }

  /* [10, 3, 3] -> [10, 3, 3], [3, 10, 3], [3, 3, 10]: the highest go first. */
  function ordersOf(rates) {
    if (!rates.length) return [[]];
    return [...new Set(rates)].flatMap((rate) => {
      const place = rates.indexOf(rate);
      return ordersOf(rates.filter((_, i) => i !== place)).map((rest) => [rate, ...rest]);
    });
  }

  /* How much of each kind is under the credit limit. Which purchases come first
     in a month is not known, so every kind gets its share of the limit. */
  function roomsOf(card, spending, limit) {
    const counted = countedOf(card, spending);
    return spending.map(([category, amount]) => (
      limit === null || counted <= limit || !countsTowardLimit(card, category)
        ? Infinity : roundDown(amount * limit / counted)));
  }

  /* All of the month on this card. Below its minimum it returns nothing, but
     the bank still takes its fee on purchases abroad. */
  function onOneCard(card, spending, limit) {
    const total = totalOf(spending);
    const belowMinimum = missesMinimum(card, total);
    const rooms = roomsOf(card, spending, limit);
    const spent = {};
    const lines = spending.map(([category, amount], i) => {
      const result = line(card, category, amount, spent, total, rooms[i]);
      spent[category] = Math.min(amount, rooms[i]);
      return belowMinimum ? { ...result, back: 0, kept: -result.abroad, capped: false } : result;
    });
    return {
      back: round(lines.reduce((sum, l) => sum + l.kept, 0)), lines, total, belowMinimum,
      overLimit: rooms.some((room) => room !== Infinity),
      chosen: card.chosen ?? null, // { dining: 10 }: how to set the card for this month
    };
  }

  /* A month with this one card paying for everything. */
  function month(card, mix, limit = null) {
    const spending = inOrder(mix);
    return arrangements(card, spending).map((version) => onOneCard(version, spending, limit))
      .reduce((best, one) => (one.back > best.back ? one : best));
  }

  /* Twelve such months, less the card's fee. An unknown fee is not taken off:
     check card.fee before calling such a card the best. */
  function year(card, mix, limit = null) {
    const oneMonth = month(card, mix, limit);
    const back = round(oneMonth.back * 12);
    return { card, month: oneMonth, back, fee: card.fee ?? null, net: round(back - (card.fee ?? 0)) };
  }

  /* Cards by what they leave in a year, best first. A card with an unknown fee
     cannot be called the best, so those come last. */
  function rank(cards, mix, limit = null) {
    return cards
      .filter((card) => card.reward !== "none")
      .map((card) => year(card, mix, limit))
      .sort((a, b) => (a.fee === null) - (b.fee === null) || b.net - a.net ||
        a.fee - b.fee || a.card.id - b.card.id);
  }

  function splitOnce(cards, spending, limit) {
    const spentOn = new Map(cards.map((card) => [card.id, {}]));
    const lines = spending.map(([category, amount]) => {
      let best = null;
      for (const card of cards) {
        const spent = spentOn.get(card.id);
        const monthSoFar = Object.values(spent).reduce((sum, value) => sum + value, 0) + amount;
        const room = limit === null || !countsTowardLimit(card, category) ? Infinity
          : Math.max(0, limit - countedOf(card, Object.entries(spent)));
        const result = line(card, category, amount, spent, monthSoFar, room);
        const kept = round(result.kept);
        if (kept > 0 && (!best || kept > best.kept)) best = { ...result, card, kept };
      }
      if (best) spentOn.get(best.card.id)[category] = amount;
      return best ?? { category, amount, card: null, kept: 0 };
    });
    // So far the kinds that came first filled a card up to its credit limit.
    // The figures of such a card are those of a month on it, as month() has.
    for (const card of limit === null ? [] : cards) {
      const own = onOneCard(card, inOrder(spentOn.get(card.id)), limit);
      if (!own.overLimit) continue;
      lines.forEach((l, i) => {
        if (l.card !== card) return;
        const result = own.lines.find((one) => one.category === l.category);
        lines[i] = { ...result, card, kept: round(result.kept) };
      });
    }
    return { lines, spentOn };
  }

  const returnedBy = (lines) => round(lines.reduce((sum, l) => sum + l.kept, 0));

  /* A card that would miss its minimum spend pays nothing, so it is left out
     and the month is shared again. */
  function splitWithoutTheShort(cards, spending, limit) {
    let usable = cards;
    for (;;) {
      const { lines, spentOn } = splitOnce(usable, spending, limit);
      const returned = (card) => returnedBy(lines.filter((l) => l.card === card));
      const short = usable.filter((card) => {
        const total = Object.values(spentOn.get(card.id)).reduce((sum, value) => sum + value, 0);
        return total > 0 && missesMinimum(card, total);
      });
      if (short.length === 0) return { lines, back: returnedBy(lines) };
      const out = short.reduce((a, b) => (returned(b) < returned(a) ? b : a));
      usable = usable.filter((card) => card !== out);
    }
  }

  /* The month shared between the cards a person has: each category on the card
     that pays most for it, and a card that lets them choose set in the order
     that pays most next to the others. */
  function split(cards, mix, limit = null) {
    const spending = inOrder(mix), total = totalOf(spending);
    const usable = cards.filter((card) => card.reward !== "none").sort((a, b) => a.id - b.id);
    const versions = usable.map((card) => arrangements(card, spending));
    let set = versions.map(([first]) => first);
    let best = splitWithoutTheShort(set, spending, limit);
    // What each kind would return with nothing else on the card: never less
    // than in a real month, so it tells which orders cannot beat the best one.
    const alone = (card) => spending.map(([category, amount]) => line(card, category, amount, {}, total).kept);
    versions.forEach(([, ...others], place) => {
      const rest = others.length ? set.filter((_, i) => i !== place).map(alone) : [];
      for (const version of others) {
        const most = [alone(version), ...rest];
        const sum = spending.reduce((all, _, kind) => all + Math.max(0, ...most.map((kept) => kept[kind])), 0);
        if (round(sum) <= best.back) continue;
        const tried = set.map((card, i) => (i === place ? version : card));
        const result = splitWithoutTheShort(tried, spending, limit);
        if (result.back > best.back) { set = tried; best = result; }
      }
    });
    // chosen: { cardId: { dining: 10, groceries: 3 } }, how to set those cards.
    return { ...best, chosen: Object.fromEntries(set.filter((card) => card.chosen).map((card) => [card.id, card.chosen])) };
  }

  return { ruleFor, rateOf, capOf, cardCapOf, isExcluded, month, year, rank, split };
}
