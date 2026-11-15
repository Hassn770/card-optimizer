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
