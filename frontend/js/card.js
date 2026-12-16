/*
  Card details page (card.html?id=3): every fact we hold about one card.
  Under each fact is a line with its source link and the date we last
  checked it, so the user can verify it at the bank themselves.
*/

(function () {
  const el = Ui.el;
  const money = Ui.money;

  const CARD_TYPE_LABELS = { credit: "ائتمانية", mada: "خصم مباشر", prepaid: "مسبقة الدفع" };
  const FEE_LABELS = {
    annual: "الرسوم السنوية",
    foreign_transaction: "رسوم العمليات الدولية",
    cash_advance: "رسوم السحب النقدي",
    late_payment: "رسوم التأخر في السداد",
    card_replacement: "رسوم إصدار بدل فاقد",
    other: "رسوم أخرى",
  };
  const LIMIT_LABELS = {
    min_monthly_spend: "الحد الأدنى للصرف الشهري",
    min_credit_limit: "أدنى حد ائتماني",
    max_credit_limit: "أعلى حد ائتماني",
    min_salary: "الحد الأدنى للراتب",
    other: "حد آخر",
  };

  const states = {
    loading: document.getElementById("state-loading"),
    error: document.getElementById("state-error"),
    ready: document.getElementById("state-ready"),
  };

  function show(name) {
    Object.keys(states).forEach(function (key) {
      states[key].hidden = key !== name;
    });
  }

  // One fact: label and value on a line, an optional note, then its source.
  function fact(label, value, extra, source) {
    const item = el("li", "fact");
    const top = el("div", "fact-top");
    top.appendChild(el("span", "fact-label", label));
    if (value) top.appendChild(el("span", "fact-value", value));
    item.appendChild(top);
    if (extra) item.appendChild(el("p", "fact-extra", extra));
    if (source) item.appendChild(Ui.sourceLine(source));
    return item;
  }

  function section(title, items) {
    const box = el("section", "detail-section");
    box.appendChild(el("h2", "section-title", title));
    const list = el("ul", "fact-list");
    items.forEach(function (item) { list.appendChild(item); });
    box.appendChild(list);
    return box;
  }

  function render(card) {
    document.title = card.name_ar;
    const page = states.ready;
    page.replaceChildren();

    const header = el("div", "detail-header");
    const logo = Ui.bankLogo(card.bank_code);
    if (logo) header.appendChild(logo);
    if (card.image) {
      const photo = CardFace.face(card, card.bank_code, card.bank_name_ar);
      photo.classList.add("card-photo-detail");
      header.appendChild(photo);
    }
    header.append(
      el("h2", "detail-name", card.name_ar),
      el("p", "detail-sub",
        card.bank_name_ar + " · " + (CARD_TYPE_LABELS[card.card_type] || card.card_type) +
        (card.reward_type === "points" ? " · مكافآت بالنقاط" : "")),
      Ui.sourceLine(card)
    );
    page.appendChild(header);

    if (card.needs_verification) {
      page.appendChild(el("p", "notice notice-warning",
        "بعض بيانات هذه البطاقة تحققنا منها آخر مرة في " + Ui.formatDate(card.oldest_verified_at) +
        "، أي قبل أكثر من 60 يوماً. تأكد من صفحة البنك قبل ما تعتمد عليها."));
    }

    // Everything a rule says besides its rate, as one line of text.
    function ruleDetails(rule) {
      const parts = [];
      // When each tier has its own cap, the tier list below states it.
      const tierCaps = rule.tiers.some(function (tier) { return tier.length > 2; });
      if (tierCaps) {
        if (rule.cap_group) parts.push("سقف مشترك مع فئات أخرى");
      } else if (rule.monthly_cap_sar !== null) {
        parts.push("بحد أقصى " + money(rule.monthly_cap_sar) + " شهرياً" +
          (rule.cap_group ? " (سقف مشترك مع فئات أخرى)" : ""));
      } else {
        parts.push("بلا حد شهري لهذه الفئة");
      }
      if (rule.per_transaction_cap_sar !== null) {
        parts.push("وبحد أقصى " + money(rule.per_transaction_cap_sar) + " لكل عملية");
      }
      if (rule.min_transaction_sar !== null) {
        parts.push("للعمليات من " + money(rule.min_transaction_sar) + " فأكثر");
      }
      if (rule.tiers.length > 0) {
        parts.push("النسبة حسب مجموع صرفك الشهري: " + rule.tiers.map(function (tier) {
          return "من " + money(tier[0]) + ": " + Ui.percent(tier[1]) +
            (tier.length > 2 ? " بسقف " + money(tier[2]) : "");
        }).join("، "));
      }
      return parts.join("، ");
    }

    function ruleLabel(rule) {
      if (rule.merchants.length > 0) return rule.merchants.join("، ");
      return rule.category_name_ar || "كل المشتريات الأخرى (النسبة الأساسية)";
    }

    const unvalued = card.cashback_rules.some(function (rule) { return rule.points_per_sar != null; });
    const rules = card.cashback_rules.map(function (rule) {
      if (rule.points_per_sar != null) {
        return fact(ruleLabel(rule), CardFace.pointsRate(card, rule.points_per_sar), null, rule);
      }
      const rate = rule.tiers.length > 0
        ? Ui.percent(rule.tiers[0][1]) + " إلى " + Ui.percent(rule.tiers[rule.tiers.length - 1][1])
        : Ui.percent(rule.rate_percent);
      return fact(ruleLabel(rule), rate, ruleDetails(rule), rule);
    });
    if (card.total_monthly_cap_sar !== null) {
      // Some cards raise the total cap as the month's spending grows.
      const capTiers = (card.total_cap_tiers || []).map(function (tier) {
        return "من " + money(tier[0]) + " صرفاً شهرياً: " + money(tier[1]);
      });
      rules.push(fact("الحد الأقصى لمجموع الكاش باك شهرياً", money(card.total_monthly_cap_sar),
        capTiers.length > 0 ? "ويرتفع مع صرفك: " + capTiers.join("، ") : null, card));
    }
    if (card.reward_type === "none") {
      page.appendChild(el("p", "notice", "هذه البطاقة لا تعطي كاش باك ولا نقاط."));
    } else if (unvalued) {
      page.appendChild(el("p", "notice notice-warning",
        "هذه البطاقة تعطي نقاطاً، والبنك لا ينشر قيمة النقطة بالريال، فلا نقدر نحوّلها إلى مبلغ. نعرض عدد النقاط لكل ريال كما ينشره البنك."));
    } else if (card.reward_type === "points") {
      page.appendChild(el("p", "notice notice-warning",
        "هذه البطاقة تعطي نقاطاً لا كاش باك. النسب هنا هي القيمة النقدية للنقاط حسب سعر الاستبدال النقدي الذي ينشره البنك، والاستبدال بقسائم أو أميال قد يعطي قيمة مختلفة."));
    }
    if (rules.length > 0) {
      const title = unvalued ? "النقاط" : card.reward_type === "points" ? "قيمة النقاط نقداً" : "الكاش باك";
      page.appendChild(section(title, rules));
    }

    if (card.fees.length > 0) {
      page.appendChild(section("الرسوم", card.fees.map(function (fee) {
        const value = fee.unit === "percent" ? Ui.percent(fee.amount) : money(fee.amount);
        return fact(FEE_LABELS[fee.fee_type] || fee.fee_type, value, null, fee);
      })));
    }

    if (card.spending_limits.length > 0) {
      page.appendChild(section("الحدود والشروط", card.spending_limits.map(function (limit) {
        return fact(LIMIT_LABELS[limit.limit_type] || limit.limit_type, money(limit.amount_sar), null, limit);
      })));
    }

    if (card.exclusions.length > 0) {
      page.appendChild(section(card.reward_type === "points" ? "مشتريات بلا مكافآت" : "مشتريات بلا كاش باك", card.exclusions.map(function (exclusion) {
        return fact(exclusion.description_ar, null, null, exclusion);
      })));
    }

    // Pros and cons are our opinion, not a bank fact, so they have no source.
    if (card.pros.length > 0) {
      page.appendChild(section("مزايا (رأينا)", card.pros.map(function (text) {
        return fact(text, null, null, null);
      })));
    }
    if (card.cons.length > 0) {
      page.appendChild(section("عيوب (رأينا)", card.cons.map(function (text) {
        return fact(text, null, null, null);
      })));
    }
  }

  async function loadPage() {
    // The id comes from the address bar, so check it is a plain number.
    const id = new URLSearchParams(window.location.search).get("id");
    if (id === null || !/^\d{1,9}$/.test(id)) {
      states.error.querySelector(".state-text").textContent = "رابط البطاقة غير صحيح.";
      document.getElementById("retry-button").hidden = true;
      show("error");
      return;
    }

    show("loading");
    try {
      render(await Api.getCard(id));
    } catch (error) {
      states.error.querySelector(".state-text").textContent = error.message;
      show("error");
      return;
    }
    show("ready");
  }

  document.getElementById("retry-button").addEventListener("click", loadPage);
  loadPage();
})();
