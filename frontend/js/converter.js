/*
  "What are your points worth?": a number of points and a programme, and the
  riyals they make. On the home page and on the points page, which arrive with
  one example worked out: templates/points-converter.html.
*/

import { at, draw, html, number, readNumber, sar } from "./words.js";

/* chosen: the programme to start on, when it is not the one in the page */
export function startConverter(catalog, chosen = null) {
  const $ = (id) => document.getElementById(id);
  const count = $("points-count"), choice = $("points-program");
  const compared = [...$("points-bars").children].map((row) => catalog.program[row.dataset.program]);

  function paint() {
    const program = catalog.program[choice.value];
    const worth = (readNumber(count.value) ?? 0) * program.value;
    draw($("points-worth"), sar(worth, worth < 100 ? 1 : 0));
    $("points-note").textContent = program.note[at] + ".";

    const bars = compared.includes(program) ? compared : [...compared, program].sort((a, b) => b.value - a.value);
    draw($("points-bars"), bars.map((bar) => html`<li class="${bar.basis === "estimate" ? "estimate" : ""}"
      ${bar === program ? html`aria-current="true"` : ""} style="--w:${(bar.value / bars[0].value).toFixed(3)}">
      <span class="who">${bar.name[at]}</span><span class="bar">${sar(bar.value * 1000, 1)}</span></li>`));
  }

  if (chosen) choice.value = chosen;
  choice.addEventListener("change", paint);
  count.addEventListener("input", paint);
  count.addEventListener("blur", () => { count.value = number(readNumber(count.value) ?? 0); });
  paint();
}
