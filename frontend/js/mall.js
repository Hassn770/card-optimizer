/*
  Banks page ("the mall"): one storefront per bank, with how many cards it
  offers and how many of them the user already has.
*/

(function () {
  const el = Ui.el;
  const loading = document.getElementById("state-loading");
  const errorBox = document.getElementById("state-error");
  const grid = document.getElementById("store-grid");

  function show(name) {
    loading.hidden = name !== "loading";
    errorBox.hidden = name !== "error";
    grid.hidden = name !== "ready";
  }

  function cardCount(count) {
    if (count === 1) return "بطاقة واحدة";
    if (count === 2) return "بطاقتان";
    return count + (count <= 10 ? " بطاقات" : " بطاقة");
  }

  function storefront(bank, owned) {
    const item = el("li", "store");
    const link = el("a", "store-link");
    link.href = "/bank.html?code=" + encodeURIComponent(bank.code);

    const logo = Ui.bankLogo(bank.code, "large");
    if (logo) link.appendChild(logo);
    const text = el("div", "store-text");
    const counts = el("p", "store-counts", cardCount(bank.cards.length));
    text.append(el("h2", "store-name", bank.name_ar), counts);

    const mine = bank.cards.filter(function (card) { return owned.has(card.id); }).length;
    if (mine > 0) counts.append(" · ", el("span", "store-owned", "عندك " + mine));
    link.appendChild(text);

    item.appendChild(link);
    return item;
  }

  async function load() {
    show("loading");
    try {
      const banks = (await Api.getBanks()).filter(function (bank) { return bank.cards.length > 0; });
      const owned = new Set(CardStorage.load());
      banks.sort(function (a, b) { return b.cards.length - a.cards.length; });
      grid.replaceChildren.apply(grid, banks.map(function (bank) { return storefront(bank, owned); }));
      show("ready");
    } catch (error) {
      errorBox.querySelector(".state-text").textContent = error.message;
      show("error");
    }
  }

  document.getElementById("retry-button").addEventListener("click", load);
  load();
})();
