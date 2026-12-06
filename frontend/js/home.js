/*
  Home page: every card in the database as a scrollable row of tiles, with
  quick filters. The category tiles below it are plain links to the compare
  page and need no JavaScript.
*/

(function () {
  const el = Ui.el;
  const loading = document.getElementById("state-loading");
  const errorBox = document.getElementById("state-error");
  const carousel = document.getElementById("carousel");
  const chips = document.querySelectorAll(".chip[data-filter]");

  let allCards = []; // [{ card, bank }]

  function show(name) {
    loading.hidden = name !== "loading";
    errorBox.hidden = name !== "error";
    carousel.hidden = name !== "ready";
  }

  function tile(entry) {
    const card = entry.card;
    const bank = entry.bank;
    const item = el("li", "offer-tile");
    const link = el("a", "offer-link");
    link.href = "/card.html?id=" + encodeURIComponent(card.id);

    link.appendChild(CardFace.face(card, bank.code, bank.name_ar));
    link.appendChild(el("h3", "offer-name", card.name_ar));
    link.appendChild(el("p", "offer-bank", bank.name_ar));

    const facts = el("dl", "offer-facts");
    addFact(facts, "نوع البطاقة", CardFace.typeLabel(card));
    addFact(facts, "المكافأة", CardFace.rewardLine(card));
    const fee = addFact(facts, "الرسوم", CardFace.feeText(card.annual_fee_sar));
    if (!Number(card.annual_fee_sar)) fee.classList.add("is-free");
    link.appendChild(facts);

    item.appendChild(link);
    return item;
  }

  function addFact(list, label, value) {
    const row = el("div", "offer-fact");
    const dd = el("dd", "", value);
    row.append(el("dt", "", label + ":"), dd);
    list.appendChild(row);
    return dd;
  }

  function matches(filter, card) {
    if (filter === "cashback") return card.reward_type !== "points";
    if (filter === "points") return card.reward_type === "points";
    if (filter === "free") return !Number(card.annual_fee_sar);
    return true;
  }

  function render(filter) {
    const list = allCards.filter(function (entry) { return matches(filter, entry.card); });
    carousel.replaceChildren.apply(carousel, list.map(tile));
    carousel.scrollTo({ left: 0 });
  }

  // Best headline rate first, so the row opens with the strongest offers.
  function sortCards(banks) {
    const list = [];
    banks.forEach(function (bank) {
      bank.cards.forEach(function (card) { list.push({ card: card, bank: bank }); });
    });
    list.sort(function (a, b) {
      return Number(b.card.best_rate_percent) - Number(a.card.best_rate_percent) ||
        Number(a.card.annual_fee_sar) - Number(b.card.annual_fee_sar);
    });
    return list;
  }

  async function load() {
    show("loading");
    try {
      allCards = sortCards(await Api.getBanks());
      render("all");
      show("ready");
    } catch (error) {
      show("error");
    }
  }

  chips.forEach(function (chip) {
    chip.addEventListener("click", function () {
      chips.forEach(function (other) { other.setAttribute("aria-pressed", String(other === chip)); });
      render(chip.dataset.filter);
    });
  });

  // One "page" of tiles per press. In RTL the row scrolls toward negative
  // left values, so "next" moves left.
  function scrollPage(direction) {
    carousel.scrollBy({ left: direction * carousel.clientWidth * 0.9, behavior: "smooth" });
  }
  document.getElementById("carousel-prev").addEventListener("click", function () { scrollPage(1); });
  document.getElementById("carousel-next").addEventListener("click", function () { scrollPage(-1); });
  document.getElementById("retry-button").addEventListener("click", load);

  load();
})();
