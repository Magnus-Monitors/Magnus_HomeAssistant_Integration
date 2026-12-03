/**
 * Magnus Tank Card
 * A Lovelace card that shows one Magnus Monitors tank: a 270° level gauge,
 * volume, oil to fill, battery status, low-level alert, usage and time to empty.
 *
 * Only `entity` (the tank's Level sensor) is required. The card finds the
 * tank's other sensors through the entity registry by translation_key.
 *
 * Shipped inside the magnus_monitors integration, which serves this file and
 * loads it on every dashboard. Keep CARD_VERSION equal to the manifest version.
 */

const CARD_VERSION = "0.4.0";
const LOGO_URL = new URL("magnus-logo.png", import.meta.url).href;
const INTEGRATION = "magnus_monitors";

// translation_key -> fallback entity_id suffix (used if the registry lookup fails).
// battery has no translation_key so it relies on the fallback suffix only.
const SIBLINGS = {
  volume:        "_volume",
  to_fill:       "_to_fill",
  usage_rate:    "_usage_rate",
  days_to_empty: "_days_to_empty",
  capacity:      "_capacity",
  content:       "_content",
  threshold:     "_alert_threshold",
  last_reading:  "_last_reading",
  low_level:     "_low_level",
  battery:       "_battery",
};

const DEFAULT_THRESHOLD = 25;
const AMBER_BAND = 10;

// Gauge geometry: 270° arc, opening at the bottom.
const CX = 100;
const CY = 100;
const R = 80;
const ARC_LEN = 2 * Math.PI * R * 0.75;
const ARC_PATH = (() => {
  const rad = (deg) => (deg * Math.PI) / 180;
  const sx = CX + R * Math.cos(rad(135));
  const sy = CY + R * Math.sin(rad(135));
  const ex = CX + R * Math.cos(rad(45));
  const ey = CY + R * Math.sin(rad(45));
  return `M ${sx.toFixed(2)} ${sy.toFixed(2)} A ${R} ${R} 0 1 1 ${ex.toFixed(2)} ${ey.toFixed(2)}`;
})();

/** Map battery % to a human label and colour token. */
function batteryStatus(pct) {
  if (pct == null || !Number.isFinite(pct)) return null;
  if (pct >= 75) return { label: "Good",     color: "var(--mt-good)" };
  if (pct >= 50) return { label: "OK",       color: "var(--mt-warn)" };
  if (pct >= 25) return { label: "Low",      color: "var(--warning-color, #e3a33b)" };
  return           { label: "Critical",  color: "var(--mt-bad)" };
}

const STYLE = `
  :host {
    --mt-accent:  var(--magnus-accent-color, #4c5091);
    --mt-good:    var(--magnus-good-color, #5fb57a);
    --mt-warn:    var(--magnus-warning-color, #e3a33b);
    --mt-bad:     var(--magnus-critical-color, #d9534f);
    --mt-track:   var(--magnus-track-color, rgba(127, 135, 175, 0.12));
    --mt-panel:   var(--magnus-panel-color, rgba(127, 135, 175, 0.09));
    --mt-hilit:   var(--magnus-hilit-color, rgba(76, 80, 145, 0.08));
    --mt-hilit-b: var(--magnus-hilit-border, rgba(76, 80, 145, 0.20));
    --mt-line:    var(--divider-color, rgba(0, 0, 0, 0.12));
    --mt-text:    var(--primary-text-color, #1d1d25);
    --mt-muted:   var(--secondary-text-color, #6b6f80);
  }
  :host([dark]) {
    --mt-accent:  var(--magnus-accent-color, #a7abef);
    --mt-hilit:   var(--magnus-hilit-color, rgba(167, 171, 239, 0.08));
    --mt-hilit-b: var(--magnus-hilit-border, rgba(167, 171, 239, 0.20));
  }
  ha-card { overflow: hidden; color: var(--mt-text); }
  .header {
    position: relative; display: flex; align-items: center; justify-content: center;
    padding: 14px 48px; border-bottom: 1px solid var(--mt-line);
  }
  .title {
    margin: 0; font-size: 1.3rem; font-weight: 500; color: var(--mt-accent);
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .logo {
    position: absolute; left: 14px; top: 50%; transform: translateY(-50%);
    width: 28px; height: 28px; display: block;
  }
  .menu {
    position: absolute; right: 8px; top: 50%; transform: translateY(-50%);
    background: none; border: 0; padding: 8px; border-radius: 50%;
    color: var(--mt-muted); cursor: pointer; line-height: 0;
  }
  .menu:hover, .menu:focus-visible { background: var(--mt-panel); outline: none; }
  .body { padding: 16px 20px 20px; }
  .label {
    display: flex; align-items: center; gap: 8px; margin: 0 0 4px;
    font-size: 1rem; font-weight: 500;
  }
  .label ha-icon { --mdc-icon-size: 18px; color: var(--mt-muted); cursor: help; }
  .gauge { position: relative; width: 100%; max-width: 280px; margin: 0 auto; aspect-ratio: 1 / 0.9; }
  .gauge svg { width: 100%; height: 100%; display: block; overflow: visible; }
  .track, .fill { fill: none; stroke-width: 18; stroke-linecap: round; }
  .track { stroke: var(--mt-track); }
  .fill { transition: stroke-dashoffset 0.8s ease, stroke 0.4s ease; }
  .inner {
    fill: var(--ha-card-background, var(--card-background-color, #fff));
    filter: drop-shadow(0 4px 10px rgba(60, 64, 110, 0.12));
  }
  .readout {
    position: absolute; left: 0; right: 0; top: 50%; transform: translateY(-58%);
    text-align: center; pointer-events: none;
  }
  .value { font-size: clamp(3rem, 16vw, 4.4rem); font-weight: 700; line-height: 1; letter-spacing: -0.02em; }
  .unit  { font-size: 1.6rem; font-weight: 700; margin-left: 2px; }
  .sub   { color: var(--mt-muted); font-size: 1.05rem; margin-top: 2px; }
  .panel {
    display: grid; grid-template-columns: 1fr 1fr; border-radius: 16px; margin-top: 10px;
  }
  .panel.shaded  { background: var(--mt-panel); }
  .panel.hilit   { background: var(--mt-hilit); border: 1px solid var(--mt-hilit-b); }
  .panel.outlined { border: 1px solid var(--mt-line); }
  .stat { padding: 14px 18px; min-width: 0; }
  .stat + .stat { border-left: 1px solid var(--mt-line); }
  .stat .big {
    font-size: 1.2rem; font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .panel.shaded .stat .big,
  .panel.hilit  .stat .big { font-weight: 600; }
  .panel.hilit  .stat .big { color: var(--mt-accent); font-size: 1.25rem; }
  .stat .small { color: var(--mt-muted); font-size: 0.9rem; margin-top: 4px; }
  .hidden  { display: none; }
  .warning { padding: 16px; color: var(--error-color, #d9534f); }
  .sync {
    display: flex; align-items: center; justify-content: space-between;
    margin-top: 10px; padding: 10px 4px 0; border-top: 1px solid var(--mt-line);
  }
  .sync-label { font-size: 0.85rem; color: var(--mt-muted); }
  .sync-date  { font-size: 0.85rem; color: var(--mt-muted); text-align: right; }
`;

const TEMPLATE = `
  <ha-card>
    <div class="header">
      <img class="logo" src="${LOGO_URL}" alt="Magnus Monitors">
      <h2 class="title"></h2>
      <button class="menu" type="button" aria-label="More information">
        <ha-icon icon="mdi:dots-vertical"></ha-icon>
      </button>
    </div>
    <div class="body">
      <p class="label">Tank Level <ha-icon icon="mdi:information-outline"></ha-icon></p>
      <div class="gauge">
        <svg viewBox="0 -4 200 184" role="img">
          <path class="track" d="${ARC_PATH}"></path>
          <path class="fill" d="${ARC_PATH}" stroke-dasharray="${ARC_LEN.toFixed(2)}"
                stroke-dashoffset="${ARC_LEN.toFixed(2)}"></path>
          <circle class="inner" cx="${CX}" cy="${CY}" r="62"></circle>
        </svg>
        <div class="readout">
          <span class="value">—</span><span class="unit">%</span>
          <div class="sub">of capacity</div>
        </div>
      </div>

      <div class="panel hilit">
        <div class="stat"><div class="big" data-k="volume">—</div><div class="small">Volume</div></div>
        <div class="stat"><div class="big" data-k="to_fill">—</div><div class="small">Oil to fill</div></div>
      </div>

      <div class="panel shaded">
        <div class="stat"><div class="big" data-k="battery_st">—</div><div class="small">Battery</div></div>
        <div class="stat"><div class="big" data-k="low_alert">—</div><div class="small">Low alert</div></div>
      </div>

      <div class="panel shaded">
        <div class="stat"><div class="big" data-k="usage">—</div><div class="small">Avg Usage</div></div>
        <div class="stat"><div class="big" data-k="empty">—</div><div class="small">Est. time to empty</div></div>
      </div>

      <div class="panel outlined">
        <div class="stat"><div class="big" data-k="capacity">—</div><div class="small">Capacity</div></div>
        <div class="stat"><div class="big" data-k="content">—</div><div class="small">Content</div></div>
      </div>

      <div class="sync">
        <span class="sync-label">Last sync</span>
        <span class="sync-date" data-k="last_sync">—</span>
      </div>
    </div>
  </ha-card>
`;

function num(stateObj) {
  if (!stateObj) return null;
  const v = parseFloat(stateObj.state);
  return Number.isFinite(v) ? v : null;
}

function text(stateObj) {
  if (!stateObj || ["unknown", "unavailable", ""].includes(stateObj.state)) return null;
  return stateObj.state;
}

function humanizeDays(days) {
  if (days == null || !Number.isFinite(days) || days < 0) return null;
  const plural = (n, unit) => `${n} ${unit}${n === 1 ? "" : "s"}`;
  if (days < 1)   return "Under a day";
  if (days < 14)  return plural(Math.round(days), "day");
  if (days < 61)  return plural(Math.round(days / 7), "week");
  if (days < 730) return plural(Math.round(days / 30.44), "month");
  return plural(Math.round(days / 365.25), "year");
}

class MagnusTankCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = null;
    this._hass = null;
    this._ids = {};
    this._resolvedFor = null;
    this._lastKey = null;
  }

  static getStubConfig(hass) {
    const entry = Object.values(hass?.entities || {}).find(
      (e) => e.platform === INTEGRATION && e.translation_key === "level"
    );
    return { entity: entry ? entry.entity_id : "" };
  }

  static getConfigForm() {
    return {
      schema: [
        {
          name: "entity",
          required: true,
          selector: { entity: { filter: { integration: INTEGRATION, domain: "sensor" } } },
        },
        { name: "name", selector: { text: {} } },
      ],
      computeLabel: (s) =>
        ({ entity: "Tank level sensor", name: "Title (defaults to the tank name)" })[s.name],
    };
  }

  setConfig(config) {
    if (!config || !config.entity) {
      throw new Error("Choose the tank's level sensor (entity).");
    }
    this._config = { ...config };
    this._resolvedFor = null;
    this._lastKey = null;
    this._build();
    if (this._hass) this._update();
  }

  set hass(hass) {
    this._hass = hass;
    this.toggleAttribute("dark", Boolean(hass?.themes?.darkMode));
    if (this._config) this._update();
  }

  getCardSize() { return 11; }

  getGridOptions() { return { columns: 6, min_columns: 4, rows: "auto" }; }

  _build() {
    const root = this.shadowRoot;
    root.innerHTML = `<style>${STYLE}</style>${TEMPLATE}`;
    this._el = {
      title:      root.querySelector(".title"),
      menu:       root.querySelector(".menu"),
      info:       root.querySelector(".label ha-icon"),
      svg:        root.querySelector("svg"),
      fill:       root.querySelector(".fill"),
      value:      root.querySelector(".value"),
      unit:       root.querySelector(".unit"),
      volume:     root.querySelector('[data-k="volume"]'),
      to_fill:    root.querySelector('[data-k="to_fill"]'),
      battery_st: root.querySelector('[data-k="battery_st"]'),
      low_alert:  root.querySelector('[data-k="low_alert"]'),
      usage:      root.querySelector('[data-k="usage"]'),
      empty:      root.querySelector('[data-k="empty"]'),
      capacity:   root.querySelector('[data-k="capacity"]'),
      content:    root.querySelector('[data-k="content"]'),
      last_sync:  root.querySelector('[data-k="last_sync"]'),
    };
    this._el.menu.addEventListener("click", () => this._moreInfo(this._config.entity));
  }

  _moreInfo(entityId) {
    this.dispatchEvent(
      new CustomEvent("hass-more-info", { detail: { entityId }, bubbles: true, composed: true })
    );
  }

  _resolveSiblings() {
    const levelId = this._config.entity;
    const ids = {};
    const registry = this._hass.entities || {};
    const deviceId = registry[levelId]?.device_id;
    if (deviceId) {
      for (const e of Object.values(registry)) {
        if (e.device_id === deviceId && e.platform === INTEGRATION && e.translation_key in SIBLINGS) {
          ids[e.translation_key] = e.entity_id;
        }
      }
    }
    // Fallback: derive entity IDs from the level sensor's ID.
    const base = levelId.replace(/^sensor\./, "").replace(/_level$/, "");
    for (const [key, suffix] of Object.entries(SIBLINGS)) {
      if (ids[key]) continue;
      const domain = key === "low_level" ? "binary_sensor" : "sensor";
      const guess = `${domain}.${base}${suffix}`;
      if (this._hass.states[guess]) ids[key] = guess;
    }
    this._ids = ids;
    this._resolvedFor = levelId;
  }

  _update() {
    const hass = this._hass;
    const cfg  = this._config;
    if (this._resolvedFor !== cfg.entity) this._resolveSiblings();

    const st = (key) => (key === "level" ? hass.states[cfg.entity] : hass.states[this._ids[key]]);
    const level = st("level");

    const key =
      [level, ...Object.keys(SIBLINGS).map(st)].map((s) => s?.last_updated ?? "").join("|")
      + `|${cfg.name ?? ""}|${hass.locale?.language ?? ""}`;
    if (key === this._lastKey) return;
    this._lastKey = key;

    const el = this._el;
    if (!level) {
      el.title.textContent = cfg.name || "Magnus tank";
      el.value.textContent = "—";
      el.fill.style.strokeDashoffset = ARC_LEN;
      el.svg.setAttribute("aria-label", `Entity ${cfg.entity} not found`);
      return;
    }

    const lang = hass.locale?.language || hass.language || navigator.language;
    const fmt  = (v, digits = 0) =>
      new Intl.NumberFormat(lang, { maximumFractionDigits: digits }).format(v);

    // Title
    const deviceId   = hass.entities?.[cfg.entity]?.device_id;
    const deviceName = deviceId
      ? hass.devices?.[deviceId]?.name_by_user || hass.devices?.[deviceId]?.name
      : null;
    const friendly = (level.attributes.friendly_name || "").replace(/\s*Level$/i, "");
    el.title.textContent = cfg.name || deviceName || friendly || "Magnus tank";

    // Gauge
    const pct       = num(level);
    const threshold = num(st("threshold")) ?? DEFAULT_THRESHOLD;
    const clamped   = pct == null ? 0 : Math.max(0, Math.min(100, pct));
    el.fill.style.strokeDashoffset = (ARC_LEN * (1 - clamped / 100)).toFixed(2);
    const colour =
      pct == null             ? "var(--mt-track)"
      : pct <= threshold      ? "var(--mt-bad)"
      : pct <= threshold + AMBER_BAND ? "var(--mt-warn)"
      : "var(--mt-good)";
    el.fill.style.stroke                   = colour;
    el.value.style.color = el.unit.style.color = pct == null ? "var(--mt-muted)" : colour;
    el.value.textContent = pct == null ? "—" : fmt(Math.round(pct));
    el.unit.classList.toggle("hidden", pct == null);
    el.svg.setAttribute(
      "aria-label",
      pct == null
        ? "Tank level unavailable"
        : `Tank level ${fmt(pct, 1)}% of capacity, alert at ${fmt(threshold)}%`
    );

    const lastReading = text(st("last_reading"));
    el.info.title = [
      lastReading ? `Last reading: ${new Date(lastReading).toLocaleString(lang)}` : null,
      `Low-level alert at ${fmt(threshold)}%`,
    ].filter(Boolean).join("\n");

    // Volume + Oil to fill
    const volume = num(st("volume"));
    el.volume.textContent = volume == null ? "—" : `${fmt(volume)} L`;

    const toFill = num(st("to_fill"));
    el.to_fill.textContent = toFill == null ? "—" : `${fmt(toFill)} L`;

    // Battery status
    const batPct    = num(st("battery"));
    const batStatus = batteryStatus(batPct);
    el.battery_st.textContent  = batStatus ? batStatus.label : "—";
    el.battery_st.style.color  = batStatus ? batStatus.color : "var(--mt-muted)";

    // Low alert (binary_sensor: "on" = active)
    const lowLevel = hass.states[this._ids.low_level];
    const lowActive = lowLevel?.state === "on";
    if (!lowLevel) {
      el.low_alert.textContent = "—";
      el.low_alert.style.color = "var(--mt-muted)";
    } else {
      el.low_alert.textContent = lowActive ? "Active" : "Off";
      el.low_alert.style.color = lowActive ? "var(--mt-bad)" : "var(--mt-good)";
    }

    // Usage + Days to empty
    const usage = num(st("usage_rate"));
    el.usage.textContent = usage == null ? "—" : `${fmt(usage, usage < 10 ? 1 : 0)} L/day`;

    el.empty.textContent = humanizeDays(num(st("days_to_empty"))) ?? "—";

    // Capacity + Content
    const capacity = num(st("capacity"));
    el.capacity.textContent = capacity == null ? "—" : `${fmt(capacity)} L`;
    el.content.textContent  = text(st("content")) ?? "—";

    // Last sync
    const lastReadingRaw = text(st("last_reading"));
    el.last_sync.textContent = lastReadingRaw
      ? new Date(lastReadingRaw).toLocaleString(lang, {
          day: "numeric", month: "short", year: "numeric",
          hour: "2-digit", minute: "2-digit",
        })
      : "—";
  }
}

if (!customElements.get("magnus-tank-card")) {
  customElements.define("magnus-tank-card", MagnusTankCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "magnus-tank-card",
    name: "Magnus Tank",
    description: "Level gauge, volume, battery status and usage for one Magnus Monitors tank.",
    preview: true,
    documentationURL: "https://github.com/Magnus-Monitors/Magnus_HomeAssistant_Integration",
  });
  console.info(`%c MAGNUS-TANK-CARD %c ${CARD_VERSION} `, "color:#fff;background:#4c5091", "");
}
