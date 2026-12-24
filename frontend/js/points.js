/*
  The points page: the converter. The rest of the page is written by the server.
*/

import { startConverter } from "./converter.js";
import { loadCatalog, sayNoCards } from "./data.js";
import { my } from "./store.js";

loadCatalog().then((catalog) => {
  // Start on the points of a card they have.
  const own = my.cards.map((id) => catalog.byId.get(id)?.program)
    .find((code) => code && catalog.program[code].unit !== "riyal");
  startConverter(catalog, own);
}).catch(() => sayNoCards(document.querySelector(".convert")));
