/*
  Offers for my cards: approved offers running today that at least one of the
  user's cards can use. Each offer links to the bank's page for it.
*/

(function () {
  const el = Ui.el;
  const states = ["loading", "error", "empty", "ready"].reduce(function (all, name) {
    all[name] = document.getElementById("state-" + name);
    return all;
  }, {});
  const list = document.getElementById("offer-list");

  function show(name) {
    Object.keys(states).forEach(function (key) { states[key].hidden = key !== name; });
  }

  function offerItem(offer, cardNames) {
    const item = el("li", "offer-item");
    item.append(
      Ui.withLogo("p", "offer-item-bank", offer.bank_code, offer.bank_name_ar + " · " + offer.merchant_name_ar),
      el("h2", "offer-item-title", offer.title_ar)
    );
    const facts = ["خصم " + Number(offer.discount_percent) + "%"];
    if (offer.max_discount_sar != null) facts.push("بحد أقصى " + CardFace.formatSar(offer.max_discount_sar));
    if (offer.min_spend_sar != null) facts.push("لمشتريات من " + CardFace.formatSar(offer.min_spend_sar));
    facts.push(offer.stacks_with_cashback ? "ويُجمع مع الكاش باك" : "ولا يُجمع مع الكاش باك");
    item.appendChild(el("p", "offer-item-facts", facts.join("، ")));
    item.appendChild(el("p", "offer-item-cards", "ينطبق على: " + cardNames.join("، ")));
    if (offer.promo_code) item.appendChild(el("p", "offer-item-code", "الكود: " + offer.promo_code));
    item.appendChild(el("p", "offer-item-dates", "ينتهي في " + Ui.formatDate(offer.end_date) +
      " · آخر تحقق: " + Ui.formatDate(offer.verified_at)));
    const source = el("a", "offer-item-source", "صفحة العرض عند البنك");
    source.href = offer.source_url;
    source.rel = "noopener noreferrer";
    source.target = "_blank";
    item.appendChild(source);
    return item;
  }

  async function load() {
    const ids = CardStorage.load();
    if (ids.length === 0) { show("empty"); return; }
    show("loading");
    try {
      const results = await Promise.all([Api.getOffers(ids), Api.getBanks()]);
      const names = {};
      results[1].forEach(function (bank) {
        bank.cards.forEach(function (card) { names[card.id] = card.name_ar; });
      });
      const mine = new Set(ids);
      list.replaceChildren.apply(list, results[0].map(function (offer) {
        const cards = offer.card_ids.filter(function (id) { return mine.has(id); }).map(function (id) { return names[id]; });
        return offerItem(offer, cards);
      }));
      if (results[0].length === 0) {
        list.appendChild(el("li", "state-text", "ما فيه عروض معتمدة لبطاقاتك الحين. نضيف العروض بعد ما نتحقق منها من موقع البنك."));
      }
      show("ready");
    } catch (error) {
      states.error.querySelector(".state-text").textContent = error.message;
      show("error");
    }
  }

  document.getElementById("retry-button").addEventListener("click", load);
  load();
})();
