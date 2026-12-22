/*
  Home page: the calculator with the winning card's picture beside it, the
  best card per kind of spending, every card as a scrollable row, and the
  cards whose fee is bigger than what they return.
*/

(function () {
  const el = Ui.el;
  const loading = document.getElementById("state-loading");
  const errorBox = document.getElementById("state-error");
  const carousel = document.getElementById("carousel");
  const chips = document.querySelectorAll(".chip[data-filter]");

  let allCards = []; // [{ card, bank }]

  // The compare answers name a card by id; its picture comes from this list.
  // Without the list the numbers still show, only the pictures are missing.
  let banksLoading = Api.getBanks();
  async function entryOf(cardId) {
    try { await banksLoading; } catch (error) { return undefined; }
    return allCards.find(function (entry) { return entry.card.id === cardId; });
  }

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
        el("span", "offer-rate-upto", "حتى "),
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

  function render(filter) {
    const list = allCards.filter(function (entry) { return CardFace.matches(filter, entry.card); });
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

  function showCards(banks) {
    allCards = sortCards(banks);
    const bankCount = banks.filter(function (b) { return b.cards.length > 0; }).length;
    document.getElementById("cards-count").textContent =
      allCards.length + " بطاقة من " + bankCount + " بنكاً، مرتبة من أعلى نسبة معلنة. اضغط أي بطاقة لتشوف شروطها ومصادرها.";
    render("all");
  }

  async function load() {
    show("loading");
    try {
      await banksLoading;
      show("ready");
    } catch (error) {
      show("error");
    }
  }

  // The list is filled as part of the request itself, so whoever waits for
  // the request finds the cards ready.
  function track(request) {
    banksLoading = request.then(showCards);
    banksLoading.catch(function () {}); // load() shows the error
  }
  track(banksLoading);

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
  document.getElementById("retry-button").addEventListener("click", function () {
    track(Api.getBanks());
    load();
  });

  load();

  // ------------------------------------------------- hero calculator

  const calcRange = document.getElementById("calc-range");
  const calcAmount = document.getElementById("calc-amount");
  const calcMore = document.getElementById("calc-more");
  const calcChips = document.querySelectorAll(".chip[data-calc]");
  const stageBody = document.getElementById("stage-body");
  let calcCategory = "groceries";
  let calcTimer = null;
  let calcNumber = 0; // ignore answers that arrive after a newer request
  let winnerId = null;

  function cardHref(cardId) {
    return "/card.html?id=" + encodeURIComponent(cardId);
  }

  function paintAmount() {
    const range = calcRange;
    calcAmount.textContent = Number(range.value).toLocaleString("en-US");
    range.style.setProperty("--fill", ((range.value - range.min) / (range.max - range.min)) * 100 + "%");
  }

  // The winner: its picture, what it returns in a year, then its name.
  function winner(result, entry) {
    const link = el("a", "stage-link");
    link.href = cardHref(result.card_id);
    const photo = el("div", "stage-photo" + (result.card_id !== winnerId ? " is-new" : ""));
    winnerId = result.card_id;
    if (entry) {
      photo.appendChild(CardFace.face(entry.card, entry.bank.code, entry.bank.name_ar));
      const image = photo.querySelector("img");
      if (image) image.loading = "eager"; // it is the first thing on the page
    }
    const net = el("span", "stage-net", CardFace.formatSar(result.yearly_net_sar).replace(" ر.س", " "));
    net.appendChild(el("small", "", "ر.س"));
    const text = el("div", "stage-text");
    text.append(
      net,
      el("span", "stage-caption", "صافي في السنة بعد الرسوم"),
      el("span", "stage-name", result.card_name_ar),
      el("span", "stage-bank", result.bank_name_ar)
    );
    link.append(photo, text);
    return link;
  }

  function runner(result, entry) {
    const item = el("li");
    const link = el("a", "runner-link");
    link.href = cardHref(result.card_id);
    link.append(CardFace.thumb(entry), el("span", "runner-name", result.card_name_ar),
      el("span", "runner-net", CardFace.formatSar(result.yearly_net_sar)));
    item.appendChild(link);
    return item;
  }

  async function runCalc() {
    const amount = calcRange.value;
    calcMore.href = "/compare.html?category=" + calcCategory + "&monthly=" + amount;
    const number = ++calcNumber;
    stageBody.setAttribute("aria-busy", "true");
    try {
      const data = await Api.compare(calcCategory, amount);
      const top = data.results.slice(0, 3).filter(function (r) { return Number(r.yearly_net_sar) > 0; });
      const entries = await Promise.all(top.map(function (r) { return entryOf(r.card_id); }));
      if (number !== calcNumber) return;
      if (top.length === 0) {
        winnerId = null;
        stageBody.replaceChildren(el("p", "stage-none", "ولا بطاقة تربّحك هنا بعد رسومها ورسوم العملة."));
      } else {
        const others = el("ol", "runners");
        others.start = 2;
        top.slice(1).forEach(function (r, i) { others.appendChild(runner(r, entries[i + 1])); });
        stageBody.replaceChildren(winner(top[0], entries[0]));
        if (top.length > 1) stageBody.appendChild(others);
      }
    } catch (error) {
      if (number !== calcNumber) return;
      winnerId = null;
      stageBody.replaceChildren(el("p", "stage-none", error.message));
    }
    stageBody.removeAttribute("aria-busy");
  }

  calcRange.addEventListener("input", function () {
    paintAmount();
    stageBody.setAttribute("aria-busy", "true");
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
  paintAmount();
  runCalc();

  // ------------------------------------ best card per need, fee traps

  const NEEDS_MONTHLY = 2000;

  async function loadNeeds() {
    const rows = document.querySelectorAll("[data-best-for]");
    await Promise.all(Array.prototype.map.call(rows, async function (row) {
      const name = row.querySelector(".need-card");
      try {
        const data = await Api.compare(row.dataset.bestFor, NEEDS_MONTHLY);
        const best = data.results[0];
        if (!best || Number(best.yearly_net_sar) <= 0) {
          // Say it plainly: an empty line would look like a loading bug.
          name.textContent = "ولا بطاقة تربّحك هنا بعد الرسوم";
          return;
        }
        name.textContent = best.card_name_ar;
        const net = row.querySelector(".need-net");
        net.replaceChildren(CardFace.formatSar(best.yearly_net_sar), el("small", "", "في السنة"));
        if (row.dataset.bestFor === "groceries") renderTraps(data.results);
        row.querySelector(".thumb").replaceWith(CardFace.thumb(await entryOf(best.card_id)));
      } catch (error) {
        // The row still works as a link without the number.
      }
    }));
  }

  // Only cards whose return we can count in riyals. A miles card with no
  // published point value would show as "returns 0", which is not true.
  async function renderTraps(results) {
    const losers = results
      .filter(function (r) { return Number(r.monthly_return_sar) > 0 && Number(r.yearly_net_sar) < 0; })
      .sort(function (a, b) { return Number(a.yearly_net_sar) - Number(b.yearly_net_sar); })
      .slice(0, 3);
    if (losers.length === 0) return;
    const entries = await Promise.all(losers.map(function (r) { return entryOf(r.card_id); }));
    const list = document.getElementById("trap-list");
    list.replaceChildren.apply(list, losers.map(function (r, index) {
      const item = el("li", "trap-row");
      const link = el("a", "trap-link");
      link.href = cardHref(r.card_id);
      const text = el("span", "trap-card");
      text.append(
        el("span", "trap-name", r.card_name_ar),
        el("span", "trap-detail", "رسومها " + CardFace.formatSar(r.annual_fee_sar) +
          " وترجّع " + CardFace.formatSar(Number(r.monthly_return_sar) * 12))
      );
      link.append(CardFace.thumb(entries[index]), text, el("span", "trap-loss", CardFace.formatSar(r.yearly_net_sar)));
      item.appendChild(link);
      return item;
    }));
    document.getElementById("trap-section").hidden = false;
  }

  loadNeeds();
})();
