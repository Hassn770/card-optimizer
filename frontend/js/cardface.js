/*
  Shows a card: the bank's own picture when we have one (/img/cards, sources
  in docs/card_images.md), and otherwise a plain card drawn in CSS from the
  bank's colour, the card's tier and the payment network. Plus the helpers
  that describe a card in one line.
*/

const CardFace = (function () {
  const el = Ui.el;

  const BANKS = {
    RAJHI: { label: "الراجحي", tone: "bank-rajhi" },
    ALINMA: { label: "الإنماء", tone: "bank-alinma" },
    SAB: { label: "الأول", tone: "bank-sab" },
    SNB: { label: "الأهلي", tone: "bank-snb" },
    RIYAD: { label: "الرياض", tone: "bank-other" },
    ANB: { label: "العربي", tone: "bank-other" },
    SAIB: { label: "الاستثمار", tone: "bank-other" },
    STCBANK: { label: "stc bank", tone: "bank-other" },
    ALBILAD: { label: "البلاد", tone: "bank-other" },
    ALJAZIRA: { label: "الجزيرة", tone: "bank-other" },
    BSF: { label: "الفرنسي", tone: "bank-other" },
    GIB: { label: "ميم", tone: "bank-other" },
    D360: { label: "D360", tone: "bank-other" },
    VISION: { label: "فيجن", tone: "bank-other" },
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
    if (!card.image) return drawnFace(card, bankCode, bankName);
    const node = el("div", "card-photo");
    node.setAttribute("aria-hidden", "true"); // the card's name is always next to it
    const image = el("img");
    image.alt = "";
    image.loading = "lazy";
    image.decoding = "async";
    image.addEventListener("error", function () { node.replaceWith(drawnFace(card, bankCode, bankName)); });
    image.addEventListener("load", function () {
      image.classList.toggle("is-portrait", image.naturalHeight > image.naturalWidth);
    });
    image.src = "/img/cards/" + card.image;
    node.appendChild(image);
    return node;
  }

  // A small picture to put beside a card's name. entry is { card, bank }, or
  // undefined when the card is not in the list: the space stays, empty.
  function thumb(entry) {
    const box = el("span", "thumb");
    if (entry) box.appendChild(face(entry.card, entry.bank.code, entry.bank.name_ar));
    return box;
  }

  function drawnFace(card, bankCode, bankName) {
    const bank = bankInfo(bankCode);
    const tier = tierOf(card);
    const node = el("div", "card-face " + (tier ? tier.tone : bank.tone));
    node.setAttribute("aria-hidden", "true");

    const top = el("div", "face-top");
    const bankMark = el("span", "face-bank");
    const label = bank.label || bankName || "";
    const logo = Ui.bankLogo(bankCode, "face");
    if (logo) {
      logo.querySelector("img").addEventListener("error", function () { bankMark.textContent = label; });
      bankMark.appendChild(logo);
    } else {
      bankMark.textContent = label;
    }
    top.append(bankMark, el("span", "face-type", typeLabel(card)));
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
    if (card.card_type === "prepaid") return "مسبقة الدفع";
    if (card.card_type === "mada") return "خصم مباشر";
    return "ائتمانية";
  }

  function rewardLine(card) {
    if (card.reward_type === "none") return "بدون كاش باك أو نقاط";
    if (card.best_points_per_sar != null && !Number(card.best_rate_percent)) {
      const where = card.best_rate_category_ar ? " على " + card.best_rate_category_ar : "";
      return "حتى " + pointsRate(card, card.best_points_per_sar) + where;
    }
    const rate = Number(card.best_rate_percent);
    if (!rate) return "لا توجد مكافأة مسجّلة";
    const where = card.best_rate_category_ar ? "على " + card.best_rate_category_ar : "على كل المشتريات";
    if (card.reward_type === "points") {
      return "نقاط تعادل حتى " + rate + "% " + where;
    }
    return "كاش باك حتى " + rate + "% " + where;
  }

  // Airline cards earn miles; everything else earns points.
  function unitOf(card) {
    return /فرسان|fursan|ناس|flynas|القطرية|qatar|الإماراتية|emirates|طيران/i.test(card.name_ar + " " + card.name_en)
      ? "ميل" : "نقطة";
  }

  // 2 -> "2 نقطة لكل ريال"; 0.2857 -> "1 ميل لكل 3.5 ريال", as banks word it.
  function pointsRate(card, perSar) {
    const value = Number(perSar);
    const unit = unitOf(card);
    if (value >= 1) return Math.round(value * 100) / 100 + " " + unit + " لكل ريال";
    if (value <= 0) return "0 " + unit;
    // Rates are stored to 4 decimals (1/15 = 0.0667), so snap near-whole riyals.
    let riyals = Math.round(100 / value) / 100;
    if (Math.abs(riyals - Math.round(riyals)) < 0.03) riyals = Math.round(riyals);
    return "1 " + unit + " لكل " + riyals + " ريال";
  }

  function feeText(amount) {
    const fee = Number(amount);
    if (!fee) return "بدون رسوم سنوية";
    return formatSar(fee) + " سنوياً";
  }

  // 517.5 -> "517.5 ر.س", 1725 -> "1,725 ر.س". A minus is a real minus sign,
  // held to the left of its digits: Arabic text would move it to the right.
  function formatSar(value) {
    const number = Number(value);
    const digits = Math.abs(number).toLocaleString("en-US", { maximumFractionDigits: 2 });
    return (number < 0 ? "\u2066\u2212" + digits + "\u2069" : digits) + " ر.س";
  }

  // The bank gives points but does not say what one is worth in riyals, so
  // the card has no yearly net to rank.
  function isUnvalued(card) {
    return card.best_points_per_sar != null && !Number(card.best_rate_percent);
  }

  // The quick filters on the home and compare pages.
  function matches(filter, card) {
    if (filter === "cashback") return card.reward_type !== "points" && card.reward_type !== "none";
    if (filter === "points") return card.reward_type === "points";
    if (filter === "free") return !Number(card.annual_fee_sar);
    return true;
  }

  return {
    face: face,
    thumb: thumb,
    isUnvalued: isUnvalued,
    matches: matches,
    typeLabel: typeLabel,
    rewardLine: rewardLine,
    feeText: feeText,
    pointsRate: pointsRate,
    unitOf: unitOf,
    formatSar: formatSar,
  };
})();
