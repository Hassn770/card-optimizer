/*
  Small helpers shared by every page, so each one is written once.
*/

const Ui = (function () {
  // Create an element with a class and text in one line.
  // Text always goes in through textContent, never innerHTML, so a name that
  // comes from the server can never run as HTML.
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) setText(node, text);
    return node;
  }

  // "1,725 ريال" or "−300 ريال" anywhere in a text, but not "ريالات".
  const AMOUNT = /(\u2212?\d[\d,.]*) ريال(?![\u0621-\u064a])/;

  // Like textContent, but "1,725 ريال" is shown with the riyal sign: "⃁ 1,725".
  // Every text goes through here, so our code, the server and the card files
  // all keep writing plain words and the sign lives in one place.
  function setText(node, text) {
    if (typeof text !== "string") {
      node.textContent = text;
      return;
    }
    // split() keeps the captured numbers at the odd places.
    node.replaceChildren.apply(node, text.split(AMOUNT).map(function (part, index) {
      return index % 2 ? amount(part) : part;
    }));
  }

  // The central bank's rules: the sign stands to the left of the number, and
  // of its minus, with a space between. dir="ltr" keeps that order inside
  // Arabic text. A screen reader does not know the sign, so it reads the word.
  // Unicode added the sign in 2025; /fonts/riyal.woff2 draws it.
  function amount(digits) {
    const node = document.createElement("bdi");
    node.className = "sar";
    node.dir = "ltr";
    const sign = document.createElement("span");
    sign.setAttribute("aria-hidden", "true");
    sign.textContent = "\u20c1\u00a0";
    const word = document.createElement("span");
    word.className = "visually-hidden";
    word.textContent = " ريال";
    node.append(sign, digits, word);
    return node;
  }

  // The banks' own logos, in /img/banks (sources in docs/bank_logos.md).
  const BANK_LOGOS = {
    RAJHI: "rajhi.svg", SNB: "snb.svg", RIYAD: "riyad.svg", SAB: "sab.svg", ANB: "anb.png",
    ALINMA: "alinma.svg", SAIB: "saib.svg", STCBANK: "stcbank.png", ALBILAD: "albilad.png",
    ALJAZIRA: "aljazira.webp", BSF: "bsf.svg", GIB: "gib.svg", D360: "d360.png", VISION: "vision.svg",
  };

  // A bank's logo on a light tile, or null when we have no file for it. The
  // bank's name is always written next to it, so the image has an empty alt.
  // size: "small", "large" or nothing for the normal one.
  function bankLogo(code, size) {
    const file = BANK_LOGOS[code];
    if (!file) return null;
    const tile = el("span", "bank-logo" + (size ? " bank-logo-" + size : "") +
      (code === "ALINMA" ? " bank-logo-alinma" : ""));
    const image = el("img");
    image.src = "/img/banks/" + file;
    image.alt = "";
    image.decoding = "async";
    // A missing file must not leave an empty box.
    image.addEventListener("error", function () { tile.remove(); });
    tile.appendChild(image);
    return tile;
  }

  // Text with the bank's small logo in front of it.
  function withLogo(tag, className, code, text) {
    const node = el(tag, className + " has-bank-logo");
    const logo = bankLogo(code, "small");
    if (logo) node.appendChild(logo);
    node.appendChild(el("span", "", text));
    return node;
  }

  // "200.00" -> "200 ريال", "1725" -> "1,725 ريال", -300 -> "−300 ريال".
  // el() and setText() turn the word into the riyal sign.
  function money(value) {
    const number = Number(value);
    const digits = Math.abs(number).toLocaleString("en-US", { maximumFractionDigits: 2 });
    return (number < 0 ? "\u2212" : "") + digits + " ريال";
  }

  // "5.00" -> "5%", "2.50" -> "2.5%"
  function percent(value) {
    return Number(value) + "%";
  }

  // "2026-12-31" -> "31 ديسمبر 2026". Falls back to the raw text.
  function formatDate(isoDate) {
    const parts = String(isoDate).split("-").map(Number);
    if (parts.length !== 3 || parts.some(Number.isNaN)) return isoDate;
    try {
      return new Date(parts[0], parts[1] - 1, parts[2]).toLocaleDateString(
        "ar-u-ca-gregory-nu-latn",
        { day: "numeric", month: "long", year: "numeric" }
      );
    } catch (error) {
      return isoDate;
    }
  }

  // Accept Arabic-Indic digits and the Arabic decimal mark, as a phone
  // keyboard set to Arabic types them. Returns a string such as "250.5",
  // or null if the text is not a valid amount. Zero is allowed here; pages
  // that need more than zero check that themselves.
  function parseAmount(text) {
    const western = text
      .trim()
      .replace(/[٠-٩]/g, function (digit) { return String("٠١٢٣٤٥٦٧٨٩".indexOf(digit)); })
      .replace(/[٫,]/g, ".");
    if (!/^\d{1,7}(\.\d{1,2})?$/.test(western)) return null;
    return western;
  }

  // One line saying where a fact came from and when we last checked it:
  // "المصدر: example.com · آخر تحقق: 15 نوفمبر 2026"
  function sourceLine(fact) {
    const line = el("p", "source", "المصدر: ");
    let url = null;
    try {
      url = new URL(fact.source_url);
    } catch (error) {
      // not a valid address
    }
    // Only real web links become clickable. This blocks "javascript:" links.
    if (url && (url.protocol === "https:" || url.protocol === "http:")) {
      const link = el("a", "source-link", url.hostname);
      link.href = url.href;
      link.target = "_blank";
      link.rel = "noopener noreferrer"; // the bank's site learns nothing about ours
      line.appendChild(link);
    } else {
      line.appendChild(document.createTextNode("غير متوفر"));
    }
    line.appendChild(
      document.createTextNode(" · آخر تحقق: " + formatDate(fact.verified_at))
    );
    return line;
  }

  // The user's cards that still exist on the server, as [{ card, bank }]. A
  // card that was removed from the database is dropped from the device too.
  // Makes no request when nothing is saved. Throws if the server is unreachable.
  async function loadMyCards() {
    const saved = CardStorage.load();
    if (saved.length === 0) return [];

    const byId = new Map();
    (await Api.getBanks()).forEach(function (bank) {
      bank.cards.forEach(function (card) { byId.set(card.id, { card: card, bank: bank }); });
    });
    const valid = saved.filter(function (id) { return byId.has(id); });
    if (valid.length !== saved.length) {
      CardStorage.save(valid);
    }
    return valid.map(function (id) { return byId.get(id); });
  }

  async function loadMyCardIds() {
    return (await loadMyCards()).map(function (entry) { return entry.card.id; });
  }

  // "I have this card": saved on the device like the "my cards" page does.
  function ownButton(cardId) {
    const button = el("button", "button own-button");
    button.type = "button";
    function paint() {
      const has = CardStorage.load().includes(cardId);
      button.textContent = has ? "✓ عندي" : "عندي هذه البطاقة";
      button.classList.toggle("button-outline", !has);
      button.setAttribute("aria-pressed", String(has));
    }
    button.addEventListener("click", function () {
      const ids = CardStorage.load();
      CardStorage.save(ids.includes(cardId)
        ? ids.filter(function (id) { return id !== cardId; })
        : ids.concat(cardId));
      paint();
    });
    paint();
    return button;
  }

  return {
    el: el,
    bankLogo: bankLogo,
    withLogo: withLogo,
    setText: setText,
    money: money,
    percent: percent,
    formatDate: formatDate,
    parseAmount: parseAmount,
    sourceLine: sourceLine,
    loadMyCards: loadMyCards,
    loadMyCardIds: loadMyCardIds,
    ownButton: ownButton,
  };
})();

/*
  The offers tab appears only when an approved offer fits the user's cards, so
  nobody opens an empty page.
*/
(function () {
  const tab = document.getElementById("offers-tab");
  const ids = tab ? CardStorage.load() : [];
  if (ids.length === 0) return;
  Api.getOffers(ids)
    .then(function (offers) { tab.hidden = offers.length === 0; })
    .catch(function () {}); // the tab simply stays hidden
})();

/*
  Usage counter: tells the server "a page was opened" and nothing else. No
  cookie, no id, no address: the server adds one to today's count for that
  page name. Used to report real numbers (visits, recommendations).
*/
(function () {
  const name = location.pathname.replace(/^\/|\.html$/g, "") || "home";
  if (name === "admin" || name === "index") return;
  const body = new Blob([JSON.stringify({ page: name })], { type: "application/json" });
  try {
    if (!navigator.sendBeacon || !navigator.sendBeacon("/api/usage", body)) {
      fetch("/api/usage", { method: "POST", body: body, keepalive: true }).catch(function () {});
    }
  } catch (error) {
    // counting must never break the page
  }
})();
