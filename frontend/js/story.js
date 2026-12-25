/*
  The home page explains itself as it is scrolled. One stage stays in place while
  its cards act out six scenes:
    0 the wallet, closed          3 the sums of one card
    1 the cards fall out of it    4 the right card for each purchase
    2 they are ranked             5 the wallet, closed again

  Where the page is decides where everything stands, so scrolling back plays it
  backwards. Only the fall runs on its own clock, because things that fall do not
  stop halfway. It is worked out once with matter.js and then played.

  read(kind, amount) hands over what the scenes show:
    entries  the best card of every bank, best first: { card, bank, net, over, label }
    till     { steps: [{ kind, card, bank, text }], total }, the cards of scene 4
  sums(card) is called when another card is the one of scene 3.
*/

import { face } from "./face.js";
import Matter from "./matter.js";
import { draw, html } from "./words.js";

const { Bodies, Body, Composite, Engine } = Matter;
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const phone = matchMedia("(max-width: 819px)");
const RATIO = 1.585; // of a bank card
const BASE = 320; // the width a card is drawn at, before it is scaled

/* Where things happen, in heights of the stage scrolled. */
const SPILL = 0.3;
const RANK = 1.5;
const SUMS = 3;
const TILL = 4.6;
const STEPS = [5.2, 5.8, 6.4]; // one purchase each
const END = 7;
const SCENES = [[-1, 0.45], [0.55, 1.6], [1.8, 3.05], [3.3, 4.65], [4.95, 7], [7.25, 99]]; // seen from, to
const STOPS = [0, 1, 2.5, 4.25, 5.45, 7.7]; // where a scene is best looked at

/* The fall, in frames of a sixtieth of a second. */
const TIP = 52, EACH = 9, LAST = 430;
const TIPPED = () => (phone.matches ? 0.46 : 0.6);
const EMPTY = () => (phone.matches ? 0.36 : 0.44);

const clamp = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));
const between = (at, from, to) => (calm.matches ? Number(at >= (from + to) / 2) : clamp((at - from) / (to - from)));
const ease = (t) => t * t * (3 - 2 * t);
const mix = (a, b, t) => a + (b - a) * t;
const mixPose = (a, b, t) => ({ x: mix(a.x, b.x, t), y: mix(a.y, b.y, t), turn: mix(a.turn, b.turn, t), size: mix(a.size, b.size, t) });

export function createStory({ read, sums, counted }) {
  const $ = (id) => document.getElementById(id);
  const story = $("story"), stage = $("story-stage"), list = $("story-cards");
  const back = $("wallet-back"), front = $("wallet-front"), seam = $("seam");
  const scenes = [...stage.querySelectorAll(".scene")], posts = $("posts");
  const stops = [...seam.querySelectorAll("button")];

  const nodes = new Map(); // card id -> what is on the stage
  let entries = [], till = { steps: [] }, chosen = null;
  let size = { w: 0, h: 0 }, spots = {}, side = -1;
  let fall = null; // { cards: [Float32Array], wallet: Float32Array }
  let at = 0, clock = 0, scene = -1, step = -1, counting = -1;
  let running = false, last = 0;
  const pointer = { x: 0, y: 0, nowX: 0, nowY: 0 };

  const slots = () => (phone.matches ? 7 : 11);
  const lanes = () => Math.min(entries.length, phone.matches ? 5 : 8);
  const scrolled = () => clamp(-story.getBoundingClientRect().top / size.h, 0, story.offsetHeight / size.h - 1);

  /* ---------- the room ---------- */

  function measure() {
    const w = stage.clientWidth, h = stage.clientHeight;
    if (w === size.w && h === size.h) return;
    size = { w, h };
    side = document.dir === "ltr" ? 1 : -1;
    spots = {};
    stage.querySelectorAll("[data-spot]").forEach((spot) => {
      let x = spot.offsetWidth / 2, y = spot.offsetHeight / 2;
      for (let node = spot; node !== stage; node = node.offsetParent) { x += node.offsetLeft; y += node.offsetTop; }
      spots[spot.dataset.spot] = { x, y, w: spot.offsetWidth, h: spot.offsetHeight };
    });
    fall = simulate();
    nodes.forEach((node) => { node.rank = null; });
  }

  const tipped = () => ({
    x: size.w / 2 + side * Math.min(size.w / 2 - spots.home.w * TIPPED() * 0.34, 470),
    y: size.h * (phone.matches ? 0.36 : 0.42), turn: -side * 1.95, size: TIPPED(),
  });

  /* Every frame of the fall: x, y and angle of each card and of the wallet. */
  function simulate() {
    const engine = Engine.create({ positionIterations: 10, velocityIterations: 8 });
    engine.gravity.scale = 0.0018;
    const n = slots(), cw = phone.matches ? 128 : clamp(size.w * 0.165, 170, 225), ch = cw / RATIO;
    const ground = size.h - parseFloat(getComputedStyle(stage).paddingBottom) - 10;
    const half = Math.min(size.w, 1240) / 2, thick = 300, still = { isStatic: true, friction: 0.7, restitution: 0.25 };
    // A body is smaller than its card, so that the cards lie over each other.
    const hard = { w: 0.86, h: 0.7 };
    Composite.add(engine.world, [
      Bodies.rectangle(size.w / 2, ground + thick / 2 - (ch * (1 - hard.h)) / 2, size.w + 2 * thick, thick, still),
      Bodies.rectangle(size.w / 2 - half - thick / 2, 0, thick, size.h * 4, still),
      Bodies.rectangle(size.w / 2 + half + thick / 2, 0, thick, size.h * 4, still),
    ]);
    const from = tipped(), toward = -side;
    const reach = spots.home.h * 0.42 * from.size;
    const mouth = { x: from.x + Math.sin(from.turn) * reach, y: from.y - Math.cos(from.turn) * reach };
    const cards = Array.from({ length: n }, () => new Float32Array(LAST * 3));
    const wallet = new Float32Array(LAST * 3);
    const bodies = [];
    let empty = null;
    const free = TIP + n * EACH + 22; // the wallet has no more cards to drop
    for (let frame = 0; frame < LAST; frame += 1) {
      const i = (frame - TIP) / EACH;
      if (Number.isInteger(i) && i >= 0 && i < n) {
        const body = Bodies.rectangle(mouth.x, mouth.y, cw * hard.w, ch * hard.h, {
          chamfer: { radius: ch * 0.2 }, restitution: 0.32, friction: 0.55, frictionAir: 0.012, density: 0.001,
          angle: toward * (0.5 + 0.3 * Math.sin(i * 2.4)),
        });
        Body.setVelocity(body, { x: toward * (half / 95 + ((i * 7) % 5) * (half / 190)), y: -2 + (i % 3) });
        Body.setAngularVelocity(body, toward * (0.03 + 0.03 * Math.cos(i * 1.7)));
        bodies[i] = body;
        Composite.add(engine.world, body);
      }
      if (frame === free) {
        const w = spots.home.w * EMPTY(), h = spots.home.h * EMPTY();
        empty = Bodies.rectangle(from.x, from.y, w * 0.96, h * 0.9, {
          chamfer: { radius: h * 0.16 }, restitution: 0.28, friction: 0.6, frictionAir: 0.012, density: 0.0012, angle: from.turn,
        });
        Body.setVelocity(empty, { x: 0, y: -5 });
        Composite.add(engine.world, empty);
      }
      // A card would rather land the right way up, so that it can be read.
      [...bodies, empty].forEach((body) => {
        if (!body) return;
        const lean = Math.atan2(Math.sin(body.angle), Math.cos(body.angle));
        const calmDown = frame > 300 ? 0.9 : 0.985;
        Body.setAngularVelocity(body, body.angularVelocity * calmDown - lean * 0.0022);
      });
      Engine.update(engine, 1000 / 60);
      cards.forEach((card, k) => { if (bodies[k]) card.set([bodies[k].position.x, bodies[k].position.y, bodies[k].angle], frame * 3); });
      if (empty) wallet.set([empty.position.x, empty.position.y, empty.angle], frame * 3);
    }
    return { cards, wallet, free, size: cw / BASE };
  }

  function played(track, first) {
    const now = clamp(clock, first, LAST - 1), a = Math.floor(now), b = Math.min(a + 1, LAST - 1), t = now - a;
    return [0, 1, 2].map((i) => mix(track[a * 3 + i], track[b * 3 + i], t));
  }

  /* ---------- the wallet ---------- */

  function walletPose() {
    const home = { x: spots.home.x, y: spots.home.y, turn: 0, size: 1 };
    const under = { x: size.w / 2, y: size.h + spots.home.h, turn: 0, size: 1 };
    if (at >= TILL) {
      const rise = ease(between(at, TILL, TILL + 0.45)), leave = ease(between(at, END, END + 0.4));
      const pose = mixPose(mixPose(under, { x: spots.till.x, y: spots.till.y, turn: 0, size: 1 }, rise),
        { x: spots.end.x, y: spots.end.y, turn: 0, size: spots.end.w / spots.home.w }, leave);
      return { pose, open: 1 - between(at, END + 0.15, END + 0.42) };
    }
    const open = clamp((clock - 6) / 20);
    let pose = mixPose(home, tipped(), ease(clamp((clock - 14) / (TIP - 18))));
    const poured = (clock - TIP) / EACH;
    if (poured > 0 && poured < slots()) pose.y += 9 * Math.sin((poured % 1) * Math.PI); // shaken for each card
    if (clock >= fall.free) {
      const [x, y, turn] = played(fall.wallet, fall.free);
      pose = { x, y, turn, size: mix(TIPPED(), EMPTY(), clamp((clock - fall.free) / 18)) };
      return { pose: mixPose(pose, { ...pose, y: under.y }, ease(between(at, RANK, RANK + 0.4))), open: 1 - clamp((clock - fall.free) / 18) };
    }
    return { pose: mixPose(pose, { ...pose, y: under.y }, ease(between(at, RANK, RANK + 0.4))), open };
  }

  function paintWallet({ pose, open }) {
    const tilt = at < SPILL && clock === 0 ? pointer.nowX * 2.2 : 0;
    const transform = `translate(${pose.x.toFixed(1)}px,${pose.y.toFixed(1)}px) rotate(${((pose.turn * 180) / Math.PI + tilt).toFixed(2)}deg) scale(${pose.size.toFixed(4)})`;
    back.style.transform = transform;
    front.style.transform = transform;
    stage.style.setProperty("--shut", Math.max(0, Math.cos(open * Math.PI)).toFixed(3));
    stage.style.setProperty("--open", Math.max(0, -Math.cos(open * Math.PI)).toFixed(3));
    stage.classList.toggle("waiting", clock === 0 && at < SPILL);
    front.tabIndex = at < SPILL ? 0 : -1;
  }

  /* ---------- the cards ---------- */

  function put(entry) {
    const node = document.createElement("li");
    draw(node, html`<button type="button" tabindex="-1">${face(entry.card, entry.bank)}</button><span class="over" aria-hidden="true"></span>`);
    list.append(node);
    const item = { node, button: node.firstElementChild, over: node.lastElementChild, id: entry.card.id, slot: null, rank: null, lift: 0 };
    item.button.addEventListener("click", () => {
      if (at < RANK) goTo(2);
      else if (at < SUMS && item.lane !== null) { choose(item.id); goTo(3); }
    });
    nodes.set(item.id, item);
    return item;
  }

  function choose(id) {
    chosen = id;
    counting = -1;
    sums(entries.find((entry) => entry.card.id === id));
  }

  function show(kind, amount) {
    ({ entries, till } = read(kind, amount));
    entries = entries.slice(0, slots());
    const wanted = new Set(entries.map((entry) => entry.card.id));
    nodes.forEach((item) => { if (!wanted.has(item.id)) item.slot = null; });
    const taken = new Set([...nodes.values()].map((item) => item.slot));
    const free = Array.from({ length: slots() }, (_, i) => i).filter((i) => !taken.has(i)).reverse();
    entries.forEach((entry, i) => {
      const item = nodes.get(entry.card.id) ?? put(entry);
      item.slot ??= free.shift();
      item.node.style.zIndex = item.slot + 1;
      item.lane = i < lanes() ? i : null;
      item.net = entry.net;
      item.node.classList.toggle("best", i === 0);
      item.button.setAttribute("aria-label", entry.label);
      draw(item.over, entry.over);
    });
    till.steps.forEach(({ card, bank }) => { if (!nodes.has(card.id)) put({ card, bank }); });
    till.ids = [...new Set(till.steps.map(({ card }) => card.id))];
    nodes.forEach((item) => { if (!wanted.has(item.id)) item.lane = null; });
    // The best card of the first bank is read first.
    entries.forEach((entry) => list.append(nodes.get(entry.card.id).node));
    choose(entries[0]?.card.id ?? null);
    step = -1;
    wake();
  }

  /* The place of a card among the ranked: the more it leaves you, the higher. */
  function rankPose(item) {
    const { x, y, w, h } = spots.bars, n = lanes();
    const lane = w / n, cw = Math.min(lane * (phone.matches ? 1.02 : 0.92), 150), ch = cw / RATIO;
    if (item.lane === null || item.lane === undefined) return { x: item.rank?.x ?? x, y: size.h + 200, turn: 0.4, size: cw / BASE };
    const most = Math.max(1, entries[0].net), high = clamp(item.net / most);
    const rtl = document.dir !== "ltr" ? -1 : 1;
    return { x: x - rtl * (w / 2 - lane * (item.lane + 0.5)), y: y + h / 2 - ch / 2 - 10 - high * (h - ch - 48), turn: 0, size: cw / BASE };
  }

  function pocketPose(item, wallet) {
    const i = till.ids.indexOf(item.id), w = spots.home.w, cw = w * 0.74, ch = cw / RATIO;
    const sink = ease(between(at, END, END + 0.2));
    const top = -spots.home.h * 0.41; // the edge of the pocket
    const tucked = top + ch * 0.5 - w * (0.05 + 0.045 * (till.ids.length - 1 - i));
    const y = mix(mix(tucked, top - ch * 0.5, item.lift), top + ch * 0.5 + 12, sink);
    return { x: wallet.x + (i - (till.ids.length - 1) / 2) * 5, y: wallet.y + y * wallet.size, turn: 0, size: (cw * wallet.size) / BASE };
  }

  function cardPose(item, wallet) {
    const out = item.slot !== null && clock >= TIP + item.slot * EACH;
    const i = item.lane ?? 9, wait = 0.02 * i;
    const ranked = ease(between(at, RANK + wait, RANK + 0.45 + wait));
    let pose, seen = 1;
    if (item.slot !== null && ranked < 1) {
      const [x, y, angle] = played(fall.cards[item.slot], TIP + item.slot * EACH);
      const turn = Math.atan2(Math.sin(angle), Math.cos(angle));
      const target = item.lane === null ? { x, y: size.h + 260, turn: turn + 0.5, size: fall.size } : item.rank;
      pose = mixPose({ x, y, turn, size: fall.size }, target, ranked);
      if (!out && ranked === 0) seen = 0;
    } else {
      pose = item.rank;
      if (item.lane === null && at < RANK + 0.3) seen = 0;
    }
    const away = { x: pose.x + (pose.x - size.w / 2) * 0.2, y: size.h + 260, turn: (item.id % 2 ? 1 : -1) * 0.7, size: pose.size };
    const isChosen = item.id === chosen, inTill = till.ids.includes(item.id);
    const left = between(at, SUMS + wait, SUMS + 0.4 + wait);
    const spot = { x: spots.card.x, y: spots.card.y, turn: -0.05, size: spots.card.w / BASE };
    pose = isChosen ? mixPose(pose, spot, ease(between(at, SUMS, SUMS + 0.5))) : mixPose(pose, away, left * left);
    const to = between(at, TILL, TILL + 0.5);
    if (inTill && isChosen) pose = mixPose(pose, pocketPose(item, wallet), ease(to));
    else if (inTill && to > 0) pose = pocketPose(item, wallet);
    else if (isChosen) pose = mixPose(pose, away, to * to);
    return { pose, seen, tag: item.lane === null ? 0 : between(at, RANK + 0.45, RANK + 0.6) * (1 - between(at, SUMS, SUMS + 0.12)) };
  }

  function paintCards(wallet) {
    const drift = calm.matches ? 0 : 1 - between(at, SUMS, SUMS + 0.3) * 0.4;
    nodes.forEach((item) => {
      const { pose, seen, tag } = cardPose(item, wallet);
      const hidden = !seen || pose.y > size.h + 200;
      item.node.style.visibility = hidden ? "hidden" : "";
      if (hidden) return;
      const depth = 3 + (item.id % 4) * 2.4;
      const x = pose.x + pointer.nowX * depth * drift, y = pose.y + pointer.nowY * depth * 0.5 * drift;
      item.node.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) rotate(${pose.turn.toFixed(4)}rad)`;
      item.button.style.transform = `scale(${pose.size.toFixed(4)})`;
      item.over.style.opacity = tag;
      item.over.style.transform = `translate(-50%, ${(-(BASE / RATIO) * pose.size * 0.5 - 6).toFixed(1)}px) translateY(-100%)`;
      item.button.tabIndex = tag > 0.5 ? 0 : -1;
    });
  }

  function paintPosts() {
    const seen = between(at, RANK + 0.4, RANK + 0.6) * (1 - between(at, SUMS, SUMS + 0.2));
    posts.style.opacity = seen;
    if (!seen) return;
    const n = lanes(), ground = spots.bars.y + spots.bars.h / 2;
    while (posts.children.length < 8) posts.append(document.createElement("i"));
    [...posts.children].forEach((post) => { post.style.visibility = "hidden"; });
    nodes.forEach((item) => {
      if (item.lane === null || item.lane === undefined || !item.rank || item.lane >= n) return;
      const post = posts.children[item.lane], { x, y, size: scale } = item.rank;
      post.style.visibility = "";
      post.classList.toggle("best", item.lane === 0);
      post.style.transform = `translate(${(x - BASE * scale * 0.31).toFixed(1)}px,${y.toFixed(1)}px)`;
      post.style.width = `${(BASE * scale * 0.62).toFixed(1)}px`;
      post.style.height = `${Math.max(0, ground - y).toFixed(1)}px`;
    });
  }

  /* ---------- the words ---------- */

  /* 0 to 1 along the seam, where the scenes are evenly spaced. */
  function along() {
    const i = clamp(STOPS.findLastIndex((stop) => at >= stop), 0, STOPS.length - 2);
    return (i + clamp((at - STOPS[i]) / (STOPS[i + 1] - STOPS[i]))) / (STOPS.length - 1);
  }

  function paintWords() {
    scenes.forEach((one, i) => {
      const [from, to] = SCENES[i];
      const shown = between(at, from, from + 0.18) * (1 - between(at, to - 0.18, to));
      one.style.setProperty("--shown", shown.toFixed(3));
      one.style.setProperty("--from", at < (from + to) / 2 ? 1 : -1);
      one.classList.toggle("here", shown > 0.5);
    });
    const now = SCENES.findLastIndex(([from]) => at >= from - 0.05);
    if (now !== scene) {
      scene = now;
      stops.forEach((stop, i) => { if (i === scene) stop.setAttribute("aria-current", "step"); else stop.removeAttribute("aria-current"); });
      stage.dataset.scene = scene;
    }
    seam.style.setProperty("--far", along().toFixed(4));
    const count = between(at, SUMS + 0.5, SUMS + 1.1);
    if (count !== counting && at > SUMS && at < TILL + 0.4) { counting = count; counted(count); }
    const next = at < STEPS[0] ? 0 : STEPS.findLastIndex((from) => at >= from);
    if (next !== step) {
      step = next;
      [...$("steps").children].forEach((one, i) => one.classList.toggle("now", i === step));
      if (till.steps[step]) draw($("step-says"), till.steps[step].text);
    }
  }

  /* ---------- time ---------- */

  function paint() {
    const wallet = walletPose();
    paintWallet(wallet);
    paintCards(wallet.pose);
    paintPosts();
    paintWords();
  }

  function frame(now) {
    const gone = Math.min(now - last, 50);
    last = now;
    const target = scrolled(), soon = (ms) => (calm.matches ? 1 : 1 - Math.exp(-gone / ms));
    let busy = false;
    const go = (from, to, ms, small) => {
      if (Math.abs(to - from) < small) return to;
      busy = true;
      return mix(from, to, soon(ms));
    };
    at = go(at, target, 90, 0.0006);
    const falls = target >= SPILL, until = falls ? LAST - 1 : 0;
    if (clock !== until) {
      busy = true;
      const speed = falls ? (at > RANK - 0.1 ? 5 : 1.12) : 4;
      clock = calm.matches ? until : clamp(clock + (falls ? 1 : -1) * speed * (gone / (1000 / 60)), 0, LAST - 1);
    }
    pointer.nowX = go(pointer.nowX, pointer.x, 160, 0.004);
    pointer.nowY = go(pointer.nowY, pointer.y, 160, 0.004);
    const lifted = at > STEPS[0] - 0.12 && at < END ? till.steps[Math.max(0, STEPS.findLastIndex((from) => at >= from))]?.card.id : null;
    nodes.forEach((item) => {
      const to = rankPose(item);
      if (!item.rank) item.rank = at > RANK && at < SUMS ? { ...to, y: -200, turn: -0.3 } : to;
      item.rank = { x: go(item.rank.x, to.x, 130, 0.3), y: go(item.rank.y, to.y, 130, 0.3), turn: go(item.rank.turn, to.turn, 130, 0.002), size: go(item.rank.size, to.size, 130, 0.0005) };
      item.lift = go(item.lift, item.id === lifted ? 1 : 0, 120, 0.002);
      if (item.lane === null && item.slot === null && !till.ids.includes(item.id) && item.rank.y >= size.h + 190) {
        item.node.remove();
        nodes.delete(item.id);
      }
    });
    paint();
    if (busy) requestAnimationFrame(frame);
    else running = false;
  }

  function wake() {
    if (running || !fall) return;
    running = true;
    last = performance.now();
    requestAnimationFrame(frame);
  }

  /* ---------- going from scene to scene ---------- */

  let trip = 0;
  function goTo(i) {
    const mine = (trip += 1), from = scrollY;
    const to = scrollY + story.getBoundingClientRect().top + STOPS[i] * size.h;
    if (calm.matches) { scrollTo({ top: to, behavior: "instant" }); return; }
    const time = clamp(Math.abs(to - from) * 0.9, 450, 1500), start = performance.now();
    const move = (now) => {
      if (mine !== trip) return;
      const t = clamp((now - start) / time);
      scrollTo({ top: mix(from, to, ease(t)), behavior: "instant" });
      if (t < 1) requestAnimationFrame(move);
    };
    requestAnimationFrame(move);
  }
  ["wheel", "touchstart", "keydown"].forEach((name) => addEventListener(name, () => { trip += 1; }, { passive: true }));

  function start() {
    measure();
    at = scrolled();
    clock = at >= SPILL ? LAST - 1 : 0;
    addEventListener("scroll", wake, { passive: true });
    new ResizeObserver(() => { measure(); wake(); }).observe(stage);
    addEventListener("pointermove", (event) => {
      if (event.pointerType !== "mouse" || calm.matches) return;
      pointer.x = (event.clientX / innerWidth) * 2 - 1;
      pointer.y = (event.clientY / innerHeight) * 2 - 1;
      if (at < 8) wake();
    }, { passive: true });
    front.addEventListener("click", () => { if (at < SPILL) goTo(1); });
    stops.forEach((stop, i) => stop.addEventListener("click", () => goTo(i)));
    // The keyboard reaches the words of a scene that is not on the stage yet.
    scenes.forEach((one, i) => one.addEventListener("focusin", () => {
      if (!one.classList.contains("here")) requestAnimationFrame(() => goTo(i));
    }));
    stage.classList.add("ready");
    wake();
    if (at > 0.1 || calm.matches) return;
    [back, front].forEach((half) => half.firstElementChild.animate([
      { transform: "translateY(-110vh) rotate(-8deg)", easing: "cubic-bezier(.5,0,.9,.55)" },
      { transform: "translateY(0) rotate(2deg)", offset: 0.5, easing: "cubic-bezier(.2,.6,.4,1)" },
      { transform: "translateY(-44px) rotate(-1.4deg)", offset: 0.68, easing: "cubic-bezier(.6,0,.8,.4)" },
      { transform: "translateY(0) rotate(.6deg)", offset: 0.84, easing: "cubic-bezier(.2,.6,.4,1)" },
      { transform: "translateY(-8px)", offset: 0.92, easing: "cubic-bezier(.6,0,.8,.4)" },
      { transform: "none" },
    ], { duration: 950 }));
  }

  return { show, start };
}
