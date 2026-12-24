/*
  The wallet: it opens, cards come out of it, and one can be pulled out to read
  what it pays. The same wallet is on the home page (the best cards) and on "my
  cards" (theirs).

  Its parts are in templates/wallet.html. The page hands over entries,
  { card, bank, over, label }, the first one being the card in the middle:
    over    what stands above the card
    label   what a screen reader hears for it
    slip    () => what the pocket says once the card is pulled out
*/

import { face } from "./face.js";
import { at, draw, html, say } from "./words.js";

const calm = matchMedia("(prefers-reduced-motion: reduce)");
const phone = matchMedia("(max-width: 819px)");
const RATIO = 1.585; // of a bank card

/* Where each card stands in the fan: x in card widths, y in card heights, tilt
   in degrees, and x of the number above it, over the part that is not covered. */
const FAN = {
  5: [[0, -0.9, 0, 0], [0.56, -0.8, 7, 0.79], [-0.56, -0.8, -7, -0.79],
    [1.06, -0.64, 13, 1.31], [-1.06, -0.64, -13, -1.31]],
  3: [[0, -0.9, 0, 0], [0.5, -0.75, 7, 0.77], [-0.5, -0.75, -7, -0.77]],
};
const toward = at ? -1 : 1; // the second card goes to the side reading starts from
const later = (run, ms) => (calm.matches || ms === 0 ? run() : setTimeout(run, ms));

/* floor(entry): what stands on both sides of the snap, for the card that is
   pulled out or for none (null). A [data-put-back] in it returns the card. */
export function createWallet({ floor }) {
  const wallet = document.getElementById("wallet");
  const deck = document.getElementById("deck");
  const snap = document.getElementById("snap");
  const front = document.getElementById("face-front");
  const slip = document.getElementById("face-card");

  const shown = new Map(); // card id -> { node, slot, entry }
  let entries = [];
  let held = null; // the id of the card pulled out
  let dragged = false;

  const slots = () => (phone.matches ? 3 : 5);
  const isOpen = () => wallet.dataset.state === "open";

  /* mode: "in" the pocket, "out" in the fan, "held", or "aside" while another is held */
  function place({ node, slot }, mode) {
    const width = node.offsetWidth, height = width / RATIO;
    const [x, y, tilt, numberAt] = FAN[slots()][slot].map((part, i) => (i === 1 ? part : part * toward));
    let left = x * width, top = y * height, turn = tilt, scale = 1;
    if (mode === "in") { left *= 0.35; top = 26; turn = 0; }
    if (mode === "held") { left = 0; top = -height * 1.16; turn = 0; scale = 1.15; }
    if (mode === "aside") top += height * 0.34;
    const [rise, fan, over] = ["rise", "fan", "over"].map((name) => node.querySelector("." + name));
    node.classList.toggle("in", mode === "in");
    node.classList.toggle("held", mode === "held");
    rise.style.zIndex = mode === "held" ? 9 : 6 - slot;
    rise.style.transform = `translate3d(0,${top}px,0)`;
    fan.style.transform = `translate3d(${left}px,0,0) rotate(${turn}deg) scale(${scale})`;
    // The number stays level, just above the tilted edge of its card.
    const angle = (tilt * Math.PI) / 180, arm = 1.22 * height; // the fan turns around a point below the card
    const along = ((numberAt - x) * width - arm * Math.sin(angle)) / Math.cos(angle);
    const edge = arm * (1 - Math.cos(angle)) + along * Math.sin(angle);
    over.style.transform =
      `translate(calc(-50% + ${numberAt * width}px),${y * height + edge + (mode === "in" ? 16 : 0)}px)`;
  }

  const modeOf = (id) => (!isOpen() ? "in" : held === null ? "out" : held === id ? "held" : "aside");
  const settle = () => shown.forEach((item, id) => place(item, modeOf(id)));

  function build(entry) {
    const node = document.createElement("div");
    node.className = "card in";
    draw(node, html`<div class="rise"><div class="fan"><button type="button">${face(entry.card, entry.bank)}</button></div></div>
      <span class="over" aria-hidden="true"></span>`);
    node.querySelector("button").addEventListener("click", () => {
      if (dragged) return;
      if (held === entry.card.id) putBack();
      else pull(entry.card.id);
    });
    deck.append(node);
    return node;
  }

  /* Puts these cards in the fan: one that is there already moves, one that is
     not comes out of the pocket, and the rest go back in. */
  function show(newEntries, { fresh = false } = {}) {
    entries = newEntries;
    if (held !== null) { held = null; drawPocket(); }
    const wanted = entries.slice(0, slots());
    const keep = new Set(wanted.map((entry) => entry.card.id));
    shown.forEach((item, id) => {
      if (keep.has(id)) return;
      shown.delete(id);
      item.node.querySelector("button").tabIndex = -1;
      place(item, "in");
      later(() => item.node.remove(), 520);
    });
    wanted.forEach((entry, slot) => {
      const id = entry.card.id;
      let item = shown.get(id);
      const isNew = !item;
      if (isNew) {
        item = { node: build(entry), slot };
        shown.set(id, item);
        place(item, "in");
        item.node.getBoundingClientRect(); // so that it starts from the pocket
      } else if (item.slot !== slot) {
        // Its number would slide across the others: it leaves and comes back.
        item.node.classList.add("shift");
        clearTimeout(item.wait);
        item.wait = later(() => item.node.classList.remove("shift"), 340);
      }
      Object.assign(item, { slot, entry });
      item.node.dataset.slot = slot;
      draw(item.node.querySelector(".over"), entry.over);
      item.node.querySelector("button").setAttribute("aria-label", entry.label);
      // One after the other; those already out move at once.
      later(() => { if (shown.get(id) === item) place(item, modeOf(id)); },
        fresh ? 90 * slot : isNew ? 120 + 40 * slot : 0);
    });
  }

  function drawPocket() {
    wallet.classList.toggle("held", held !== null);
    front.inert = held !== null || !isOpen();
    slip.inert = held === null;
    if (held !== null) draw(slip, shown.get(held).entry.slip());
    draw(document.getElementById("floor"), floor(held === null ? null : shown.get(held).entry));
  }

  function pull(id) {
    held = id;
    drawPocket();
    settle();
  }

  function putBack() {
    if (held === null) return;
    const { node } = shown.get(held);
    held = null;
    drawPocket();
    settle();
    node.querySelector("button").focus({ preventScroll: true });
  }

  function setOpen(open) {
    wallet.classList.add("pop"); // the snap is pressed
    setTimeout(() => wallet.classList.remove("pop"), 170);
    if (open) {
      wallet.dataset.state = "open";
      later(() => { if (isOpen()) show(entries, { fresh: true }); }, 470);
    } else {
      held = null;
      shown.forEach((item) => place(item, "in"));
      later(() => { wallet.dataset.state = "closed"; drawPocket(); }, 260);
    }
    snap.setAttribute("aria-label", open ? say("قفل المحفظة", "Close the wallet") : say("افتح المحفظة", "Open the wallet"));
    drawPocket();
  }

  snap.addEventListener("click", () => setOpen(!isOpen()));
  wallet.addEventListener("click", (event) => { if (event.target.closest("[data-put-back]")) putBack(); });
  addEventListener("keydown", (event) => { if (event.key === "Escape") putBack(); });

  /* ---------- dragging the card back into the pocket ---------- */

  let drag = null;
  deck.addEventListener("pointerdown", (event) => {
    dragged = false;
    const node = event.target.closest(".card.held");
    if (!node || event.button) return;
    const rise = node.querySelector(".rise");
    // From where it is now, also when it is caught on its way.
    const from = new DOMMatrix(getComputedStyle(rise).transform).m42;
    drag = { node, rise, from, y: event.clientY, at: performance.now(), pointer: event.pointerId, by: 0 };
  });
  addEventListener("pointermove", (event) => {
    if (!drag || event.pointerId !== drag.pointer) return;
    const by = event.clientY - drag.y;
    if (Math.abs(by) > 6) { dragged = true; drag.node.classList.add("drag"); }
    if (!dragged) return;
    drag.by = by < 0 ? -3 * Math.sqrt(-by) : by; // upwards it pulls back, harder the further
    drag.rise.style.transform = `translate3d(0,${drag.from + drag.by}px,0)`;
  }, { passive: true });
  function drop() {
    if (!drag) return;
    const { node, by, at: since } = drag;
    drag = null;
    node.classList.remove("drag");
    if (!dragged) return;
    const speed = by / Math.max(1, performance.now() - since);
    if (by > 56 || (by > 16 && speed > 0.11)) putBack();
    else settle();
    setTimeout(() => { dragged = false; }, 0); // after the click that follows
  }
  addEventListener("pointerup", drop);
  addEventListener("pointercancel", drop);

  let before = slots();
  addEventListener("resize", () => {
    if (slots() !== before) { before = slots(); show(entries); }
    settle();
  });

  return { show, putBack, redraw: drawPocket, open: () => setOpen(true) };
}
