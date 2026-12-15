/*
  Offer admin. The password is kept in this tab only (sessionStorage) and sent
  in a header; the server checks it against the ADMIN_PASSWORD environment
  variable. A new offer starts as "pending_review" and reaches users only
  after it is approved here.
*/

(function () {
  const el = Ui.el;
  const KEY = "cardOptimizer.admin";
  const STATUS_AR = { pending_review: "قيد المراجعة", approved: "معتمد", rejected: "مرفوض" };
  let password = sessionStorage.getItem(KEY) || "";
  let banks = [];

  const $ = function (id) { return document.getElementById(id); };

  function fail(box, error) {
    box.textContent = error.message;
    box.hidden = false;
  }

  function numberOrNull(id) {
    const value = $(id).value.trim();
    return value === "" ? null : value;
  }

  function fillBanks() {
    $("offer-bank").replaceChildren.apply($("offer-bank"), banks.map(function (bank) {
      const option = el("option", "", bank.name_ar);
      option.value = String(bank.id);
      return option;
    }));
    fillCards();
  }

  function fillCards() {
    const bank = banks.find(function (b) { return String(b.id) === $("offer-bank").value; });
    const box = $("offer-cards");
    box.replaceChildren();
    (bank ? bank.cards : []).forEach(function (card) {
      const label = el("label", "check");
      const input = el("input");
      input.type = "checkbox";
      input.value = String(card.id);
      label.append(input, document.createTextNode(" " + card.name_ar));
      box.appendChild(label);
    });
  }

  let searchTimer = null;
  $("offer-merchant-search").addEventListener("input", function () {
    clearTimeout(searchTimer);
    const query = this.value.trim();
    if (!query) return;
    searchTimer = setTimeout(async function () {
      const found = await Api.searchMerchants(query).catch(function () { return []; });
      $("offer-merchant").replaceChildren.apply($("offer-merchant"), found.map(function (m) {
        const option = el("option", "", m.name_ar + " (" + m.name_en + ")");
        option.value = String(m.id);
        return option;
      }));
    }, 250);
  });

  async function refreshList() {
    const offers = await Api.admin("offers", password);
    const list = $("admin-offers");
    list.replaceChildren.apply(list, offers.map(function (offer) {
      const item = el("li", "offer-item");
      item.append(
        el("p", "offer-item-bank", offer.bank_name_ar + " · " + offer.merchant_name_ar + " · " + STATUS_AR[offer.status]),
        el("h3", "offer-item-title", offer.title_ar),
        el("p", "offer-item-facts", "خصم " + Number(offer.discount_percent) + "% من " + offer.start_date + " إلى " + offer.end_date)
      );
      const source = el("a", "offer-item-source", offer.source_url);
      source.href = offer.source_url;
      source.rel = "noopener noreferrer";
      source.target = "_blank";
      item.appendChild(source);
      [["approved", "اعتمد"], ["rejected", "ارفض"]].forEach(function (pair) {
        if (offer.status === pair[0]) return;
        const button = el("button", "button button-small" + (pair[0] === "rejected" ? " button-outline" : ""), pair[1]);
        button.type = "button";
        button.addEventListener("click", async function () {
          await Api.admin("offers/" + offer.id + "/status", password, { status: pair[0] });
          refreshList();
        });
        item.appendChild(button);
      });
      return item;
    }));
  }

  async function enter() {
    banks = (await Api.getBanks()).filter(function (b) { return b.cards.length > 0; });
    await refreshList(); // throws on a wrong password
    sessionStorage.setItem(KEY, password);
    $("login-form").hidden = true;
    $("admin-ready").hidden = false;
    fillBanks();
  }

  $("login-form").addEventListener("submit", async function (event) {
    event.preventDefault();
    $("login-error").hidden = true;
    password = $("admin-password").value;
    try { await enter(); } catch (error) { sessionStorage.removeItem(KEY); fail($("login-error"), error); }
  });

  $("offer-bank").addEventListener("change", fillCards);

  $("offer-form").addEventListener("submit", async function (event) {
    event.preventDefault();
    $("form-error").hidden = true;
    const cardIds = Array.from($("offer-cards").querySelectorAll("input:checked")).map(function (i) { return Number(i.value); });
    try {
      await Api.admin("offers", password, {
        bank_id: Number($("offer-bank").value),
        merchant_id: Number($("offer-merchant").value),
        card_ids: cardIds,
        title_ar: $("offer-title").value.trim(),
        discount_percent: $("offer-percent").value,
        max_discount_sar: numberOrNull("offer-max"),
        min_spend_sar: numberOrNull("offer-min"),
        start_date: $("offer-start").value,
        end_date: $("offer-end").value,
        promo_code: $("offer-code").value.trim() || null,
        stacks_with_cashback: $("offer-stacks").checked,
        source_url: $("offer-source").value.trim(),
      });
      $("offer-form").reset();
      fillCards();
      refreshList();
    } catch (error) {
      fail($("form-error"), error);
    }
  });

  if (password) enter().catch(function () { sessionStorage.removeItem(KEY); });
})();
