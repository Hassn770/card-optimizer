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
  };
})();
