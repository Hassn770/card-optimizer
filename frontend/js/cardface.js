/*
  Draws a card as a small plastic-card picture in CSS, plus the helpers that
  describe a card in one line. We have no card images (and do not copy the
  banks' artwork), so the face is built from the bank's colour, the card's
  tier (taken from its name) and the payment network if the name says it.
*/

const CardFace = (function () {
  const el = Ui.el;

  const BANKS = {
    RAJHI: { label: "الراجحي", tone: "bank-rajhi" },
    ALINMA: { label: "الإنماء", tone: "bank-alinma" },
    SAB: { label: "الأول", tone: "bank-sab" },
    SNB: { label: "الأهلي", tone: "bank-snb" },
  };

  // The first match wins, so the more specific words come first.
  const TIERS = [
    [/إنفينيت|انفينيت|infinite/i, "tier-infinite", "Infinite"],
    [/سيجنتشر|سيغنيتشر|signature/i, "tier-signature", "Signature"],
    [/الوسام الذهبي|ذهب|gold/i, "tier-gold", "Gold"],
    [/تيتانيوم|titanium/i, "tier-titanium", "Titanium"],
    [/بلاتين|platinum/i, "tier-platinum", "Platinum"],
  ];

  function bankInfo(code) {
    return BANKS[code] || { label: "", tone: "bank-other" };
  }

  function tierOf(card) {
    const text = card.name_ar + " " + card.name_en;
    for (let i = 0; i < TIERS.length; i++) {
      if (TIERS[i][0].test(text)) return { tone: TIERS[i][1], label: TIERS[i][2] };
    }
    return null;
  }

  function networkOf(card) {
    const text = card.name_ar + " " + card.name_en;
    if (/فيزا|visa/i.test(text)) return "VISA";
    if (/ماستركارد|mastercard/i.test(text)) return "mastercard";
    return "";
  }

  // bankCode: "SNB", "RAJHI", ...
  function face(card, bankCode, bankName) {
    const bank = bankInfo(bankCode);
    const tier = tierOf(card);
    const node = el("div", "card-face " + (tier ? tier.tone : bank.tone));
    node.setAttribute("aria-hidden", "true");

    const top = el("div", "face-top");
    top.append(el("span", "face-bank", bank.label || bankName || ""), el("span", "face-type", typeLabel(card)));
    const chip = el("span", "face-chip");
    const bottom = el("div", "face-bottom");
    bottom.append(
      el("span", "face-tier", tier ? tier.label : ""),
      el("span", "face-network", networkOf(card))
    );
    node.append(top, chip, bottom);
    return node;
  }

  function typeLabel(card) {
    return card.card_type === "prepaid" ? "مسبقة الدفع" : "ائتمانية";
  }

  function rewardLine(card) {
    const rate = Number(card.best_rate_percent);
    if (!rate) return "لا توجد مكافأة مسجّلة";
    const where = card.best_rate_category_ar ? "على " + card.best_rate_category_ar : "على كل المشتريات";
    if (card.reward_type === "points") {
      return "نقاط تعادل حتى " + rate + "% " + where;
    }
    return "كاش باك حتى " + rate + "% " + where;
  }

  function feeText(amount) {
    const fee = Number(amount);
    if (!fee) return "بدون رسوم سنوية";
    return formatSar(fee) + " سنوياً";
  }

  // 517.5 -> "517.5 ر.س", 1725 -> "1,725 ر.س"
  function formatSar(value) {
    return Number(value).toLocaleString("en-US", { maximumFractionDigits: 2 }) + " ر.س";
  }

  return {
    face: face,
    typeLabel: typeLabel,
    rewardLine: rewardLine,
    feeText: feeText,
    formatSar: formatSar,
  };
})();
