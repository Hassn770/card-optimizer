/*
  The message at the bottom of the page, for something that just happened. With
  an action, { label, run }, it also has a button, such as "Undo".
*/

import { draw, html } from "./words.js";

let hiding;

export function notify(text, action = null) {
  const box = document.getElementById("notice");
  const hide = () => box.classList.remove("shown");
  draw(box, html`<span>${text}</span>${action && html`<button type="button">${action.label}</button>`}`);
  box.querySelector("button")?.addEventListener("click", () => { hide(); action.run(); });
  box.classList.add("shown");
  clearTimeout(hiding);
  hiding = setTimeout(hide, 7000);
}
