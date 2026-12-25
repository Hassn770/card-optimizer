/*
  The wallet of the home page. It drops in and waits to be tapped. Then it tips
  over, and its cards fall out one by one and land on the desk below, where they
  can be picked up, thrown, or tapped to read what they pay.

  The page hands over entries, { card, bank, over, label }, the best one first:
    over    the number on the card
    label   what a screen reader hears for the card
  picked(entry) is called with the card that is held up, or null when it is let go.
*/

import { face } from "./face.js";
import Matter from "./matter.js";
import { draw, html, say } from "./words.js";

const { Bodies, Body, Composite, Constraint, Engine, Sleeping } = Matter;
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const phone = matchMedia("(max-width: 819px)");
const RATIO = 1.585; // of a bank card
const BEST = 1.3; // the best card is larger than the others
const HARD = { w: 0.86, h: 0.7 }; // the part of a card the others cannot cover, so that they lie in a heap
const EMPTY = () => (phone.matches ? 0.36 : 0.46); // the wallet once its cards are out
const STEP = 1000 / 60;

export function createSpill({ picked }) {
  const stage = document.getElementById("spill");
  const floor = document.getElementById("spill-floor"); // the room the cards fall in
  const wallet = document.getElementById("spill-wallet");
  const mouth = document.getElementById("spill-mouth");
  const standing = wallet.parentElement;

  const engine = Engine.create({ enableSleeping: true, positionIterations: 10, velocityIterations: 8 });
  engine.gravity.scale = 0.0018;
  let entries = [];
  const out = new Map(); // card id -> { node, body, entry, scale }
  let walls = [];
  let waiting = []; // the timers of the cards still in the wallet
  let room = { width: 0, height: 0 }, width = 0;
  let isOpen = false, held = null, hand = null;
  let empty = null; // the body of the wallet once it has fallen too
  let running = false, last = 0, behind = 0;

  /* ---------- the room ---------- */

  function measure() {
    const next = { width: floor.clientWidth, height: floor.clientHeight };
    if (next.width === room.width && next.height === room.height) return;
    room = next;
    width = parseFloat(getComputedStyle(floor).getPropertyValue("--card"));
    Composite.remove(engine.world, walls);
    const thick = 200, still = { isStatic: true, friction: 0.7, restitution: 0.25 };
    walls = [
      Bodies.rectangle(room.width / 2, room.height + thick / 2 - (width / RATIO) * (1 - HARD.h) / 2, room.width + 2 * thick, thick, still),
      Bodies.rectangle(-thick / 2, room.height / 2 - 600, thick, room.height + 1800, still),
      Bodies.rectangle(room.width + thick / 2, room.height / 2 - 600, thick, room.height + 1800, still),
    ];
    Composite.add(engine.world, walls);
    if (out.size) {
      clear(true);
      if (empty) { Composite.remove(engine.world, empty); wind(); }
      pour(true);
    }
  }

  /* ---------- time ---------- */

  const bodies = () => [...out.values()].map((item) => item.body).concat(empty ?? []);

  function advance() {
    bodies().forEach((body) => {
      if (body.isSleeping || body.isStatic) return;
      // A card would rather land the right way up, so that it can be read.
      const lean = Math.atan2(Math.sin(body.angle), Math.cos(body.angle));
      Body.setAngularVelocity(body, body.angularVelocity * 0.985 - lean * 0.0022);
    });
    Engine.update(engine, STEP);
  }

  function paint() {
    out.forEach(({ node, body }) => {
      node.style.transform = `translate(${body.position.x.toFixed(1)}px,${body.position.y.toFixed(1)}px) rotate(${body.angle.toFixed(4)}rad)`;
    });
    if (!empty) return;
    const { x, y } = empty.position;
    standing.style.transform = `translate(${(x - room.width / 2).toFixed(1)}px,${(y - room.height + 6 + standing.offsetHeight / 2).toFixed(1)}px) rotate(${empty.angle.toFixed(4)}rad) scale(${EMPTY()})`;
  }

  function frame(now) {
    behind = Math.min(behind + now - last, 4 * STEP);
    last = now;
    while (behind >= STEP) { advance(); behind -= STEP; }
    paint();
    if (hand || waiting.length || bodies().some((body) => !body.isSleeping)) requestAnimationFrame(frame);
    else running = false;
  }

  function wake() {
    bodies().forEach((body) => Sleeping.set(body, false));
    if (running) return;
    running = true;
    last = performance.now();
    behind = 0;
    requestAnimationFrame(frame);
  }

  /* ---------- the cards ---------- */

  function drop(entry, isBest, at) {
    const node = document.createElement("li");
    const scale = isBest ? BEST : 1;
    node.className = isBest ? "fallen best" : "fallen";
    draw(node, html`<button type="button" aria-label="${entry.label}">${face(entry.card, entry.bank)}<span class="tag" aria-hidden="true">${entry.over}</span></button>`);
    const w = width * scale, h = w / RATIO;
    const body = Bodies.rectangle(at.x, at.y, w * HARD.w, h * HARD.h, {
      chamfer: { radius: h * 0.2 }, restitution: 0.32, friction: 0.55, frictionAir: 0.012, density: 0.001, sleepThreshold: 45,
      angle: at.angle,
    });
    Body.setVelocity(body, at.velocity);
    Body.setAngularVelocity(body, at.spin);
    const item = { node, body, entry, isBest };
    out.set(entry.card.id, item);
    floor.append(node);
    Composite.add(engine.world, body);
    grab(item);
    return item;
  }

  /* From the mouth of the wallet, the way it is pointing. */
  function fromWallet(i) {
    const box = floor.getBoundingClientRect(), from = mouth.getBoundingClientRect();
    const toward = Math.sign(room.width / 2 - (from.left - box.left)) || 1;
    return {
      x: from.left + from.width / 2 - box.left,
      y: from.top + from.height / 2 - box.top,
      angle: toward * (0.5 + 0.3 * Math.sin(i * 2.4)),
      velocity: { x: toward * (room.width / 190 + ((i * 7) % 5) * room.width / 380), y: -2 + (i % 3) },
      spin: toward * (0.03 + 0.03 * Math.cos(i * 1.7)),
    };
  }

  const fromAbove = (i) => ({
    x: room.width * (0.14 + 0.72 * ((i * 0.38 + 0.2) % 1)), y: -width * 0.8, angle: 0.5 * Math.sin(i * 2.4 + 1), velocity: { x: 0, y: 4 }, spin: 0.02,
  });

  /* The last to fall is the best: it lands on top of the others. */
  function pour(atOnce) {
    const missing = entries.filter((entry) => !out.has(entry.card.id)).reverse();
    if (atOnce || calm.matches) {
      missing.forEach((entry, i) => {
        drop(entry, entry === entries[0], {
          x: room.width * (0.14 + 0.72 * ((i * 0.38) % 1)), y: -i * width * 0.75, angle: 0.3 * Math.sin(i * 2.4), velocity: { x: 0, y: 0 }, spin: 0,
        });
      });
      for (let i = 0; i < 700; i += 1) advance();
      paint();
      return;
    }
    missing.forEach((entry, i) => {
      const timer = setTimeout(() => {
        waiting = waiting.filter((one) => one !== timer);
        drop(entry, entry === entries[0], empty ? fromAbove(i) : fromWallet(i));
        // The wallet is shaken for each of them.
        if (!empty) wallet.querySelector(".spill-body").animate(
          { transform: ["none", `translateY(${i % 2 ? 7 : 11}px) rotate(${i % 2 ? 3 : -3}deg)`, "none"] },
          { duration: 170, easing: "ease-out" },
        );
        wake();
      }, 150 * i);
      waiting.push(timer);
    });
    if (!empty) {
      const timer = setTimeout(() => {
        waiting = waiting.filter((one) => one !== timer);
        fallToo();
      }, 150 * missing.length + 380);
      waiting.push(timer);
    }
    wake();
  }

  /* The wallet, small and empty, on the heap with its cards. */
  function wind(at = { x: room.width * 0.1, y: room.height * 0.3, angle: 0 }) {
    const w = standing.offsetWidth * EMPTY(), h = standing.offsetHeight * EMPTY();
    empty = Bodies.rectangle(at.x, at.y, w * 0.96, h * 0.9, {
      chamfer: { radius: h * 0.16 }, restitution: 0.28, friction: 0.6, frictionAir: 0.012, density: 0.0012, sleepThreshold: 45, angle: at.angle,
    });
    Composite.add(engine.world, empty);
    stage.dataset.state = "empty";
  }

  function fallToo() {
    const box = floor.getBoundingClientRect(), now = standing.getBoundingClientRect();
    const { a, b } = new DOMMatrix(getComputedStyle(standing).transform);
    wind({ x: now.left + now.width / 2 - box.left, y: now.top + now.height / 2 - box.top, angle: Math.atan2(b, a) });
    Body.setVelocity(empty, { x: 0, y: -5 });
    wake();
  }

  /* The floor lets go of a card, and it falls out of sight behind the desk. */
  function letGo(item) {
    out.delete(item.entry.card.id);
    item.node.inert = true;
    Composite.remove(engine.world, item.body);
    if (calm.matches) { item.node.remove(); return; }
    const from = item.node.style.transform;
    item.node.animate({ transform: [from, `translateY(${room.height + 200}px) ${from}`] }, { duration: 420, easing: "cubic-bezier(.5,0,.9,.5)", fill: "forwards" })
      .finished.then(() => item.node.remove());
  }

  function clear(atOnce) {
    waiting.forEach(clearTimeout);
    waiting = [];
    if (held) putBack();
    out.forEach((item) => {
      if (atOnce) { item.node.remove(); Composite.remove(engine.world, item.body); } else letGo(item);
    });
    out.clear();
  }

  /* ---------- a card in the hand ---------- */

  function grab(item) {
    const { node, body } = item;
    const button = node.querySelector("button");
    let start = null, moved = false;
    const place = (event) => {
      const box = floor.getBoundingClientRect();
      return { x: event.clientX - box.left, y: event.clientY - box.top };
    };
    button.addEventListener("pointerdown", (event) => {
      if (event.button || held) return;
      start = place(event);
      moved = false;
      button.setPointerCapture(event.pointerId);
    });
    button.addEventListener("pointermove", (event) => {
      if (!start) return;
      const now = place(event);
      if (!moved && Math.hypot(now.x - start.x, now.y - start.y) < 7) return;
      if (!moved) {
        moved = true;
        hand = Constraint.create({
          pointA: now, bodyB: body, pointB: { x: start.x - body.position.x, y: start.y - body.position.y }, stiffness: 0.12, damping: 0.1, length: 0,
        });
        Composite.add(engine.world, hand);
        node.classList.add("carried");
        wake();
      }
      hand.pointA = now;
    });
    const release = () => {
      start = null;
      if (!hand) return;
      Composite.remove(engine.world, hand);
      hand = null;
      node.classList.remove("carried");
      const { x, y } = body.velocity, speed = Math.hypot(x, y), most = 26;
      if (speed > most) Body.setVelocity(body, { x: (x * most) / speed, y: (y * most) / speed });
    };
    button.addEventListener("pointerup", release);
    button.addEventListener("pointercancel", release);
    button.addEventListener("click", () => {
      if (moved) { moved = false; return; }
      if (held === item) putBack();
      else holdUp(item);
    });
  }

  function holdUp(item) {
    if (held) putBack();
    held = item;
    Composite.remove(engine.world, item.body);
    const scale = Math.min(room.width * 0.72, 360) / (width * (item.isBest ? BEST : 1));
    Body.setAngle(item.body, 0);
    Body.setPosition(item.body, { x: room.width / 2, y: Math.max(room.height * 0.36, width * 0.8) });
    item.node.classList.add("held");
    item.node.style.setProperty("--up", scale);
    paint();
    stage.classList.add("holding");
    picked(item.entry);
    wake();
  }

  function putBack() {
    if (!held) return;
    const item = held;
    held = null;
    item.node.classList.remove("held");
    stage.classList.remove("holding");
    Body.setVelocity(item.body, { x: 0, y: 0 });
    Composite.add(engine.world, item.body);
    picked(null);
    wake();
  }

  addEventListener("keydown", (event) => { if (event.key === "Escape") putBack(); });
  stage.addEventListener("click", (event) => { if (held && !event.target.closest(".fallen, .desk")) putBack(); });

  /* ---------- the wallet ---------- */

  function open() {
    if (isOpen) return;
    isOpen = true;
    stage.dataset.state = "open";
    wallet.setAttribute("aria-label", say("أسقط البطاقات من جديد", "Drop the cards again"));
    if (calm.matches) { wind(); pour(true); return; }
    const timer = setTimeout(() => {
      waiting = waiting.filter((one) => one !== timer);
      pour(false);
    }, 1080); // the snap, the cover, and the wallet on its side
    waiting.push(timer);
  }

  wallet.addEventListener("click", () => {
    if (!isOpen) { open(); return; }
    if (!empty) return; // it is still pouring
    clear(calm.matches);
    Composite.remove(engine.world, empty);
    empty = null;
    standing.style.transform = "";
    isOpen = false;
    open();
  });

  function show(newEntries) {
    entries = newEntries.slice(0, phone.matches ? 7 : 11);
    if (!isOpen || waiting.length) return;
    if (held) putBack();
    const best = entries[0]?.card.id;
    const wanted = new Map(entries.map((entry) => [entry.card.id, entry]));
    out.forEach((item, id) => {
      const entry = wanted.get(id);
      if (!entry || item.isBest !== (id === best)) { letGo(item); return; }
      item.entry = entry;
      draw(item.node.querySelector(".tag"), entry.over);
      item.node.querySelector("button").setAttribute("aria-label", entry.label);
    });
    pour(false);
  }

  function start() {
    measure();
    new ResizeObserver(measure).observe(floor);
    stage.classList.add("here");
    if (calm.matches) return;
    wallet.animate([
      { transform: "translateY(-110vh) rotate(-8deg)", easing: "cubic-bezier(.5,0,.9,.55)" },
      { transform: "translateY(0) rotate(2deg)", offset: 0.5, easing: "cubic-bezier(.2,.6,.4,1)" },
      { transform: "translateY(-44px) rotate(-1.4deg)", offset: 0.68, easing: "cubic-bezier(.6,0,.8,.4)" },
      { transform: "translateY(0) rotate(.6deg)", offset: 0.84, easing: "cubic-bezier(.2,.6,.4,1)" },
      { transform: "translateY(-8px)", offset: 0.92, easing: "cubic-bezier(.6,0,.8,.4)" },
      { transform: "none" },
    ], { duration: 950 });
  }

  return { show, open, putBack, start };
}
