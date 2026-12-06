/*
  The one place that talks to the backend. Pages call Api.getBanks() and never
  write fetch() themselves, so the address and the error handling live here.
*/

const Api = (function () {
  const TIMEOUT_MS = 10000;

  // Fetch JSON, and turn every kind of failure into a thrown Error with an
  // Arabic message the page can show as it is.
  async function request(path, options) {
    // AbortController cancels the request if the network hangs; without it a
    // dead connection would leave the loading state on screen forever.
    const controller = new AbortController();
    const timer = setTimeout(function () { controller.abort(); }, TIMEOUT_MS);

    let response;
    try {
      response = await fetch(path, Object.assign({ signal: controller.signal }, options));
    } catch (error) {
      throw new Error("تعذّر الاتصال بالخادم. تحقق من اتصالك بالإنترنت.");
    } finally {
      clearTimeout(timer);
    }

    let body = null;
    try {
      body = await response.json();
    } catch (error) {
      // Not JSON (for example an HTML error page from a proxy).
    }

    if (!response.ok) {
      // Our API puts its Arabic message in "detail".
      const message = body && typeof body.detail === "string"
        ? body.detail
        : "حدث خطأ غير متوقع. حاول مرة أخرى.";
      throw new Error(message);
    }
    return body;
  }

  return {
    getBanks: function () {
      return request("/api/banks");
    },

    getCard: function (cardId) {
      return request("/api/cards/" + encodeURIComponent(cardId));
    },

    // monthlySpending is { categoryCode: "amount" }.
    savings: function (cardIds, monthlySpending) {
      return postJson("/api/savings", {
        card_ids: cardIds,
        monthly_spending: monthlySpending,
      });
    },

    // Every card ranked for one category and a monthly spend.
    compare: function (categoryCode, monthlySar) {
      return request(
        "/api/compare?category=" + encodeURIComponent(categoryCode) +
        "&monthly_sar=" + encodeURIComponent(monthlySar)
      );
    },

    getCategories: function () {
      return request("/api/categories");
    },

    searchMerchants: function (query) {
      // encodeURIComponent makes Arabic letters and "&" safe inside a URL.
      return request("/api/merchants/search?limit=5&q=" + encodeURIComponent(query));
    },

    // merchantId is null when the merchant is not in our list.
    // spentThisMonth is { cardId: { categoryCode: "amount" } }.
    recommend: function (merchantId, amount, cardIds, spentThisMonth, isInternational) {
      return postJson("/api/recommendations", {
        merchant_id: merchantId,
        amount_sar: amount,
        card_ids: cardIds,
        is_international: Boolean(isInternational),
        spent_this_month: spentThisMonth || {},
      });
    },

    sendCorrection: function (merchantId, categoryCode, deviceId) {
      return postJson("/api/merchants/" + merchantId + "/corrections", {
        category_code: categoryCode,
        device_id: deviceId,
      });
    },
  };

  function postJson(path, data) {
    return request(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
  }
})();
