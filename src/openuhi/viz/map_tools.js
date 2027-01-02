// Search box, share link and legend for map.html. Plain JavaScript on top of Leaflet, inlined by maps.py.
// Data shown here is land SURFACE temperature. Every label must keep saying so: it is not air temperature.

/** "lat, lon" to [lat, lon], or null. */
function parseLatLon(text) {
  const m = String(text).trim().match(/^(-?\d+(?:\.\d+)?)\s*[,\s]\s*(-?\d+(?:\.\d+)?)$/);
  if (!m) return null;
  const [lat, lon] = [Number(m[1]), Number(m[2])];
  return Math.abs(lat) <= 90 && Math.abs(lon) <= 180 ? [lat, lon] : null;
}

/** "#16/-33.4489/-70.6693" to { zoom, at }, or null. */
function parseHash(hash) {
  const m = String(hash).match(/^#(\d{1,2})\/(-?[\d.]+)\/(-?[\d.]+)$/);
  const at = m && parseLatLon(`${m[2]},${m[3]}`);
  return at ? { zoom: Math.min(Number(m[1]), 19), at } : null;
}

/** Four decimals, about 11 m: enough for a 250 m cell without pointing at a door. */
function formatHash(zoom, at) {
  return `#${zoom}/${at[0].toFixed(4)}/${at[1].toFixed(4)}`;
}

/** The cell that contains the point: { value: surface temperature in °C, estimated }, or null without data. */
function surfaceAt(grid, at) {
  const mLat = 111320;
  const mLon = mLat * Math.cos((at[0] * Math.PI) / 180);
  let best = null;
  let bestD = Infinity;
  let axisDistance = Infinity;
  for (let i = 0; i < grid.cells.length; i += 4) {
    const dy = (grid.lat0 + grid.cells[i] / 1e5 - at[0]) * mLat;
    const dx = (grid.lon0 + grid.cells[i + 1] / 1e5 - at[1]) * mLon;
    const d = dx * dx + dy * dy;
    if (d < bestD) {
      best = i;
      bestD = d;
      axisDistance = Math.max(Math.abs(dx), Math.abs(dy));
    }
  }
  // Allow 3% for the slight rotation of the grid relative to north.
  if (best === null || axisDistance > (grid.size_m / 2) * 1.03) return null;
  return { value: grid.cells[best + 2] / 10, estimated: grid.cells[best + 3] === 1 };
}

/** Text of the popup: { title, detail } for a surface temperature or null. */
function describe(cfg, value) {
  if (value === null) return { title: "No data here", detail: "This map has no measurement for this spot." };
  const diff = Math.round(value * 10 - cfg.reference_c * 10) / 10;
  const side = diff < 0 ? "cooler" : "hotter";
  const vs = diff === 0 ? "Same as" : `${Math.abs(diff).toFixed(1)} °C ${side} than`;
  return {
    title: `Surface: ${value.toFixed(1)} °C`,
    detail: `${vs} the cool reference (${cfg.reference_c.toFixed(1)} °C).`,
  };
}

/** Request to the geocoder: the typed text and the box of the city, nothing about the visitor. */
function searchUrl(cfg, query) {
  const params = { q: query, format: "jsonv2", limit: "5", viewbox: cfg.bbox.join(","), bounded: "1" };
  return `${cfg.search_url}?${new URLSearchParams(params)}`;
}

/** Credit links added to Leaflet's attribution control. */
function attributionHtml(cfg) {
  const link = (href, label) => `<a href="${href}" target="_blank" rel="noopener">${label}</a>`;
  return `<span class="uhi-credit">${link(cfg.project_url, "OpenUHI")} · ${link(cfg.add_city_url, "Map your city")}</span>`;
}

function addMapTools(map, layerControl, cfg) {
  const el = (tag, props, ...children) => {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...children);
    return node;
  };
  // Leaflet looks for the control from the clicked button upwards, and misses it if the click removed that button.
  const keepClicks = (node) => {
    L.DomEvent.disableClickPropagation(node);
    node.addEventListener("click", (e) => e.stopPropagation());
  };
  const control = (position, node) => {
    const c = L.control({ position });
    c.onAdd = () => {
      keepClicks(node);
      L.DomEvent.disableScrollPropagation(node);
      return node;
    };
    return c.addTo(map);
  };
  // Opened as a local file there is no address to share and no Referer, which the geocoder's policy requires.
  const online = /^https?:$/.test(location.protocol);

  if (map.getSize().x < 640) {
    layerControl.remove();
    layerControl.options.collapsed = true;
    layerControl.addTo(map);
  }

  if (map.attributionControl && cfg.project_url && cfg.add_city_url) {
    map.attributionControl.addAttribution(attributionHtml(cfg));
  }

  // ---------- legend ----------
  const { vmin, vmax, colors } = cfg.scale;
  const zero = (100 * (0 - vmin)) / (vmax - vmin);
  const ticks = el("div", { className: "uhi-ticks" },
    el("span", {}, String(Math.round(vmin) || 0)), el("span", {}, `+${Math.round(vmax)} °C`));
  if (zero > 10 && zero < 75) {
    const mid = el("span", { className: "uhi-zero" }, "0");
    mid.style.left = `${zero}%`;
    ticks.append(mid);
  }
  const bar = el("div", { className: "uhi-bar" });
  bar.style.background = `linear-gradient(to right, ${colors.join(",")})`;
  control("bottomleft", el("div", { className: "uhi-box uhi-legend" },
    el("strong", {}, "Surface heat island"), bar, ticks,
    el("small", {}, "Compared with the city's cool reference. Roofs and ground, not air.")));

  // ---------- one place: popup and link ----------
  const popup = L.popup({ maxWidth: 250, autoPanPaddingTopLeft: [10, 110], autoPanPaddingBottomRight: [10, 20] });
  function show(at) {
    const cell = surfaceAt(cfg.grid, at);
    const { title, detail } = describe(cfg, cell && cell.value);
    const box = el("div", { className: "uhi-place" }, el("strong", {}, title), el("p", {}, detail));
    keepClicks(box);
    if (cell) {
      if (cell.estimated) {
        box.append(el("small", {}, "Estimated: the satellite product has a gap here, filled from its raw readings."));
      }
      box.append(el("small", {}, `Roofs and ground, not air. Landsat, mid-morning, ${cfg.period}, ` +
        `averaged over ${Math.round(cfg.grid.size_m)} m.`));
    }
    if (online) {
      const hash = formatHash(map.getZoom(), at);
      const link = location.href.replace(/[?#].*$/, "") + hash;
      history.replaceState(null, "", hash);
      const button = el("button", { type: "button" }, "Share this place");
      button.onclick = async () => {
        try {
          if (navigator.share && matchMedia("(pointer: coarse)").matches) await navigator.share({ url: link });
          else {
            await navigator.clipboard.writeText(link);
            button.textContent = "Link copied";
          }
        } catch (e) {
          if (e.name !== "AbortError") button.replaceWith(el("input", { readOnly: true, value: link }));
        }
      };
      box.append(button);
    }
    map.eachLayer((layer) => layer.closeTooltip && layer.closeTooltip());
    popup.setLatLng(at).setContent(box).openOn(map);
  }
  function goTo(at, zoom) {
    map.setView(at, zoom, { animate: false });
    show(at);
  }
  map.on("click", (e) => show([e.latlng.lat, e.latlng.lng]));
  const fromLink = () => {
    const place = parseHash(location.hash);
    if (place) goTo(place.at, place.zoom);
  };
  window.addEventListener("hashchange", fromLink);

  // ---------- search ----------
  if (cfg.search_url && online) {
    const input = el("input", { type: "search", placeholder: `Address in ${cfg.city}`, maxLength: 200 });
    input.setAttribute("aria-label", input.placeholder);
    const button = el("button", { type: "submit" }, "Search");
    const status = el("div", { className: "uhi-status" });
    status.setAttribute("role", "status");
    const form = el("form", { className: "uhi-box uhi-search" }, el("div", {}, input, button), status,
      el("small", {}, "On Search, this text goes to ",
        el("a", { href: "https://nominatim.org/", target: "_blank", rel: "noopener" }, "OpenStreetMap's Nominatim"),
        ". Nothing is sent while you type."));
    const answers = new Map(); // the policy asks not to repeat a query
    let last = -Infinity;

    const lookUp = async (query) => {
      if (answers.has(query)) return answers.get(query);
      // At most one request per second: https://operations.osmfoundation.org/policies/nominatim/
      await new Promise((done) => setTimeout(done, Math.max(0, last + 1100 - Date.now())));
      last = Date.now();
      const res = await fetch(searchUrl(cfg, query), { signal: AbortSignal.timeout(12000) });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const places = (await res.json())
        .map((r) => ({ name: r.display_name, at: parseLatLon(`${r.lat},${r.lon}`) }))
        .filter((p) => p.at);
      answers.set(query, places);
      return places;
    };

    form.onsubmit = async (e) => {
      e.preventDefault();
      const query = input.value.trim().replace(/\s+/g, " ");
      if (!query) return;
      const point = parseLatLon(query);
      status.replaceChildren();
      if (point) return goTo(point, 16);
      button.disabled = true;
      status.textContent = "Searching…";
      try {
        const places = await lookUp(query);
        status.replaceChildren();
        if (!places.length) status.textContent = `Not found in this map of ${cfg.city}. Try the street and number only.`;
        else if (places.length === 1) goTo(places[0].at, 16);
        else {
          status.append(...places.map((p) => {
            const choice = el("button", { type: "button", className: "uhi-choice" }, p.name);
            choice.onclick = () => {
              status.replaceChildren();
              goTo(p.at, 16);
            };
            return choice;
          }));
        }
      } catch {
        status.textContent = "The search did not answer. You can still click your place on the map.";
      } finally {
        button.disabled = false;
      }
    };
    control("topleft", form);
    // First in its corner, above the zoom buttons.
    form.parentNode.prepend(form);
  }
  fromLink();
}

if (typeof module !== "undefined") {
  module.exports = { parseLatLon, parseHash, formatHash, surfaceAt, describe, searchUrl, attributionHtml, addMapTools };
}
