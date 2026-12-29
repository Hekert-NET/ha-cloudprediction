/** Solar Irradiance Forecast card; no network calls or external dependencies. */
const QUARTER = 15 * 60 * 1000;
const MAX_AGE = 60 * 60 * 1000;
const number = (value) => typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 1500;
const utc = (value) => typeof value === "string" && /(?:Z|\+00:00)$/.test(value) ? Date.parse(value) : NaN;
const escape = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));

/** Validate the whole forecast atomically. Do not invent missing or night values. */
export function forecastView(state, now = Date.now()) {
  if (!state) return { error: "missing_entity" };
  if (state.state === "unavailable" || state.state === "unknown") return { error: "unavailable" };
  if (typeof state.state !== "string" || !state.state.trim() || !number(Number(state.state))) return { error: "invalid" };
  const a = state.attributes ?? {};
  const issued = utc(a.issued_at), available = utc(a.available_at);
  if (!Number.isFinite(issued) || !Number.isFinite(available) || available < issued) return { error: "invalid" };
  if (now - issued >= MAX_AGE || issued > now + 60000 || available > now + 120000) return { error: "stale" };
  if (!Array.isArray(a.forecast) || ![16, 96].includes(a.forecast.length)) return { error: "invalid" };
  let expected = issued;
  const rows = [];
  for (const raw of a.forecast) {
    const start = utc(raw?.start), end = utc(raw?.end), value = raw?.irradiance_w_m2;
    if (start !== expected || start % QUARTER !== 0 || end - start !== QUARTER || !number(value)) return { error: "invalid" };
    rows.push({start, end, value});
    expected = end;
  }
  const current = rows.find(row => row.start <= now && now < row.end);
  if (!current) return { error: "stale" };
  const future = rows.filter(row => row.end > now);
  return {current, rows: future, start: now, end: rows.at(-1).end, issued, available,
    peak: Math.max(...future.map(row => row.value)), source: a.source, location: a.location,
    municipality: a.municipality, horizon: rows.length};
}

/** Format in Home Assistant's time zone, including date around midnight and DST. */
export function localFormatter(language, timeZone, detailed = false) {
  const options = {hour: "2-digit", minute: "2-digit", hourCycle: "h23",
    ...(detailed ? {weekday:"short", day:"numeric", month:"short", timeZoneName:"short"} : {})};
  try { return new Intl.DateTimeFormat(language || "en", {...options, timeZone}); }
  catch { return new Intl.DateTimeFormat("en", options); }
}

const strings = {
  en: { title:"Solar irradiance forecast", now:"Now", peak:"Peak remaining", until:"Forecast until", quarter:"Forecast quarter",
    issued:"Issued", source:"Source", unavailable:"The forecast sensor is unavailable. Check the integration and its next refresh.",
    missing_entity:"Choose a Solar Irradiance Forecast sensor in the card editor.",
    invalid:"The forecast contains invalid or incomplete data. No graph can be drawn.",
    stale:"The forecast is expired or has no current quarter. Waiting for fresh data.",
    entity:"Forecast sensor", custom_title:"Title (optional)", select:"Choose a sensor", hours:"forecast hours", keyboard:"Explore forecast quarters" },
  nl: { title:"Zonnestraling voorspelling", now:"Nu", peak:"Hoogste verwachting", until:"Verwachting tot", quarter:"Kwartierverwachting",
    issued:"Uitgegeven", source:"Bron", unavailable:"De voorspelling is niet beschikbaar. Controleer de integratie en de volgende vernieuwing.",
    missing_entity:"Kies een zonnestralingvoorspellingssensor in de kaartinstellingen.",
    invalid:"De voorspelling bevat ongeldige of onvolledige gegevens. Geen grafiek beschikbaar.",
    stale:"De voorspelling is verlopen of mist het huidige kwartier. Wacht op verse gegevens.",
    entity:"Voorspellingssensor", custom_title:"Titel (optioneel)", select:"Kies een sensor", hours:"uur voorspelling", keyboard:"Bekijk de kwartieren" }
};
const labels = hass => strings[hass?.language?.split("-")[0]] || strings.en;
const candidates = hass => Object.entries(hass?.states ?? {}).filter(([id,state]) => id.startsWith("sensor.") &&
  (Array.isArray(state.attributes?.forecast) && state.attributes?.device_class === "irradiance" || id.startsWith("sensor.cloudprediction_")))
  .map(([id]) => id).sort();
const formatValue = (value, language) => new Intl.NumberFormat(language || "en", {maximumFractionDigits:1}).format(value);
const formatDate = (ms, lang, timeZone) => {
  const options = {weekday:"short",day:"numeric",month:"short"};
  try { return new Intl.DateTimeFormat(lang,{...options,timeZone}).format(ms); }
  catch { return new Intl.DateTimeFormat("en",options).format(ms); }
};
const W = 400, H = 202, LEFT = 40, RIGHT = 13, TOP = 16, BOTTOM = 34;
const plotW = W - LEFT - RIGHT, plotH = H - TOP - BOTTOM;
const cardCSS = `
:host{display:block;color:var(--primary-text-color)}
ha-card{overflow:hidden;padding:18px;box-sizing:border-box}
.top{display:flex;align-items:center;justify-content:space-between;gap:12px}
h2{font-size:var(--ha-heading-card-title-font-size,1.15rem);font-weight:600;line-height:1.35;margin:0}
.sub,.small,.footer{font-size:.77rem;color:var(--secondary-text-color);line-height:1.4}
.sub{margin:4px 0 0}.badge{border:1px solid var(--divider-color);border-radius:1rem;padding:4px 8px;white-space:nowrap;font-size:.73rem;color:var(--secondary-text-color)}
.metrics{display:grid;grid-template-columns:1.2fr 1fr 1.1fr;gap:8px;margin:17px 0 8px}
.metric{min-width:0;background:var(--secondary-background-color,var(--card-background-color));border:1px solid var(--divider-color);border-radius:12px;padding:10px}
.metric>strong{display:block;white-space:nowrap;font-size:clamp(.95rem,3vw,1.35rem);font-variant-numeric:tabular-nums;margin:4px 0;line-height:1.2}
.metric.current>strong{color:var(--accent-color,var(--primary-color))}
.unit{font-size:.7rem;font-weight:normal}.plot{position:relative;margin:7px -3px 0}
svg{display:block;width:100%;height:auto;max-height:300px;touch-action:pan-y;overflow:visible}
.grid{stroke:var(--divider-color);stroke-width:1;stroke-dasharray:3 4}
.axis{fill:var(--secondary-text-color);font-size:11px;font-variant-numeric:tabular-nums}
.area{fill:var(--accent-color,var(--primary-color));opacity:.15}
.line{stroke:var(--accent-color,var(--primary-color));stroke-linejoin:round;stroke-linecap:round;stroke-width:2.4;fill:none;vector-effect:non-scaling-stroke}
.marker{stroke:var(--primary-text-color);stroke-width:1;stroke-dasharray:3 3;opacity:.65}
.selected{fill:var(--accent-color,var(--primary-color));stroke:var(--card-background-color);stroke-width:1.5}
.detail{display:flex;align-items:center;justify-content:space-between;gap:10px;border:1px solid var(--divider-color);border-radius:8px;padding:8px 10px;min-height:24px;font-size:.82rem}
.detail strong{white-space:nowrap;font-variant-numeric:tabular-nums;color:var(--accent-color,var(--primary-color))}
.range{width:100%;margin:7px 0 3px;accent-color:var(--accent-color,var(--primary-color))}
.footer{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-top:8px}
.error{padding:10px 0 4px;color:var(--secondary-text-color);display:flex;align-items:center;gap:10px;line-height:1.5}
@media(max-width:370px){ha-card{padding:12px}.metrics{gap:4px}.metric{padding:8px 5px}.metric>strong{font-size:.94rem}.unit{font-size:.64rem}.detail{font-size:.75rem}}
`;

class SolarIrradianceForecastCard extends (globalThis.HTMLElement ?? class {}) {
  constructor() {
    super();
    this.attachShadow({mode:"open"});
    this._selectedStart = undefined;
  }
  static getConfigElement() { return document.createElement("solar-irradiance-forecast-card-editor"); }
  static getStubConfig(hass) { return {entity:candidates(hass)[0] || ""}; }
  setConfig(config) {
    if (!config || typeof config !== "object") throw new Error("Specify a sensor entity");
    this._config = config;
    this._selectedStart = undefined;
    this._state = undefined;
    this.render();
  }
  set hass(hass) {
    this._hass = hass;
    const state = hass.states?.[this._config?.entity];
    const lang = hass.language;
    const timeZone = hass.config?.time_zone;
    if (this._state !== state || this._language !== lang || this._timeZone !== timeZone) {
      this._state = state;
      this._language = lang;
      this._timeZone = timeZone;
      this.render();
    }
  }
  connectedCallback() {
    this.render();
    this._timer = setInterval(() => this.render(), 60000);
  }
  disconnectedCallback() { clearInterval(this._timer); }
  getCardSize() { return 5; }
  render() {
    if (!this._config || !this.shadowRoot) return;
    const t = labels(this._hass);
    const title = this._config.title || t.title;
    const view = forecastView(this._state);
    if (view.error) {
      this.shadowRoot.innerHTML = `<style>${cardCSS}</style><ha-card><h2>${escape(title)}</h2><div class="error"><ha-icon icon="mdi:weather-cloudy-alert"></ha-icon><span>${escape(t[view.error])}</span></div></ha-card>`;
      return;
    }
    const lang = this._language || "en", fmt = localFormatter(lang,this._timeZone), long = localFormatter(lang,this._timeZone,true);
    const value = v => formatValue(v,lang);
    const x = ms => LEFT + (Math.max(view.start,ms)-view.start)/(view.end-view.start)*plotW;
    const max = Math.max(100, Math.ceil(view.peak/100)*100);
    const y = v => TOP + plotH * (1-v/max);
    const base = y(0);
    const path = view.rows.map((r,i) => `${i===0?"M":"V"} ${i===0?x(r.start)+" "+y(r.value):y(r.value)} H ${x(r.end)}`).join(" ");
    const area = `${path} L ${x(view.end)} ${base} L ${LEFT} ${base} Z`;
    const grid = [0,.5,1].map(f => `<line class="grid" x1="${LEFT}" y1="${y(max*f)}" x2="${W-RIGHT}" y2="${y(max*f)}"/><text class="axis" x="${LEFT-6}" y="${y(max*f)+4}" text-anchor="end">${escape(value(max*f))}</text>`).join("");
    const ticks = [0,.25,.5,.75,1].map((f,i) => {
      const ms = view.start+(view.end-view.start)*f;
      return `<text class="axis" x="${LEFT+plotW*f}" y="${H-12}" text-anchor="${i===0?"start":i===4?"end":"middle"}">${escape(i===0?t.now:fmt.format(ms))}</text>`;
    }).join("");
    this.shadowRoot.innerHTML = `<style>${cardCSS}</style><ha-card><div class="top"><div><h2>${escape(title)}</h2><div class="sub">${escape([view.location,view.municipality].filter(Boolean).join(" · "))}</div></div><div class="badge">${view.horizon/4} ${escape(t.hours)}</div></div>
      <div class="metrics"><div class="metric current"><div class="small">${escape(t.now)}</div><strong>${escape(value(view.current.value))} <span class="unit">W/m²</span></strong></div>
      <div class="metric"><div class="small">${escape(t.peak)}</div><strong>${escape(value(view.peak))} <span class="unit">W/m²</span></strong></div>
      <div class="metric"><div class="small">${escape(t.until)}</div><strong>${escape(fmt.format(view.end))}</strong><div class="small">${escape(formatDate(view.end,lang,this._timeZone))}</div></div></div>
      <div class="plot"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${escape(t.title)}"><text class="axis" x="0" y="10">W/m²</text>${grid}<path class="area" d="${area}"/><path class="line" d="${path}"/><line class="marker" x1="${LEFT}" y1="${TOP}" x2="${LEFT}" y2="${base}"/>${ticks}<line id="selection" class="marker" y1="${TOP}" y2="${base}"/><circle id="point" class="selected" r="4.3"/></svg></div>
      <div class="detail" aria-live="polite"><span id="detail-time"></span><strong id="detail-value"></strong></div>
      <input class="range" type="range" min="0" max="${view.rows.length-1}" step="1" aria-label="${escape(t.keyboard)}">
      <div class="footer"><span>${escape(t.issued)}: ${escape(long.format(view.issued))}</span><span>${escape(t.source)}: ${escape(view.source || "—")}</span></div></ha-card>`;
    const $ = sel => this.shadowRoot.querySelector(sel);
    const svg = $("svg"), slider = $(".range");
    // Preserve selected timestamp rather than shifting selection on quarter change.
    const retained = view.rows.findIndex(row => row.start===this._selectedStart);
    const select = index => {
      const i = Math.max(0,Math.min(view.rows.length-1,index));
      const row = view.rows[i];
      this._selectedStart = row.start;
      const at = x((Math.max(view.start,row.start)+row.end)/2);
      $("#selection").setAttribute("x1",at); $("#selection").setAttribute("x2",at);
      $("#point").setAttribute("cx",at); $("#point").setAttribute("cy",y(row.value));
      $("#detail-time").textContent=long.format(row.start)+" – "+fmt.format(row.end);
      $("#detail-value").textContent=value(row.value)+" W/m²";
      slider.value=String(i);
      slider.setAttribute("aria-valuetext",long.format(row.start)+": "+value(row.value)+" W/m²");
    };
    select(retained >= 0 ? retained : 0);
    slider.addEventListener("input",()=>select(Number(slider.value)));
    const fromPointer = event => {
      const matrix=svg.getScreenCTM();
      if (!matrix) return;
      const point = svg.createSVGPoint(); point.x=event.clientX; point.y=event.clientY;
      const local = point.matrixTransform(matrix.inverse());
      let ratio=Math.max(0,Math.min(1,(local.x-LEFT)/plotW));
      const ms=view.start+ratio*(view.end-view.start);
      const index=view.rows.findIndex(row=>row.start<=ms && ms<row.end);
      select(index>=0?index:view.rows.length-1);
    };
    svg.addEventListener("pointermove",fromPointer);
    svg.addEventListener("pointerdown",fromPointer);
  }
}

class SolarIrradianceForecastCardEditor extends (globalThis.HTMLElement ?? class {}) {
  constructor() {
    super();
    this.attachShadow({mode:"open"});
    this.shadowRoot.innerHTML = `<style>:host{display:block}label{display:block;font-size:.85rem;color:var(--secondary-text-color);margin:14px 0 5px}input,select{box-sizing:border-box;width:100%;padding:12px;border:1px solid var(--divider-color);border-radius:6px;color:var(--primary-text-color);background:var(--card-background-color);font:inherit}</style>
      <label id="entity-label" for="entity"></label><select id="entity"></select>
      <label id="title-label" for="title"></label><input id="title" type="text">`;
    this._entity = this.shadowRoot.querySelector("#entity");
    this._title = this.shadowRoot.querySelector("#title");
    const change = () => {
      this._config = {...this._config, entity:this._entity.value, title:this._title.value};
      this.dispatchEvent(new CustomEvent("config-changed", {
        detail:{config:this._config}, bubbles:true, composed:true,
      }));
    };
    this._entity.addEventListener("change",change);
    this._title.addEventListener("change",change);
  }
  setConfig(config) {
    const titleChanged = config.title !== this._config?.title;
    this._config = config;
    if (titleChanged || this.shadowRoot.activeElement !== this._title) {
      this._title.value = config.title ?? "";
    }
    this.render();
  }
  set hass(hass) {
    this._hass = hass;
    this.render();
  }
  render() {
    if (!this._config || !this._hass) return;
    const t = labels(this._hass);
    this.shadowRoot.querySelector("#entity-label").textContent = t.entity;
    this.shadowRoot.querySelector("#title-label").textContent = t.custom_title;
    const ids = [...new Set([this._config.entity,...candidates(this._hass)].filter(Boolean))];
    const options = [["",t.select],...ids.map(id => [id, (this._hass.states[id]?.attributes?.friendly_name || id) + " · " + id])];
    const signature = JSON.stringify(options);
    if (signature !== this._optionsSignature) {
      this._entity.replaceChildren(...options.map(([value,label]) => {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = label;
        return option;
      }));
      this._optionsSignature = signature;
    }
    if (this._entity.value !== (this._config.entity || "")) {
      this._entity.value = this._config.entity || "";
    }
  }
}
if (globalThis.customElements) {
  if (!customElements.get("solar-irradiance-forecast-card")) customElements.define("solar-irradiance-forecast-card",SolarIrradianceForecastCard);
  if (!customElements.get("solar-irradiance-forecast-card-editor")) customElements.define("solar-irradiance-forecast-card-editor",SolarIrradianceForecastCardEditor);
  window.customCards = window.customCards || [];
  if (!window.customCards.some(card=>card.type==="solar-irradiance-forecast-card")) window.customCards.push({
    type:"solar-irradiance-forecast-card",name:"Solar Irradiance Forecast",description:"A responsive local-time graph of your forecast quarters.",preview:true
  });
}
