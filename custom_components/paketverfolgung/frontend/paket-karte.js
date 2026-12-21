/**
 * Paketkarte: Dashboard-Karte der Integration „Paketverfolgung“.
 *
 * Wird von der Integration selbst ausgeliefert und findet die Pakete ohne
 * Konfiguration. Kein Build-Schritt, keine Abhängigkeiten.
 */

const DOMAIN = "paketverfolgung";
const CARD_TYPE = "paket-karte";
const TZ = "Europe/Berlin"; // Alle Paketdienste liefern nach deutscher Zeit.
const PENDING_MS = 60_000;

const TEXTS = {
  de: {
    title: "Pakete",
    open: (n) => `${n} offen`,
    nothingToday: "Heute kommt nichts",
    todayBetween: "Heute zwischen",
    today: "Heute",
    todayShort: "heute",
    tomorrow: "Morgen",
    tomorrowShort: "morgen",
    alsoToday: "Außerdem heute",
    isNew: "Neu hinzugefügt",
    problem: "Problem",
    pickup: "Abholbereit",
    noDate: "Ohne Termin",
    delivered: "Zugestellt",
    from: (t) => `ab ${t}`,
    until: (t) => `bis ${t}`,
    vanishes: (d) => `verschwindet am ${d}`,
    notFoundHint:
      "Noch nicht gefunden. Nach dem Versand kann das einen Tag dauern.",
    noData: "Noch keine Daten",
    outage: (c) => `${c || "Der Paketdienst"} lässt sich gerade nicht abfragen`,
    lastState: (s) => `Zuletzt gemeldet: ${s}`,
    unknownCarrier: "Neu",
    number: "Nr.",
    openAt: (c) => `Bei ${c} öffnen`,
    remove: (n) => `${n} entfernen`,
    removeAsk: "Paket nicht mehr verfolgen?",
    removeYes: "Entfernen",
    cancel: "Abbrechen",
    newNumber: "Neue Sendungsnummer",
    newName: "Name (optional)",
    add: "Hinzufügen",
    pending: (n) => `${n} wird abgefragt …`,
    empty: "Keine Pakete unterwegs",
    emptyHint:
      "Trage eine Sendungsnummer ein. Den Paketdienst erkennt die Karte selbst.",
    emptyHintNoForm: "Neue Pakete erscheinen hier von selbst.",
    step: (n, s) => `Schritt ${n} von 4: ${s}`,
    steps: ["Angekündigt", "Unterwegs", "In Zustellung", "Zugestellt"],
    failed: "Das hat nicht geklappt.",
    errors: {
      invalid_number: "Das ist keine gültige Sendungsnummer.",
      already_tracked: "Dieses Paket wird schon verfolgt.",
      not_tracked: "Dieses Paket wird nicht mehr verfolgt.",
      not_loaded: "Die Paketverfolgung ist nicht eingerichtet.",
    },
    description: "Zeigt deine Pakete mit Zustellfenster und Verlauf.",
  },
  en: {
    title: "Parcels",
    open: (n) => `${n} open`,
    nothingToday: "Nothing arrives today",
    todayBetween: "Today between",
    today: "Today",
    todayShort: "today",
    tomorrow: "Tomorrow",
    tomorrowShort: "tomorrow",
    alsoToday: "Also today",
    isNew: "Recently added",
    problem: "Problem",
    pickup: "Ready for pickup",
    noDate: "No date yet",
    delivered: "Delivered",
    from: (t) => `from ${t}`,
    until: (t) => `until ${t}`,
    vanishes: (d) => `disappears on ${d}`,
    notFoundHint: "Not found yet. This can take a day after shipping.",
    noData: "No data yet",
    outage: (c) => `${c || "The carrier"} cannot be reached right now`,
    lastState: (s) => `Last reported: ${s}`,
    unknownCarrier: "New",
    number: "No.",
    openAt: (c) => `Open at ${c}`,
    remove: (n) => `Remove ${n}`,
    removeAsk: "Stop tracking this parcel?",
    removeYes: "Remove",
    cancel: "Cancel",
    newNumber: "New tracking number",
    newName: "Name (optional)",
    add: "Add",
    pending: (n) => `Looking up ${n} …`,
    empty: "No parcels on the way",
    emptyHint: "Enter a tracking number. The carrier is detected automatically.",
    emptyHintNoForm: "New parcels show up here automatically.",
    step: (n, s) => `Step ${n} of 4: ${s}`,
    steps: ["Announced", "In transit", "Out for delivery", "Delivered"],
    failed: "That did not work.",
    errors: {
      invalid_number: "This is not a valid tracking number.",
      already_tracked: "This parcel is already being tracked.",
      not_tracked: "This parcel is no longer tracked.",
      not_loaded: "Parcel tracking is not set up.",
    },
    description: "Shows your parcels with delivery window and history.",
  },
};

const EDITOR_LABELS = {
  de: {
    title: "Titel (optional)",
    layout: "Darstellung",
    full: "Ausführlich",
    compact: "Kompakt, eine Zeile je Paket",
    hide_add: "Eingabefeld ausblenden",
    hide_delivered: "Zugestellte Pakete ausblenden",
  },
  en: {
    title: "Title (optional)",
    layout: "Layout",
    full: "Detailed",
    compact: "Compact, one line per parcel",
    hide_add: "Hide the input field",
    hide_delivered: "Hide delivered parcels",
  },
};

const STEP = { announced: 1, in_transit: 2, out_for_delivery: 3, delivered: 4 };
const CARRIERS = { DHL: "dhl", GLS: "gls", Hermes: "hermes", DPD: "dpd" };

const icon = (paths, size = 20) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
const ICON = {
  truck: icon(
    '<path d="M2 6h12v11H2z"/><path d="M14 10h4l4 4v3h-8z"/><circle cx="7" cy="18" r="2" fill="currentColor"/><circle cx="18" cy="18" r="2" fill="currentColor"/>',
    22,
  ),
  down: icon('<path d="M6 9l6 6 6-6"/>'),
  up: icon('<path d="M6 15l6-6 6 6"/>'),
  link: icon(
    '<path d="M14 4h6v6"/><path d="M20 4l-9 9"/><path d="M18 14v6H4V6h6"/>',
    18,
  ),
  bin: icon('<path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="M6 7l1 13h10l1-13"/>'),
};
const BOX = `<svg class="box" width="104" height="88" viewBox="0 0 104 88" aria-hidden="true"><ellipse cx="52" cy="80" rx="46" ry="6" fill="currentColor" opacity=".15"/><path d="M14 30 52 42v38L14 66z" fill="#d79a5b"/><path d="M90 30 52 42v38l38-14z" fill="#b97c41"/><path d="M14 30 52 18l38 12-38 12z" fill="#7c4f25"/><path d="M14 30 52 42 42 54 3 41z" fill="#e8b57c"/><path d="M90 30 52 42l10 12 39-13z" fill="#cf9152"/><path d="M14 30 52 18 44 6 7 18z" fill="#c98b4d"/><path d="M90 30 52 18 60 6l37 12z" fill="#dca468"/></svg>`;

const STYLE = `
:host { display: block; }
ha-card {
  --pk-hero: color-mix(in srgb, var(--primary-color, #009ac7) 58%, black);
  --pk-hero-ink: #fff;
  --pk-hero-ink2: rgba(255, 255, 255, .82);
  --pk-hero-line: rgba(255, 255, 255, .38);
  --pk-sun: #ffd84d;
  --pk-ink: var(--primary-text-color, #141414);
  --pk-ink2: var(--secondary-text-color, #5e5e5e);
  --pk-line: var(--divider-color, #e0e0e0);
  --pk-on: var(--primary-color, #009ac7);
  --pk-link: color-mix(in srgb, var(--primary-color, #009ac7) 72%, black);
  --pk-sub: color-mix(in srgb, var(--primary-text-color, #141414) 4%, transparent);
  --pk-warn: #8a4b00;
  --pk-bad: #b3261e;
  display: block;
  overflow: hidden;
  color: var(--pk-ink);
  container-type: inline-size;
}
ha-card.dark {
  --pk-hero: color-mix(in srgb, var(--primary-color, #009ac7) 42%, black);
  --pk-link: color-mix(in srgb, var(--primary-color, #009ac7) 60%, white);
  --pk-warn: #ffc06a;
  --pk-bad: #ffb4ab;
}
* { box-sizing: border-box; }
h2, h3, p, ol, ul { margin: 0; padding: 0; font: inherit; }
ol, ul { list-style: none; }
button, input { font: inherit; }
button { cursor: pointer; }
button:focus-visible, a:focus-visible, input:focus-visible { outline: 3px solid var(--pk-on); outline-offset: -3px; }
.hero button:focus-visible { outline-color: var(--pk-sun); }
svg { flex: none; display: block; }

.hero { background: var(--pk-hero); color: var(--pk-hero-ink); }
.head { display: flex; align-items: center; gap: 10px; padding: 16px 16px 0; }
.head h2 { flex: 1; min-width: 0; font-size: 18px; line-height: 24px; font-weight: 500; }
.head span { font-size: 14px; color: var(--pk-hero-ink2); white-space: nowrap; }
.head svg { color: var(--pk-sun); }
.compact .head { padding: 14px 16px; }
.none { padding: 14px 16px 18px; font-size: 22px; line-height: 28px; font-weight: 500; }
.next { display: flex; flex-direction: column; gap: 14px; width: 100%; padding: 16px 16px 18px; border: 0; background: none; color: inherit; text-align: start; }
.when { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 12px; width: 100%; }
.when small { display: block; font-size: 15px; line-height: 20px; color: var(--pk-hero-ink2); }
.when b { display: block; font-size: 44px; line-height: 50px; font-weight: 700; letter-spacing: -.5px; white-space: nowrap; }
.when .chip { margin-bottom: 9px; }
.nextname { display: flex; align-items: center; gap: 12px; width: 100%; font-size: 18px; line-height: 24px; font-weight: 500; }
.nextname > span:first-child { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.nextinfo { font-size: 14px; line-height: 20px; color: var(--pk-hero-ink2); margin-top: -10px; }
.track { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); width: 100%; font-size: 13px; line-height: 18px; color: var(--pk-hero-ink2); text-align: center; }
.track > span { position: relative; padding-top: 38px; }
.track > span::before { content: ""; position: absolute; top: 15px; inset-inline: -50% 50%; height: 4px; background: var(--pk-hero-line); }
.track > span:first-child::before { content: none; }
.track > span.done::before { background: var(--pk-sun); }
.track i { position: absolute; top: 10px; left: 50%; width: 14px; height: 14px; margin-left: -7px; border-radius: 50%; border: 3px solid #ffffff61; background: var(--pk-hero); }
.track .done i { border: 0; background: var(--pk-sun); }
.track .now i { top: 0; width: 40px; height: 34px; margin-left: -20px; border-radius: 17px; color: #1c2a30; display: flex; align-items: center; justify-content: center; }
.track .now { color: var(--pk-hero-ink); font-weight: 700; }

.chip { flex: none; width: 60px; padding: 4px 0; border-radius: 6px; text-align: center; font-size: 13px; line-height: 18px; font-weight: 700; background: #5a5e61; color: #fff; }
.chip.dhl { background: #ffcc00; color: #9c000c; }
.chip.gls { background: #061ab1; }
.chip.hermes { background: #00648f; }
.chip.dpd { background: #c8002d; }

h3 { padding: 16px 16px 2px; font-size: 14px; line-height: 20px; font-weight: 500; color: var(--pk-ink2); }
.row { display: flex; align-items: center; gap: 12px; width: 100%; padding: 10px 16px 12px; border: 0; background: none; color: inherit; text-align: start; }
.row > svg { color: var(--pk-ink2); }
@media (hover: hover) { .row:hover { background: var(--pk-sub); } }
.main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 5px; }
.top { display: flex; flex-wrap: wrap; justify-content: space-between; column-gap: 10px; font-size: 16px; line-height: 22px; font-weight: 500; }
.top span:first-child { flex: 1 1 140px; min-width: 0; overflow-wrap: break-word; }
.top span:last-child { white-space: nowrap; }
.info { font-size: 14px; line-height: 18px; color: var(--pk-ink2); overflow-wrap: anywhere; }
.warn { color: var(--pk-warn); }
.bad { color: var(--pk-bad); }
.bar { display: flex; gap: 4px; }
.bar i { flex: 1; height: 4px; border-radius: 2px; background: var(--pk-line); }
.bar i.on { background: var(--pk-on); }

.details { display: flex; flex-direction: column; gap: 14px; padding: 14px 16px 8px; background: var(--pk-sub); font-size: 14px; line-height: 20px; }
.details li { display: grid; grid-template-columns: 92px minmax(0, 1fr); gap: 12px; overflow-wrap: anywhere; }
.details li > span:first-child, .foot { color: var(--pk-ink2); }
.details li:first-child > span:last-child { font-weight: 500; }
.foot { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; column-gap: 12px; border-top: 1px solid var(--pk-line); padding-top: 8px; }
.foot > span { overflow-wrap: anywhere; }
.foot div { display: flex; align-items: center; gap: 4px; margin-inline-start: auto; }
.foot a, .foot button { display: flex; align-items: center; justify-content: center; gap: 6px; min-width: 44px; min-height: 44px; padding: 0 8px; border: 0; border-radius: 22px; background: none; color: var(--pk-ink2); }
.foot a { color: var(--pk-link); font-weight: 500; text-decoration: none; }
.foot .text { color: var(--pk-ink); font-weight: 500; padding: 0 12px; }
.foot .text.bad { color: var(--pk-bad); }

.end { height: 10px; }
form { padding: 16px; border-top: 1px solid var(--pk-line); }
.fields { display: flex; flex-wrap: wrap; gap: 8px; }
input { flex: 1 1 150px; min-width: 0; height: 48px; padding: 0 14px; border: 1px solid var(--pk-ink2); border-radius: 8px; background: transparent; color: var(--pk-ink); font-size: 16px; }
input::placeholder { color: var(--pk-ink2); opacity: 1; }
form button { flex: none; height: 48px; padding: 0 18px; border: 0; border-radius: 8px; background: var(--pk-hero); color: #fff; font-size: 15px; font-weight: 500; }
form button:disabled { opacity: .6; cursor: default; }
form p { margin-top: 8px; font-size: 14px; line-height: 20px; }
.message { padding: 0 16px 12px; font-size: 14px; line-height: 20px; }
[hidden] { display: none !important; }

.empty { display: flex; align-items: center; gap: 20px; padding: 24px 16px; }
.empty b { display: block; font-size: 20px; line-height: 26px; font-weight: 500; }
.empty p { margin-top: 4px; font-size: 15px; line-height: 21px; color: var(--pk-ink2); }
.compact .row { min-height: 48px; padding: 6px 16px; }
.compact li + li { border-top: 1px solid var(--pk-line); }
.compact .name { flex: 1 1 110px; min-width: 0; font-size: 16px; line-height: 22px; overflow-wrap: break-word; }
.compact .short { font-size: 14px; line-height: 18px; text-align: end; color: var(--pk-ink2); }
.compact .short b { font-weight: 500; color: var(--pk-ink); white-space: nowrap; }
.compact .short.warn { color: var(--pk-warn); }
.compact .short.bad { color: var(--pk-bad); }

@container (max-width: 359px) {
  .when b { font-size: 34px; line-height: 40px; }
  .track > span { font-size: 0; }
  .track .now { font-size: 13px; white-space: nowrap; }
  .details li { grid-template-columns: minmax(0, 1fr); gap: 0; }
  .box { width: 78px; height: 66px; }
  form button { flex: 1 1 100%; }
}
`;

const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ESCAPES[c]);
const safeUrl = (url) => (/^https:\/\//.test(url ?? "") ? url : null);
const cleanNumber = (value) => value.replace(/[^0-9a-z]/gi, "").toUpperCase();
const language = (hass) => ((hass?.language ?? "de").startsWith("de") ? "de" : "en");

const dayFormat = new Intl.DateTimeFormat("en-CA", {
  timeZone: TZ,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});
/** Kalendertag in deutscher Zeit als „2026-12-24“. */
const dayKey = (date) => dayFormat.format(date);
const addDays = (key, days) => {
  const [y, m, d] = key.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + days)).toISOString().slice(0, 10);
};
const parseDate = (value) => {
  const date = value ? new Date(value) : null;
  return date && !Number.isNaN(date.getTime()) ? date : null;
};

class Paketkarte extends HTMLElement {
  static getConfigForm() {
    const labels = EDITOR_LABELS[language(document.querySelector("home-assistant")?.hass)];
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        {
          name: "layout",
          selector: {
            select: {
              mode: "dropdown",
              options: ["full", "compact"].map((value) => ({ value, label: labels[value] })),
            },
          },
        },
        { name: "hide_add", selector: { boolean: {} } },
        { name: "hide_delivered", selector: { boolean: {} } },
      ],
      computeLabel: (schema) => labels[schema.name] ?? schema.name,
    };
  }

  static getStubConfig() {
    return { layout: "full" };
  }

  constructor() {
    super();
    this._openId = null;
    this._asking = null;
    this._message = null; // Fehler beim Entfernen: { id, text }
    this._pending = null;
    this.attachShadow({ mode: "open" });
    this.shadowRoot.addEventListener("click", (ev) => this._onClick(ev));
    this.shadowRoot.addEventListener("submit", (ev) => this._onSubmit(ev));
    this.shadowRoot.addEventListener("input", () => this._updateForm());
  }

  setConfig(config) {
    if (config.layout && !["full", "compact"].includes(config.layout)) {
      throw new Error('layout: "full" oder "compact"');
    }
    this._config = config;
    this._signature = null;
    this._built = null;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  disconnectedCallback() {
    clearTimeout(this._pendingTimer);
    this._pending = null;
  }

  getCardSize() {
    const count = this._hass ? this._parcels().length : 1;
    return this._compact ? 1 + count : 5 + count * 2;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  get _compact() {
    return this._config?.layout === "compact";
  }

  get _t() {
    return TEXTS[language(this._hass)];
  }

  // --- Daten -------------------------------------------------------------

  _parcels() {
    const { entities = {}, states } = this._hass;
    return Object.values(entities)
      .filter(
        (e) =>
          e.platform === DOMAIN &&
          e.translation_key === "parcel" &&
          !e.hidden &&
          states[e.entity_id] &&
          states[e.entity_id].state !== "unavailable",
      )
      .map((e) => this._parcel(states[e.entity_id]));
  }

  _parcel(state) {
    const a = state.attributes;
    const from = parseDate(a.expected_from);
    const to = parseDate(a.expected_to);
    const status = state.state;
    const today = dayKey(new Date());
    let day = from || to ? dayKey(from ?? to) : null;
    if (["delivered", "ready_for_pickup", "problem", "not_found"].includes(status)) day = null;
    else if (status === "out_for_delivery") day = today;
    else if (day && day < today) day = null; // Termin verstrichen, noch kein neuer
    const sameDay = (from || to) && dayKey(from ?? to) === day;
    return {
      id: state.entity_id,
      state,
      status,
      day,
      from: sameDay ? from : null,
      to: sameDay ? to : null,
      name: a.friendly_name ?? a.number ?? state.entity_id,
      number: a.number ?? "",
      carrier: a.carrier ?? null,
      text: a.status_text ?? null,
      deliveredAt: parseDate(a.delivered_at),
      removal: a.removal_date ?? null,
      events: a.events ?? [],
      url: safeUrl(a.url),
      error: a.error ?? null,
    };
  }

  /** Gruppen in der Reihenfolge, in der sie angezeigt werden. */
  _groups(parcels) {
    const t = this._t;
    const today = dayKey(new Date());
    const start = (p) => (p.from ?? p.to)?.getTime() ?? Infinity;
    const sorted = [...parcels].sort(
      (a, b) => start(a) - start(b) || a.name.localeCompare(b.name),
    );
    const pick = (test) => sorted.filter(test);
    const isNew = (p) => ["not_found", "unknown"].includes(p.status);
    const days = [...new Set(sorted.map((p) => p.day))].filter((d) => d && d !== today).sort();
    return {
      today: pick((p) => p.day === today),
      rest: [
        { title: t.isNew, items: pick(isNew) },
        { title: t.problem, items: pick((p) => p.status === "problem") },
        { title: t.pickup, items: pick((p) => p.status === "ready_for_pickup") },
        ...days.map((d) => ({ title: this._dayName(d), items: pick((p) => p.day === d) })),
        {
          title: t.noDate,
          items: pick(
            (p) =>
              !p.day &&
              !isNew(p) &&
              !["problem", "ready_for_pickup", "delivered"].includes(p.status),
          ),
        },
        {
          title: t.delivered,
          items: pick((p) => p.status === "delivered").sort(
            (a, b) => (b.deliveredAt ?? 0) - (a.deliveredAt ?? 0),
          ),
        },
      ].filter((g) => g.items.length),
    };
  }

  // --- Texte ---------------------------------------------------------------

  _format(date, options, timeZone = TZ) {
    return new Intl.DateTimeFormat(this._hass.language, { timeZone, ...options }).format(date);
  }

  /** „14:10“; null für Mitternacht, denn das steht für „nur der Tag ist bekannt“. */
  _time(date) {
    if (!date) return null;
    const plain = new Intl.DateTimeFormat("en-GB", {
      timeZone: TZ,
      hour: "2-digit",
      minute: "2-digit",
    }).format(date);
    if (plain === "00:00") return null;
    return this._format(date, { hour: "2-digit", minute: "2-digit" });
  }

  _window(p) {
    const from = this._time(p.from);
    const to = this._time(p.to);
    if (from && to && from !== to) return `${from}–${to}`;
    if (from) return this._t.from(from);
    return to ? this._t.until(to) : "";
  }

  _date(key, options) {
    return this._format(new Date(`${key}T00:00:00Z`), options, "UTC");
  }

  _dayName(key) {
    if (key === addDays(dayKey(new Date()), 1)) return this._t.tomorrow;
    return this._date(key, { weekday: "long", day: "numeric", month: "long" });
  }

  _shortDay(key) {
    const today = dayKey(new Date());
    if (key === today) return this._t.todayShort;
    if (key === addDays(today, 1)) return this._t.tomorrowShort;
    if (key < addDays(today, 7)) return this._date(key, { weekday: "short" });
    return this._date(key, { day: "2-digit", month: "2-digit" });
  }

  _moment(date) {
    if (!date) return "";
    const day =
      dayKey(date) === dayKey(new Date())
        ? this._t.today
        : this._format(date, { day: "2-digit", month: "2-digit" });
    return [day, this._time(date)].filter(Boolean).join(" ");
  }

  _label(p) {
    if (p.status === "unknown") return this._t.noData;
    return this._hass.formatEntityState?.(p.state) ?? p.status;
  }

  /** Zweite Zeile eines Pakets: [Text, Farbklasse]. */
  _info(p) {
    const t = this._t;
    if (p.error) {
      const last = p.status === "unknown" ? "" : `. ${t.lastState(this._label(p))}`;
      return [t.outage(p.carrier) + last, "warn"];
    }
    if (p.status === "not_found") return [t.notFoundHint, ""];
    if (p.status === "problem") return [p.text ?? this._label(p), "bad"];
    if (p.status === "ready_for_pickup") return [p.text ?? this._label(p), "warn"];
    if (p.status === "unknown_status") return [p.text ?? this._label(p), ""];
    if (p.status === "delivered" && p.removal) {
      const day = this._date(p.removal, { day: "numeric", month: "long" });
      return [`${this._label(p)}, ${t.vanishes(day)}`, ""];
    }
    return [this._label(p), ""];
  }

  // --- Aufbau --------------------------------------------------------------

  _render() {
    if (!this._hass || !this._config) return;
    const parcels = this._parcels();
    if (this._pending && parcels.some((p) => p.number === this._pending.number)) {
      this._setPending(null);
    }
    const signature = JSON.stringify([
      // Die Übersetzung eines neuen Pakets trifft erst nach dem Zustand ein.
      parcels.map((p) => [p.id, p.state.state, this._label(p), p.state.attributes]),
      this._hass.language,
      this._hass.themes?.darkMode,
      dayKey(new Date()),
      this._openId,
      this._asking,
      this._message,
    ]);
    if (signature === this._signature) return;
    this._signature = signature;

    // Das Formular bleibt stehen, damit Eingaben beim Aktualisieren nicht verloren gehen.
    const build = `${this._hass.language}`;
    if (this._built !== build) {
      this._built = build;
      this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card><div id="list"></div>${
        this._compact || this._config.hide_add ? "" : this._formHtml()
      }</ha-card>`;
      this._updateForm();
    }
    const card = this.shadowRoot.querySelector("ha-card");
    card.classList.toggle("dark", Boolean(this._hass.themes?.darkMode));
    card.classList.toggle("compact", this._compact);
    const list = this.shadowRoot.getElementById("list");
    const focused = this.shadowRoot.activeElement?.dataset?.key;
    list.innerHTML = this._compact ? this._compactHtml(parcels) : this._fullHtml(parcels);
    if (focused) {
      const target = [...list.querySelectorAll("[data-key]")].find(
        (el) => el.dataset.key === focused,
      );
      target?.focus();
    }
  }

  _headHtml(open) {
    return `<div class="head">${this._compact ? ICON.truck : ""}<h2>${esc(
      this._config.title || this._t.title,
    )}</h2><span>${this._t.open(open)}</span></div>`;
  }

  _emptyHtml(withForm) {
    const t = this._t;
    return `<div class="empty">${BOX}<div><b>${t.empty}</b><p>${
      withForm ? t.emptyHint : t.emptyHintNoForm
    }</p></div></div>`;
  }

  _fullHtml(all) {
    const t = this._t;
    const open = all.filter((p) => p.status !== "delivered").length;
    const parcels = this._config.hide_delivered
      ? all.filter((p) => p.status !== "delivered")
      : all;
    if (!parcels.length) return this._emptyHtml(!this._config.hide_add);
    const { today, rest } = this._groups(parcels);
    const [next, ...others] = today;
    const groups = others.length ? [{ title: t.alsoToday, items: others }, ...rest] : rest;
    return `<div class="hero">${this._headHtml(open)}${
      next ? this._nextHtml(next) : `<p class="none">${t.nothingToday}</p>`
    }</div>${next && this._openId === next.id ? this._detailsHtml(next) : ""}${groups
      .map(
        (g) =>
          `<h3>${esc(g.title)}</h3>${g.items.map((p) => this._rowHtml(p)).join("")}`,
      )
      .join("")}${groups.length ? '<div class="end"></div>' : ""}`;
  }

  _chip(p) {
    const cls = CARRIERS[p.carrier] ?? "";
    return `<span class="chip ${cls}">${esc(p.carrier ?? this._t.unknownCarrier)}</span>`;
  }

  _toggleAttrs(p) {
    return `type="button" data-action="toggle" data-id="${esc(p.id)}" data-key="toggle ${esc(
      p.id,
    )}" aria-expanded="${this._openId === p.id}"`;
  }

  _nextHtml(p) {
    const t = this._t;
    const range = this._window(p);
    const [info, cls] = this._info(p);
    const step = STEP[p.status];
    const track = step
      ? `<span class="track" role="img" aria-label="${esc(t.step(step, t.steps[step - 1]))}">${t.steps
          .map((label, i) => {
            const now = i + 1 === step;
            return `<span class="${i < step ? "done" : ""}${now ? " now" : ""}"><i>${
              now ? ICON.truck : ""
            }</i>${label}</span>`;
          })
          .join("")}</span>`
      : "";
    const both = range.includes("–");
    return `<button class="next" ${this._toggleAttrs(p)}>
      <span class="when"><span>${
        range ? `<small>${both ? t.todayBetween : t.today}</small><b>${range}</b>` : `<b>${t.today}</b>`
      }</span>${this._chip(p)}</span>
      <span class="nextname"><span>${esc(p.name)}</span>${
        this._openId === p.id ? ICON.up : ICON.down
      }</span>
      ${cls || !step ? `<span class="nextinfo">${esc(info)}</span>` : ""}${track}</button>`;
  }

  _rowHtml(p) {
    const [info, cls] = this._info(p);
    const step = STEP[p.status];
    const when = p.status === "delivered" ? this._moment(p.deliveredAt) : this._window(p);
    return `<div><button class="row" ${this._toggleAttrs(p)}>${this._chip(p)}
      <span class="main"><span class="top"><span>${esc(p.name)}</span><span>${when}</span></span>
      <span class="info ${cls}">${esc(info)}</span>${
        step
          ? `<span class="bar" aria-hidden="true">${[1, 2, 3, 4]
              .map((n) => `<i class="${n <= step ? "on" : ""}"></i>`)
              .join("")}</span>`
          : ""
      }</span>${this._openId === p.id ? ICON.up : ICON.down}</button>${
        this._openId === p.id ? this._detailsHtml(p) : ""
      }</div>`;
  }

  _detailsHtml(p) {
    const t = this._t;
    const events = p.events.length
      ? p.events.map((e) => [this._moment(parseDate(e.time)), e.text])
      : p.text
        ? [["", p.text]]
        : [];
    const id = esc(p.id);
    const foot =
      this._asking === p.id
        ? `<span>${t.removeAsk}</span><div><button type="button" class="text" data-action="cancel" data-id="${id}" data-key="cancel ${id}">${t.cancel}</button><button type="button" class="text bad" data-action="remove" data-id="${id}" data-key="remove ${id}">${t.removeYes}</button></div>`
        : `<span>${t.number} ${esc(p.number)}</span><div>${
            p.url && p.carrier
              ? `<a href="${esc(p.url)}" target="_blank" rel="noopener noreferrer" data-key="link ${id}">${ICON.link}<span>${esc(t.openAt(p.carrier))}</span></a>`
              : ""
          }<button type="button" data-action="ask" data-id="${id}" data-key="ask ${id}" aria-label="${esc(t.remove(p.name))}">${ICON.bin}</button></div>`;
    return `<div class="details">${
      events.length
        ? `<ol>${events
            .map(([when, text]) => `<li><span>${esc(when)}</span><span>${esc(text)}</span></li>`)
            .join("")}</ol>`
        : ""
    }<div class="foot">${foot}</div>${
      this._message?.id === p.id
        ? `<p class="bad" role="alert">${esc(this._message.text)}</p>`
        : ""
    }</div>`;
  }

  _compactHtml(all) {
    const parcels = all.filter((p) => p.status !== "delivered");
    if (!parcels.length) return this._emptyHtml(false);
    const { today, rest } = this._groups(parcels);
    const items = [...today, ...rest.flatMap((g) => g.items)];
    return `<div class="hero">${this._headHtml(parcels.length)}</div><ul>${items
      .map((p) => {
        const cls = p.error ? "warn" : this._info(p)[1];
        const when = p.day
          ? `${this._shortDay(p.day)} <b>${this._window(p)}</b>`
          : esc(this._label(p));
        return `<li><button type="button" class="row" data-action="more" data-id="${esc(
          p.id,
        )}" data-key="more ${esc(p.id)}">${this._chip(p)}<span class="name">${esc(
          p.name,
        )}</span><span class="short ${cls}">${when}</span></button></li>`;
      })
      .join("")}</ul>`;
  }

  // --- Eingabe ---------------------------------------------------------------

  _formHtml() {
    const t = this._t;
    return `<form><div class="fields">
      <input id="number" aria-label="${t.newNumber}" placeholder="${t.newNumber}" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="50">
      <input id="name" aria-label="${t.newName}" placeholder="${t.newName}" autocomplete="off" maxlength="60" hidden>
      <button type="submit">${t.add}</button></div><p id="note" role="status" hidden></p></form>`;
  }

  _updateForm() {
    const number = this.shadowRoot.getElementById("number");
    if (!number) return;
    // Der Name wird erst gefragt, wenn eine Nummer dasteht.
    this.shadowRoot.getElementById("name").hidden = !number.value.trim();
    if (number.value) this._note("");
    else if (this._pending) this._note(this._t.pending(this._pending.number));
  }

  _note(text, bad = false) {
    const note = this.shadowRoot.getElementById("note");
    if (!note) return;
    note.textContent = text;
    note.className = bad ? "bad" : "info";
    note.hidden = !text;
  }

  _setPending(number) {
    clearTimeout(this._pendingTimer);
    this._pending = number ? { number } : null;
    this._note(number ? this._t.pending(number) : "");
    if (number) this._pendingTimer = setTimeout(() => this._setPending(null), PENDING_MS);
  }

  _call(service, data) {
    // Letztes Argument: Fehler zeigt die Karte selbst an.
    return this._hass.callService(DOMAIN, service, data, undefined, false);
  }

  /** Home Assistant meldet Fehler auf Englisch, der Schlüssel ist eindeutig. */
  _errorText(err) {
    return this._t.errors[err?.translation_key] || err?.message || this._t.failed;
  }

  async _onSubmit(ev) {
    ev.preventDefault();
    const numberField = this.shadowRoot.getElementById("number");
    const nameField = this.shadowRoot.getElementById("name");
    const button = ev.target.querySelector("button");
    if (!numberField.value.trim()) {
      numberField.focus();
      return;
    }
    const number = cleanNumber(numberField.value);
    const name = nameField.value.trim();
    button.disabled = true;
    this._setPending(number);
    try {
      await this._call("add_parcel", { number: numberField.value, ...(name && { name }) });
      numberField.value = nameField.value = "";
      nameField.hidden = true;
      numberField.focus();
    } catch (err) {
      this._setPending(null);
      this._note(this._errorText(err), true);
    } finally {
      button.disabled = false;
    }
  }

  async _onClick(ev) {
    const target = ev.target.closest?.("[data-action]");
    if (!target) return;
    const { action, id } = target.dataset;
    if (action === "more") {
      this.dispatchEvent(
        new CustomEvent("hass-more-info", {
          detail: { entityId: id },
          bubbles: true,
          composed: true,
        }),
      );
      return;
    }
    if (action === "remove") {
      const { number } = this._parcel(this._hass.states[id]);
      target.disabled = true;
      try {
        await this._call("remove_parcel", { number });
        this._openId = null;
        this._message = null;
      } catch (err) {
        this._message = { id, text: this._errorText(err) };
      }
      this._asking = null;
      this._signature = null;
      this._render();
      return;
    }
    this._message = null;
    this._asking = action === "ask" ? id : null;
    if (action === "toggle") this._openId = this._openId === id ? null : id;
    this._render();
    // Fokus dorthin, wo es weitergeht; der alte Knopf ist verschwunden.
    const follow = { ask: `cancel ${id}`, cancel: `ask ${id}` }[action];
    if (follow) {
      [...this.shadowRoot.querySelectorAll("[data-key]")]
        .find((el) => el.dataset.key === follow)
        ?.focus();
    }
  }
}

if (!customElements.get(CARD_TYPE)) {
  customElements.define(CARD_TYPE, Paketkarte);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: CARD_TYPE,
    name: "Paketverfolgung",
    description: TEXTS[navigator.language?.startsWith("de") ? "de" : "en"].description,
    preview: true,
    documentationURL: "https://github.com/Sm0by/ha-paketverfolgung",
  });
}
