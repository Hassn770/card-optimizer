/*
  "What are your points worth?": a number of points and a programme, and the
  riyals they make. On the home page and on the points page; the markup is in
  templates/points-converter.html.
*/

import { at, draw, html, number, readNumber, sar } from "./words.js";

/* The banks' own programmes, for the bars; the airlines' and hotels' are in the list. */
const COMPARED = ["icsab", "jana", "hassad", "ajeeb", "lak", "anb", "ajwaa", "mokafaa", "albilad", "woow", "akthr"];

export function startConverter(catalog, chosen = "mokafaa") {
  const $ = (id) => document.getElementById(id);
  const count = $("points-count"), choice = $("points-program");
  const programs = catalog.programs.filter((program) => program.unit !== "riyal");

  function paint() {
    const program = catalog.program[choice.value];
    const worth = (readNumber(count.value) ?? 0) * program.value;
    draw($("points-worth"), sar(worth, worth < 100 ? 1 : 0));
    $("points-note").textContent = program.note[at] + ".";

    const bars = COMPARED.map((code) => catalog.program[code]).filter(Boolean);
    if (!bars.includes(program)) bars.push(program);
    bars.sort((a, b) => b.value - a.value);
    const longest = bars[0].value;
    draw($("points-bars"), bars.map((bar) => html`<li class="${bar.basis === "estimate" ? "estimate" : ""}"
      ${bar === program ? html`aria-current="true"` : ""} style="--w:${(bar.value / longest).toFixed(3)}">
      <span class="who">${bar.name[at]}</span><span class="bar">${sar(bar.value * 1000, 1)}</span></li>`));
  }

  draw(choice, programs.map((program) => html`<option value="${program.code}">${program.name[at]}</option>`));
  choice.value = catalog.program[chosen] ? chosen : programs[0].code;
  choice.addEventListener("change", paint);
  count.addEventListener("input", paint);
  count.addEventListener("blur", () => { count.value = number(readNumber(count.value) ?? 0); });
  paint();
}
