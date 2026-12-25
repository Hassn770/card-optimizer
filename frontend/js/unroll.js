/*
  The wallet of the home page. It falls in, its snap opens, and a strip of
  leather sleeves unrolls out of it, with a card in each. The strip unfolds as
  the page is scrolled, folds again on the way up, and swings when it is pushed.

  The page hands over entries, { card, bank, over, label, back }:
    over    the number beside the bank's name
    label   what a screen reader hears for the card
    back    () => what is written on the back of the card
*/

import { face } from "./face.js";
import { draw, html, say } from "./words.js";

const calm = matchMedia("(prefers-reduced-motion: reduce)");
const SHUT = 1.555; // radians: a folded sleeve is seen from its edge
const clamp = (value, low, high) => Math.min(high, Math.max(low, value));

export function createUnroll() {
  const roll = document.getElementById("roll");
  const strip = document.getElementById("strip");
  const body = document.getElementById("roll-wallet");
  const snap = document.getElementById("roll-snap");

  let leaves = []; // { node, id, fold, foldSpeed, turn, turnSpeed }
  let isOpen = false;
  let height = 0, viewport = innerHeight, top = 0;
  let running = false, last = 0, scrolled = scrollY;

  /* ---------- the strip as a chain ---------- */

  function measure() {
    viewport = innerHeight;
    height = leaves[0]?.node.offsetHeight ?? 0;
    top = strip.getBoundingClientRect().top + scrollY;
    strip.style.height = `${height * leaves.length}px`;
    wake();
  }

  function wake() {
    if (running) return;
    running = true;
    last = performance.now();
    requestAnimationFrame(frame);
  }

  function frame(now) {
    const seconds = Math.min(0.032, (now - last) / 1000);
    last = now;
    const steps = 2, dt = seconds / steps;
    const seen = scrollY + viewport - top; // how much of the strip's place is on the screen
    let moving = false;
    for (let step = 0; step < steps; step += 1) {
      leaves.forEach((leaf, i) => {
        const want = !isOpen ? 0 : calm.matches ? 1 : clamp((seen - height * (i + 0.12)) / (height * 0.72), 0, 1);
        leaf.foldSpeed += ((want - leaf.fold) * 130 - leaf.foldSpeed * 13) * dt;
        leaf.fold = clamp(leaf.fold + leaf.foldSpeed * dt, 0, 1.12);
        const lead = i ? leaves[i - 1].turn * 0.7 : 0;
        leaf.turnSpeed += ((lead - leaf.turn) * 90 - leaf.turnSpeed * 7) * dt;
        leaf.turn = clamp(leaf.turn + leaf.turnSpeed * dt, -0.16, 0.16);
        if (Math.abs(want - leaf.fold) + Math.abs(leaf.foldSpeed) > 0.002
          || Math.abs(leaf.turn) + Math.abs(leaf.turnSpeed) > 0.002) moving = true;
      });
    }
    paint();
    if (moving) requestAnimationFrame(frame);
    else running = false;
  }

  /* Each sleeve hangs from the lower edge of the one above it. They fold
     backwards and forwards in turn, like the pages of a leaflet. */
  function paint() {
    strip.style.perspectiveOrigin = `50% ${scrollY + viewport * 0.45 - top}px`;
    let x = 0, y = 0, z = 0;
    leaves.forEach((leaf, i) => {
      const angle = (1 - leaf.fold) * SHUT * (i % 2 ? 1 : -1);
      leaf.node.style.transform =
        `translate3d(${x.toFixed(2)}px,${y.toFixed(2)}px,${z.toFixed(2)}px) rotate(${leaf.turn.toFixed(4)}rad) rotateX(${angle.toFixed(4)}rad)`;
      leaf.node.style.setProperty("--shade", (1 - Math.cos(angle)).toFixed(3));
      const drop = height * Math.cos(angle);
      x -= drop * Math.sin(leaf.turn);
      y += drop * Math.cos(leaf.turn);
      z += height * Math.sin(angle);
    });
  }

  const push = (from, by) => {
    leaves.forEach((leaf, i) => { if (i >= from) leaf.turnSpeed += by / (1 + (i - from) * 0.6); });
    wake();
  };

  addEventListener("scroll", () => {
    const by = clamp(scrollY - scrolled, -80, 80);
    scrolled = scrollY;
    if (isOpen && !calm.matches) {
      // Only the free end feels it: the sleeves on the screen stay readable.
      const free = leaves.findIndex((leaf) => leaf.fold < 0.9);
      if (free > 0) push(free, by * 0.0025 * (free % 2 ? 1 : -1));
    }
    wake();
  }, { passive: true });
  // Also when something above the strip changes its height.
  new ResizeObserver(() => { if (leaves.length) measure(); }).observe(document.querySelector(".unroll-copy"));
  addEventListener("resize", measure);

  let hand = null;
  strip.addEventListener("pointermove", (event) => {
    if (hand !== null && isOpen && !calm.matches) {
      const at = leaves.findIndex((leaf) => leaf.node.contains(event.target));
      if (at >= 0) push(at, clamp((hand - event.clientX) * 0.006, -0.12, 0.12));
    }
    hand = event.clientX;
  });
  strip.addEventListener("pointerleave", () => { hand = null; });

  /* ---------- a card in its sleeve ---------- */

  function turnOver(leaf, over) {
    leaf.node.classList.toggle("over", over);
    leaf.node.querySelector(".roll-front").inert = over;
    leaf.node.querySelector(".roll-back").inert = !over;
  }

  function newLeaf() {
    const node = document.createElement("li");
    node.className = "leaf";
    draw(node, html`<div class="roll-window"><div class="roll-card">
        <button class="roll-front" type="button"></button><div class="roll-back" inert></div></div></div>
      <p class="roll-line"><span></span><b></b></p>`);
    const leaf = { node, id: null, fold: 0, foldSpeed: 0, turn: 0, turnSpeed: 0 };
    node.querySelector(".roll-front").addEventListener("click", () => {
      draw(node.querySelector(".roll-back"), html`${leaf.entry.back()}
        <button class="quiet" type="button">${say("اقلب البطاقة", "Turn it over")}</button>`);
      turnOver(leaf, true);
      node.querySelector(".roll-back a").focus({ preventScroll: true });
    });
    node.querySelector(".roll-back").addEventListener("click", (event) => {
      if (event.target.closest("a")) return;
      turnOver(leaf, false);
      node.querySelector(".roll-front").focus({ preventScroll: true });
    });
    strip.append(node);
    return leaf;
  }

  function fill(leaf, entry, order) {
    const front = leaf.node.querySelector(".roll-front");
    const isNew = leaf.id !== entry.card.id;
    leaf.entry = entry;
    front.setAttribute("aria-label", entry.label);
    draw(leaf.node.querySelector(".roll-line span"), entry.bank);
    draw(leaf.node.querySelector(".roll-line b"), entry.over);
    if (!isNew) {
      if (leaf.node.classList.contains("over")) turnOver(leaf, false);
      return;
    }
    turnOver(leaf, false);
    const change = () => draw(front, face(entry.card, entry.bank));
    const first = leaf.id === null;
    leaf.id = entry.card.id;
    if (first || calm.matches || leaf.fold < 0.5) { change(); return; }
    // The old card leaves by one side of the sleeve, and the new one comes in by the other.
    const card = leaf.node.querySelector(".roll-card");
    const id = leaf.id, delay = 45 * (order % 4);
    card.getAnimations().forEach((one) => one.cancel());
    card.animate({ transform: ["none", "translateX(112%)"] }, { duration: 190, delay, easing: "cubic-bezier(.6,0,.9,.4)", fill: "forwards" })
      .finished.then((out) => {
        if (leaf.id === id) change();
        card.animate({ transform: ["translateX(-112%)", "none"] }, { duration: 420, easing: "cubic-bezier(.2,1,.3,1)" });
        out.cancel();
      }).catch(() => change());
  }

  function show(entries) {
    while (leaves.length > entries.length) leaves.pop().node.remove();
    while (leaves.length < entries.length) leaves.push(newLeaf());
    entries.forEach((entry, i) => fill(leaves[i], entry, i));
    measure();
  }

  /* ---------- the wallet itself ---------- */

  function setOpen(open) {
    isOpen = open;
    roll.dataset.state = open ? "open" : "closed";
    snap.setAttribute("aria-label", open ? say("إغلاق المحفظة", "Close the wallet") : say("فتح المحفظة", "Open the wallet"));
    strip.inert = !open;
    if (open && !calm.matches) push(0, 0.5);
    wake();
  }

  snap.addEventListener("click", () => setOpen(!isOpen));

  function fall() {
    roll.classList.add("here");
    if (calm.matches) { setOpen(true); return; }
    const drop = body.animate([
      { transform: "translateY(-110vh) rotate(-9deg)", easing: "cubic-bezier(.5,0,.9,.55)" },
      { transform: "translateY(0) rotate(2.4deg)", offset: 0.5, easing: "cubic-bezier(.2,.6,.4,1)" },
      { transform: "translateY(-46px) rotate(-1.6deg)", offset: 0.68, easing: "cubic-bezier(.6,0,.8,.4)" },
      { transform: "translateY(0) rotate(.8deg)", offset: 0.84, easing: "cubic-bezier(.2,.6,.4,1)" },
      { transform: "translateY(-9px) rotate(-.3deg)", offset: 0.92, easing: "cubic-bezier(.6,0,.8,.4)" },
      { transform: "none" },
    ], { duration: 980 });
    drop.finished.then(() => {
      snap.classList.add("pop");
      setTimeout(() => { snap.classList.remove("pop"); setOpen(true); }, 190);
    });
  }

  return { show, fall };
}
