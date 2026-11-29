/*
  The user's selected cards, kept on their own device in localStorage.

  Nothing here is sent anywhere. We store only the ids of card products
  (for example [3, 7]), never a card number.

  localStorage can fail in three ways, and each is handled so a failure can
  never break the page:
    1. It is unavailable (some private modes, or blocked by settings):
       reading or writing throws. We fall back to a variable in memory.
    2. It is full: writing throws. Same fallback.
    3. The stored text is not what we expect (edited by hand, written by an
       older version, or corrupted). We ignore it and start with no cards.
*/

const CardStorage = (function () {
  // The "v1" lets a future version change the format without misreading old data.
  const KEY = "cardOptimizer.myCards.v1";

  let memoryFallback = [];
  let persistent = true; // false once localStorage has failed

  // Keep only real card ids: whole positive numbers, each once.
  function clean(value) {
    if (!Array.isArray(value)) {
      return [];
    }
    const ids = value.filter(function (id) {
      return Number.isInteger(id) && id > 0;
    });
    return Array.from(new Set(ids));
  }

  function load() {
    try {
      const raw = window.localStorage.getItem(KEY);
      if (raw === null) {
        return []; // first visit
      }
      return clean(JSON.parse(raw)); // JSON.parse throws on corrupted text
    } catch (error) {
      persistent = false;
      return memoryFallback.slice();
    }
  }

  // Returns true if the selection really reached the device's storage.
  function save(ids) {
    const cleaned = clean(ids);
    memoryFallback = cleaned;
    try {
      window.localStorage.setItem(KEY, JSON.stringify(cleaned));
      persistent = true;
    } catch (error) {
      persistent = false;
    }
    return persistent;
  }

  // Probe once, so the page can warn the user before they pick anything.
  function isAvailable() {
    try {
      const probe = "cardOptimizer.probe";
      window.localStorage.setItem(probe, "1");
      window.localStorage.removeItem(probe);
      return true;
    } catch (error) {
      return false;
    }
  }

  return { load: load, save: save, isAvailable: isAvailable };
})();

/*
  A random id for this browser, used only so one device counts as one vote when
  the user corrects a merchant's category. It says nothing about the person:
  it is not a name, a phone number or a fingerprint, and clearing the browser
  data replaces it with a new one.
*/
const DeviceId = (function () {
  const KEY = "cardOptimizer.deviceId.v1";
  let memoryId = null; // used when localStorage is unavailable

  function create() {
    if (window.crypto && typeof window.crypto.randomUUID === "function") {
      return window.crypto.randomUUID();
    }
    // Older browsers: 16 random bytes written as 32 hex characters.
    const bytes = new Uint8Array(16);
    window.crypto.getRandomValues(bytes);
    return Array.from(bytes, function (byte) {
      return byte.toString(16).padStart(2, "0");
    }).join("");
  }

  function get() {
    try {
      const saved = window.localStorage.getItem(KEY);
      if (typeof saved === "string" && saved.length >= 16 && saved.length <= 100) {
        return saved;
      }
      const fresh = create();
      window.localStorage.setItem(KEY, fresh);
      return fresh;
    } catch (error) {
      if (memoryId === null) {
        memoryId = create();
      }
      return memoryId;
    }
  }

  return { get: get };
})();

/*
  What the user paid with each card this month, so the monthly caps and the
  minimum-spend conditions are counted. Recorded only when the user taps
  "دفعت بهذه البطاقة" after a recommendation, and kept on this device only.

  Shape: { month: "2026-11", byCard: { "3": { "dining": 120.5 } } }.
  A new calendar month starts from zero. Some banks count from the statement
  date instead of the 1st, so near the start of a month this is approximate.
*/
const MonthlySpend = (function () {
  const KEY = "cardOptimizer.monthlySpend.v1";
  let memory = null;

  function currentMonth() {
    const now = new Date();
    return now.getFullYear() + "-" + String(now.getMonth() + 1).padStart(2, "0");
  }

  function empty() {
    return { month: currentMonth(), byCard: {} };
  }

  function read() {
    let data = memory;
    try {
      const raw = window.localStorage.getItem(KEY);
      if (raw !== null) data = JSON.parse(raw);
    } catch (error) {
      // unavailable or corrupted: fall back to the copy in memory
    }
    if (!data || typeof data !== "object" || data.month !== currentMonth() ||
        typeof data.byCard !== "object" || data.byCard === null) {
      return empty();
    }
    return data;
  }

  function write(data) {
    memory = data;
    try {
      window.localStorage.setItem(KEY, JSON.stringify(data));
    } catch (error) {
      // the copy in memory is kept for this visit
    }
  }

  function round2(value) {
    return Math.round(value * 100) / 100;
  }

  // { cardId: { category: "amount" } } for the given cards, ready for the API.
  function forCards(cardIds) {
    const data = read();
    const out = {};
    cardIds.forEach(function (id) {
      const byCategory = data.byCard[String(id)];
      if (!byCategory) return;
      const clean = {};
      Object.keys(byCategory).forEach(function (code) {
        const amount = Number(byCategory[code]);
        if (Number.isFinite(amount) && amount > 0) clean[code] = round2(amount).toFixed(2);
      });
      if (Object.keys(clean).length > 0) out[String(id)] = clean;
    });
    return out;
  }

  function add(cardId, category, amount) {
    const data = read();
    const key = String(cardId);
    const byCategory = data.byCard[key] || {};
    byCategory[category] = round2((Number(byCategory[category]) || 0) + Number(amount));
    data.byCard[key] = byCategory;
    write(data);
  }

  function cardTotal(cardId) {
    const byCategory = read().byCard[String(cardId)] || {};
    return round2(Object.keys(byCategory).reduce(function (sum, code) {
      return sum + (Number(byCategory[code]) || 0);
    }, 0));
  }

  function grandTotal(cardIds) {
    return round2(cardIds.reduce(function (sum, id) { return sum + cardTotal(id); }, 0));
  }

  function reset() {
    write(empty());
  }

  return { forCards: forCards, add: add, cardTotal: cardTotal, grandTotal: grandTotal, reset: reset };
})();
