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

    // The headline number, set large: the one thing people compare first.
    const rate = Number(card.best_rate_percent);
    const points = card.best_points_per_sar != null && !rate ? Number(card.best_points_per_sar) : null;
    const headline = el("div", "offer-rate");
    if (card.reward_type === "none") {
      headline.append(el("span", "offer-rate-label", "بدون كاش باك أو نقاط"));
    } else {
      headline.append(
        el("span", "offer-rate-upto", "حتى"),
        el("span", "offer-rate-num", points !== null ? String(Math.round(points * 100) / 100) : (rate ? rate + "%" : "0%")),
        el("span", "offer-rate-label", points !== null ? CardFace.unitOf(card) + " لكل ريال" : rewardWhere(card))
      );
    }
    link.appendChild(headline);

    link.appendChild(el("h3", "offer-name", card.name_ar));
    link.appendChild(el("p", "offer-bank", bank.name_ar + " · " + CardFace.typeLabel(card)));

    const free = !Number(card.annual_fee_sar);
    link.appendChild(el("span", "fee-pill" + (free ? " is-free" : ""), CardFace.feeText(card.annual_fee_sar)));

    item.appendChild(link);
    return item;
  }

  // Shop names come in English from the bank's terms; mixed with Arabic they
  // render out of order, so the few we show get their Arabic names.
  const SHOP_NAMES_AR = { Noon: "نون", Namshi: "نمشي" };
  function arabicShopNames(text) {
    return text.replace(/[A-Za-z]+/g, function (word) { return SHOP_NAMES_AR[word] || word; });
  }

  // "كاش باك على وقود", "نقاط على مشتريات دولية"
  function rewardWhere(card) {
    const kind = card.reward_type === "points" ? "قيمة نقاط" : "كاش باك";
    const where = card.best_rate_category_ar
      ? "على " + arabicShopNames(card.best_rate_category_ar)
      : "على كل المشتريات";
    return kind + " " + where;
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
      const banks = await Api.getBanks();
      allCards = sortCards(banks);
      const bankCount = banks.filter(function (b) { return b.cards.length > 0; }).length;
      document.getElementById("hero-count").textContent =
        allCards.length + " بطاقة من " + bankCount + " بنكاً سعودياً، وكل رقم معه مصدره";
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

  // ------------------------------------------------- hero calculator

  const calcRange = document.getElementById("calc-range");
  const calcAmount = document.getElementById("calc-amount");
  const calcResults = document.getElementById("calc-results");
  const calcMore = document.getElementById("calc-more");
  const calcChips = document.querySelectorAll(".chip[data-calc]");
  let calcCategory = "groceries";
  let calcTimer = null;
  let calcNumber = 0; // ignore answers that arrive after a newer request

  function calcRow(result, index) {
    const row = el("li", "calc-row" + (index === 0 ? " is-best" : ""));
    const link = el("a", "calc-link");
    link.href = "/card.html?id=" + encodeURIComponent(result.card_id);
    const text = el("span", "calc-card");
    text.append(el("span", "calc-name", result.card_name_ar), Ui.withLogo("span", "calc-bank", result.bank_code, result.bank_name_ar));
    const net = el("span", "calc-net");
    net.append(el("b", "", CardFace.formatSar(result.yearly_net_sar)), el("small", "", "صافي في السنة"));
    link.append(el("span", "calc-rank", String(index + 1)), text, net);
    row.appendChild(link);
    return row;
  }

  async function runCalc() {
    const amount = calcRange.value;
    calcAmount.textContent = Number(amount).toLocaleString("en-US");
    calcMore.href = "/compare.html?category=" + calcCategory + "&monthly=" + amount;
    const number = ++calcNumber;
    try {
      const data = await Api.compare(calcCategory, amount);
      if (number !== calcNumber) return;
      calcResults.replaceChildren.apply(calcResults, data.results.slice(0, 3).map(calcRow));
    } catch (error) {
      if (number !== calcNumber) return;
      calcResults.replaceChildren(el("li", "calc-error", error.message));
    }
  }

  calcRange.addEventListener("input", function () {
    calcAmount.textContent = Number(calcRange.value).toLocaleString("en-US");
    clearTimeout(calcTimer);
    calcTimer = setTimeout(runCalc, 180);
  });
  calcChips.forEach(function (chip) {
    chip.addEventListener("click", function () {
      calcChips.forEach(function (other) { other.setAttribute("aria-pressed", String(other === chip)); });
      calcCategory = chip.dataset.calc;
      runCalc();
    });
  });
  runCalc();

  // ------------------------------------ best card per need, fee traps

  const NEEDS_MONTHLY = 2000;

  async function loadNeeds() {
    const slots = document.querySelectorAll("[data-best-for]");
    await Promise.all(Array.prototype.map.call(slots, async function (slot) {
      try {
        const data = await Api.compare(slot.dataset.bestFor, NEEDS_MONTHLY);
        const best = data.results[0];
        if (!best || Number(best.yearly_net_sar) <= 0) {
          // Say it plainly: an empty box would look like a loading bug.
          slot.replaceChildren(
            el("span", "best-label", "الأفضل الآن"),
            el("span", "best-card-name", "ولا بطاقة تربّحك هنا بعد الرسوم ورسوم العملة")
          );
          slot.classList.add("is-none");
          return;
        }
        slot.replaceChildren(
          el("span", "best-label", "الأفضل الآن"),
          el("span", "best-card-name", best.card_name_ar),
          el("span", "best-card-net", "+" + CardFace.formatSar(best.yearly_net_sar) + " في السنة")
        );
        if (slot.dataset.bestFor === "groceries") renderTraps(data.results);
      } catch (error) {
        // The tile still works as a link without the number.
      }
    }));
  }

  function renderTraps(results) {
    const losers = results
      .filter(function (r) { return Number(r.yearly_net_sar) < 0; })
      .sort(function (a, b) { return Number(a.yearly_net_sar) - Number(b.yearly_net_sar); })
      .slice(0, 3);
    if (losers.length === 0) return;
    const list = document.getElementById("trap-list");
    list.replaceChildren.apply(list, losers.map(function (r) {
      const item = el("li", "trap-row");
      const link = el("a", "trap-link");
      link.href = "/card.html?id=" + encodeURIComponent(r.card_id);
      const text = el("span", "trap-card");
      text.append(
        el("span", "trap-name", r.card_name_ar),
        el("span", "trap-detail", "رسوم " + CardFace.formatSar(r.annual_fee_sar) +
          " مقابل " + CardFace.formatSar(Number(r.monthly_return_sar) * 12) + " مكافأة")
      );
      link.append(text, el("span", "trap-loss", CardFace.formatSar(r.yearly_net_sar)));
      item.appendChild(link);
      return item;
    }));
    document.getElementById("trap-section").hidden = false;
  }

  loadNeeds();
})();
