/*
  One bank's store: every card it offers, its headline reward and annual fee,
  and a button to mark the card as one the user has. The choice is saved on
  the device with the same storage as the "My cards" page.
*/

(function () {
  const el = Ui.el;
  const loading = document.getElementById("state-loading");
  const errorBox = document.getElementById("state-error");
  const ready = document.getElementById("state-ready");
  const list = document.getElementById("store-cards");
  const chips = document.querySelectorAll("#type-filter .chip");
  const code = new URLSearchParams(location.search).get("code") || "";

  let bank = null;

  function show(name) {
    loading.hidden = name !== "loading";
    errorBox.hidden = name !== "error";
    ready.hidden = name !== "ready";
  }

  function cardItem(card) {
    const item = el("li", "store-card");
    const link = el("a", "store-card-link");
    link.href = "/card.html?id=" + encodeURIComponent(card.id);
    link.appendChild(CardFace.face(card, bank.code, bank.name_ar));
    link.appendChild(el("h2", "store-card-name", card.name_ar));
    link.appendChild(el("p", "store-card-type", CardFace.typeLabel(card)));
    link.appendChild(el("p", "store-card-reward", CardFace.rewardLine(card)));
    const free = !Number(card.annual_fee_sar);
    link.appendChild(el("span", "fee-pill" + (free ? " is-free" : ""), CardFace.feeText(card.annual_fee_sar)));
    item.append(link, Ui.ownButton(card.id));
    return item;
  }

  function render(type) {
    const cards = bank.cards.filter(function (card) { return type === "all" || card.card_type === type; });
    list.replaceChildren.apply(list, cards.map(cardItem));
    if (cards.length === 0) list.appendChild(el("li", "state-text", "لا توجد بطاقات من هذا النوع عند البنك."));
  }

  async function load() {
    show("loading");
    try {
      const banks = await Api.getBanks();
      bank = banks.find(function (b) { return b.code === code; });
      if (!bank) throw new Error("لم نجد هذا البنك.");
      document.title = "بطاقات " + bank.name_ar;
      const title = document.getElementById("bank-title");
      title.textContent = bank.name_ar;
      const logo = Ui.bankLogo(bank.code, "large");
      const head = document.getElementById("bank-head");
      if (logo && !head.querySelector(".bank-logo")) head.prepend(logo);
      document.getElementById("bank-subtitle").textContent =
        bank.cards.length + " بطاقة. اضغط على أي بطاقة لتشوف رسومها وشروطها ومصادرها.";
      // Hide type filters the bank has no cards for.
      chips.forEach(function (chip) {
        const type = chip.dataset.type;
        chip.hidden = type !== "all" && !bank.cards.some(function (c) { return c.card_type === type; });
      });
      render("all");
      show("ready");
    } catch (error) {
      errorBox.querySelector(".state-text").textContent = error.message;
      show("error");
    }
  }

  chips.forEach(function (chip) {
    chip.addEventListener("click", function () {
      chips.forEach(function (other) { other.setAttribute("aria-pressed", String(other === chip)); });
      render(chip.dataset.type);
    });
  });
  document.getElementById("retry-button").addEventListener("click", load);
  load();
})();
