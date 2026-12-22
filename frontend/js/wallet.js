/*
  "My wallet": the cards the user marked as theirs, with what to do this month
  to get the most from them. Everything is worked out in the browser from the
  card details the API already serves and the spending recorded on this device.
*/

(function () {
  const el = Ui.el;
  const states = ["loading", "error", "empty", "ready"].reduce(function (all, name) {
    all[name] = document.getElementById("state-" + name);
    return all;
  }, {});
  const payList = document.getElementById("pay-list");
  const payNone = document.getElementById("pay-none");
  const list = document.getElementById("wallet-cards");

  function show(name) {
    Object.keys(states).forEach(function (key) { states[key].hidden = key !== name; });
  }

  function sar(value) {
    return CardFace.formatSar(Math.max(0, Math.round(Number(value) * 100) / 100));
  }

  // The highest rate a rule can reach (its top tier, if it has tiers).
  function topRate(rule) {
    const rates = [Number(rule.rate_percent)].concat(rule.tiers.map(function (t) { return Number(t[1]); }));
    return Math.max.apply(null, rates);
  }

  // The rate now, from the month's total spending on the card.
  function rateNow(rule, monthTotal) {
    if (rule.tiers.length === 0) return { rate: Number(rule.rate_percent), cap: rule.monthly_cap_sar };
    let current = { rate: Number(rule.rate_percent), cap: rule.monthly_cap_sar };
    rule.tiers.slice().sort(function (a, b) { return a[0] - b[0]; }).forEach(function (tier) {
      if (monthTotal >= Number(tier[0])) current = { rate: Number(tier[1]), cap: tier.length > 2 ? tier[2] : rule.monthly_cap_sar };
    });
    return current;
  }

  function feeOf(card, type) {
    const fee = card.fees.find(function (f) { return f.fee_type === type; });
    return fee ? Number(fee.amount) : null;
  }

  function tipsFor(card) {
    const tips = [];
    const spentByCat = (MonthlySpend.forCards([card.id])[String(card.id)]) || {};
    const total = MonthlySpend.cardTotal(card.id);
    const pointsOnly = card.cashback_rules.some(function (r) { return r.points_per_sar != null; });

    if (card.reward_type === "none") {
      tips.push(["info", "هذه البطاقة ما تعطي كاش باك ولا نقاط. استخدمها لميزاتها الأخرى، وادفع ببطاقة ثانية لما تبي مكافأة."]);
    }
    if (pointsOnly) {
      tips.push(["info", "البنك ما ينشر قيمة النقطة بالريال، فقارنها بحذر مع بطاقات الكاش باك."]);
    }

    // Minimum monthly spend before any cashback is paid.
    const minLimit = card.spending_limits.find(function (l) { return l.limit_type === "min_monthly_spend"; });
    if (minLimit && total < Number(minLimit.amount_sar)) {
      tips.push(["warn", "صرفت " + sar(total) + " هذا الشهر. باقي " + sar(Number(minLimit.amount_sar) - total) +
        " لين يبدأ الكاش باك، وإلا ما ترجع لك شي هذا الشهر."]);
    }

    // The next tier above this month's total.
    let next = null;
    card.cashback_rules.forEach(function (rule) {
      rule.tiers.forEach(function (tier) {
        const min = Number(tier[0]);
        if (min <= total) return;
        if (next === null || min < next.min) next = { min: min, rate: Number(tier[1]), labels: [] };
        if (min === next.min) next.labels.push(rule.category_name_ar || "كل المشتريات");
      });
    });
    // The minimum-spend tip above already covers a first tier at the same amount.
    if (next && !(minLimit && Number(minLimit.amount_sar) === next.min)) {
      tips.push(["goal", "باقي " + sar(next.min - total) + " وتصير النسبة " + next.rate + "% على " +
        next.labels.join("، ") + "."]);
    }

    // Caps already reached this month.
    card.cashback_rules.forEach(function (rule) {
      if (!rule.category_code || !spentByCat[rule.category_code]) return;
      const now = rateNow(rule, total);
      if (now.cap == null || !now.rate) return;
      const earned = Number(spentByCat[rule.category_code]) * now.rate / 100;
      if (earned >= Number(now.cap)) {
        tips.push(["warn", "وصلت سقف " + rule.category_name_ar + " (" + sar(now.cap) + "). ادفع " +
          rule.category_name_ar + " ببطاقة ثانية لآخر الشهر."]);
      }
    });

    // Paying abroad: compare the foreign fee with what the card returns there.
    const fx = feeOf(card, "foreign_transaction");
    if (fx !== null && fx > 0 && !pointsOnly && card.reward_type !== "none") {
      const intl = card.cashback_rules.find(function (r) { return r.category_code === "international"; });
      const base = card.cashback_rules.find(function (r) { return r.category_code === null && !r.merchants.length; });
      const back = intl ? topRate(intl) : base ? topRate(base) : null;
      if (back === null) {
        // No general rate: abroad it pays only in its own categories.
        tips.push(["info", "في الخارج تكسب فقط في فئات البطاقة، وعليك رسوم عمليات دولية " + fx +
          "%. والرسوم تنطبق عند أغلب البنوك حتى لو دفعت بالريال لمتجر خارج السعودية."]);
      } else if (fx > back) {
        tips.push(["warn", "لا تستخدمها للشراء من الخارج: رسوم العمليات الدولية " + fx + "% وترجّع لك " + back +
          "% بس. والرسوم تنطبق عند أغلب البنوك حتى لو دفعت بالريال لمتجر خارج السعودية."]);
      } else if (fx === back) {
        tips.push(["info", "في الخارج ترجّع " + back + "% والرسوم " + fx + "%، يعني ما تكسب شي تقريباً."]);
      } else {
        tips.push(["good", "مناسبة للشراء من الخارج: ترجّع " + back + "% والرسوم " + fx + "%، يعني تكسب الفرق تقريباً."]);
      }
    }

    // Annual fee and any waiver condition the bank publishes.
    const annual = feeOf(card, "annual");
    if (annual) {
      const waiver = card.cons.concat(card.pros).find(function (text) { return /إعفاء|تسقط|يُعفى|معفاة/.test(text); });
      tips.push(["info", "رسومها السنوية " + sar(annual) + "." + (waiver ? " " + waiver : "")]);
    }

    if (tips.length === 0) tips.push(["good", "ما عندنا ملاحظات على هذه البطاقة هذا الشهر."]);
    return tips;
  }

  function thumbOf(card) {
    return CardFace.thumb({ card: card, bank: { code: card.bank_code, name_ar: card.bank_name_ar } });
  }

  function renderCard(card) {
    const item = el("li", "wallet-card");
    const head = el("a", "wallet-card-head");
    head.href = "/card.html?id=" + encodeURIComponent(card.id);
    const names = el("div");
    names.append(el("h3", "wallet-card-name", card.name_ar), el("p", "wallet-card-bank", card.bank_name_ar));
    head.append(thumbOf(card), names);
    const tips = el("ul", "tip-list");
    tipsFor(card).forEach(function (tip) { tips.appendChild(el("li", "tip tip-" + tip[0], tip[1])); });
    item.append(head, tips);
    return item;
  }

  // The card with the highest rate for a category, or null.
  function bestFor(category, cards) {
    let best = null;
    cards.forEach(function (card) {
      if (card.reward_type === "none") return;
      const plain = card.cashback_rules.filter(function (r) { return !r.merchants.length && r.points_per_sar == null; });
      const rule = plain.find(function (r) { return r.category_code === category.code; }) ||
        plain.find(function (r) { return r.category_code === null; });
      if (!rule) return;
      const excluded = card.exclusions.some(function (e) { return e.category_name_ar === category.name_ar; });
      if (excluded) return;
      const rate = topRate(rule);
      if (rate > 0 && (best === null || rate > best.rate)) best = { rate: rate, card: card };
    });
    return best;
  }

  // Grouped by card, then by rate: "pay with this one: 10% dining, 5% groceries".
  // One line per category repeated the same card a dozen times.
  function renderPayList(cards, categories) {
    const groups = new Map(); // card -> Map(rate -> [category names])
    const none = [];
    categories.forEach(function (category) {
      const best = bestFor(category, cards);
      if (!best) { none.push(category.name_ar); return; }
      if (!groups.has(best.card)) groups.set(best.card, new Map());
      const rates = groups.get(best.card);
      rates.set(best.rate, (rates.get(best.rate) || []).concat(category.name_ar));
    });

    const topOf = function (group) { return Math.max.apply(null, Array.from(group[1].keys())); };
    const sorted = Array.from(groups).sort(function (a, b) { return topOf(b) - topOf(a); });
    payList.replaceChildren.apply(payList, sorted.map(function (group) {
      const card = group[0];
      const item = el("li", "pay-group");
      const name = el("h3", "pay-name");
      const link = el("a", "", card.name_ar);
      link.href = "/card.html?id=" + encodeURIComponent(card.id);
      name.appendChild(link);
      const list = el("dl", "pay-rates");
      Array.from(group[1]).sort(function (a, b) { return b[0] - a[0]; }).forEach(function (entry) {
        const row = el("div");
        row.append(el("dt", "pay-rate", entry[0] + "%"), el("dd", "", entry[1].join("، ")));
        list.appendChild(row);
      });
      item.append(thumbOf(card), name, list);
      return item;
    }));
    payNone.hidden = none.length === 0;
    payNone.textContent = "ولا بطاقة عندك ترجّع شي معلن على: " + none.join("، ") + ".";
  }

  async function load() {
    const ids = CardStorage.load();
    if (ids.length === 0) { show("empty"); return; }
    show("loading");
    try {
      const results = await Promise.all([Api.getCategories()].concat(ids.map(function (id) {
        return Api.getCard(id).catch(function () { return null; });
      })));
      const categories = results[0].filter(function (c) { return c.code !== "other"; });
      const cards = results.slice(1).filter(Boolean);
      if (cards.length === 0) { show("empty"); return; }
      renderPayList(cards, categories);
      list.replaceChildren.apply(list, cards.map(renderCard));
      show("ready");
    } catch (error) {
      states.error.querySelector(".state-text").textContent = error.message;
      show("error");
    }
  }

  document.getElementById("retry-button").addEventListener("click", load);
  load();
})();
