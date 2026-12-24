/*
  Runs before the page is painted, so nobody sees a light page flash first when
  they chose dark, or "Sign in" when they are signed in.
*/
(function () {
  const root = document.documentElement;
  let saved = null;
  try {
    saved = localStorage.getItem("bc.theme");
    if (localStorage.getItem("bc.signedIn")) root.dataset.signedIn = "";
  } catch (error) {
    // storage is blocked: follow the device
  }
  const device = matchMedia("(prefers-color-scheme: dark)");
  const paint = () => {
    root.dataset.theme = saved || (device.matches ? "dark" : "light");
    document.querySelector("meta[name=theme-color]").content =
      root.dataset.theme === "dark" ? "#0d1922" : "#d3e1e2";
  };
  paint();
  device.addEventListener("change", paint);
  window.setTheme = (theme) => {
    saved = theme;
    paint();
    try {
      localStorage.setItem("bc.theme", theme);
    } catch (error) {
      // it still holds for this page
    }
  };
})();
