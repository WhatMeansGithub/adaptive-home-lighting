/*
 * Adaptive Home Lighting: full-page settings in the sidebar.
 *
 * Plain web component, no build step. Settings pages and wake-up alarms are
 * the integration's own options / alarm flows, driven through Home
 * Assistant's flow API and rendered full width with Home Assistant's
 * <ha-form>, so they show the same fields, texts and checks as the dialogs.
 */

const DOMAIN = "adaptive_home";

const TABS = [
  { id: "overview", label: "Overview", icon: "mdi:view-dashboard-outline" },
  { id: "alarms", label: "Wake-up alarms", icon: "mdi:alarm" },
  { id: "schedule", label: "Brightness", icon: "mdi:brightness-6", step: "schedule" },
  { id: "sun", label: "Sunrise & sunset", icon: "mdi:weather-sunset", step: "sun" },
  { id: "color_sleep", label: "Color & sleep", icon: "mdi:palette-outline", step: "color_sleep" },
  { id: "calibrate", label: "Calibrate bulbs", icon: "mdi:tune-variant", step: "calibrate" },
  { id: "manual", label: "Takeover", icon: "mdi:hand-back-right-outline", step: "manual" },
  { id: "lights", label: "Lights", icon: "mdi:lightbulb-group-outline", step: "lights" },
  { id: "advanced", label: "Advanced", icon: "mdi:cog-outline", step: "advanced" },
];

const WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];

const STYLE = `
  :host { display: block; height: 100%; background: var(--primary-background-color); color: var(--primary-text-color); }
  .toolbar { display: flex; align-items: center; gap: 8px; height: var(--header-height, 56px); padding: 0 12px;
    background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, white);
    font-size: 20px; box-sizing: border-box; position: sticky; top: 0; z-index: 2; }
  .toolbar .title { flex: 1; font-weight: 400; }
  .tabs { display: flex; gap: 4px; overflow-x: auto; padding: 8px 12px 0; background: var(--app-header-background-color, var(--primary-color));
    position: sticky; top: var(--header-height, 56px); z-index: 2; scrollbar-width: none; }
  .tab { display: flex; align-items: center; gap: 6px; padding: 10px 14px; border: none; background: none; cursor: pointer;
    color: var(--app-header-text-color, white); opacity: .75; font: inherit; font-size: 14px; white-space: nowrap;
    border-bottom: 2px solid transparent; }
  .tab[active] { opacity: 1; border-bottom-color: var(--app-header-text-color, white); }
  .tab ha-icon { --mdc-icon-size: 18px; }
  .content { max-width: 1040px; margin: 0 auto; padding: 16px; box-sizing: border-box; }
  ha-card { display: block; margin-bottom: 16px; }
  .card-content { padding: 16px; }
  h2 { margin: 0 0 4px; font-size: 20px; font-weight: 500; }
  .intro { color: var(--secondary-text-color); margin: 0 0 16px; line-height: 1.5; }
  .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  .spacer { flex: 1; }
  .btn { font: inherit; font-size: 14px; font-weight: 500; padding: 8px 16px; border-radius: 18px; cursor: pointer;
    border: 1px solid var(--divider-color); background: var(--card-background-color); color: var(--primary-color); }
  .btn.primary { background: var(--primary-color); color: var(--text-primary-color, white); border-color: var(--primary-color); }
  .btn.danger { color: var(--error-color); }
  .btn[disabled] { opacity: .5; cursor: default; }
  .alarm-head { display: flex; align-items: center; gap: 12px; }
  .alarm-head .name { font-size: 18px; font-weight: 500; }
  .alarm-time { font-size: 32px; font-weight: 300; }
  .chips { display: flex; gap: 6px; flex-wrap: wrap; margin: 8px 0; }
  .chip { font-size: 12px; padding: 3px 10px; border-radius: 12px; background: var(--secondary-background-color); }
  .chip.on { background: var(--primary-color); color: var(--text-primary-color, white); }
  .muted { color: var(--secondary-text-color); font-size: 14px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 16px; margin-bottom: 16px; }
  .saved { color: var(--success-color, #2e7d32); font-size: 14px; }
  .error { color: var(--error-color); font-size: 14px; }
  .form-actions { display: flex; gap: 8px; align-items: center; justify-content: flex-end; margin-top: 16px; }
  .empty { text-align: center; padding: 32px 16px; color: var(--secondary-text-color); }
  ha-form { display: block; max-width: 760px; }
  .cal { max-width: 700px; }
  .cal h3 { font-size: 16px; font-weight: 500; margin: 0 0 8px; }
  .bulb { border: 1px solid var(--divider-color); border-radius: 12px; padding: 12px 16px; margin-top: 12px;
    background: var(--secondary-background-color, transparent); }
  .bulb .eid { font-size: 12px; color: var(--secondary-text-color); font-weight: 400; margin-left: 6px; }
  .version { font-size: 12px; opacity: .7; }
  .bulb-head { display: flex; align-items: center; gap: 12px; margin-bottom: 8px; }
  .bulb-head h3 { margin: 0; flex: 1; }
  .swatch { width: 40px; height: 40px; border-radius: 8px; border: 1px solid var(--divider-color); flex: none;
    box-shadow: inset 0 0 0 1px rgba(0,0,0,.05); }
  .swatch.big { width: 64px; height: 64px; }
  .swatch-k { font-size: 12px; color: var(--secondary-text-color); text-align: right; min-width: 56px; }
  .activity { list-style: none; padding: 0; margin: 0; font-size: 14px; }
  .activity li { display: grid; grid-template-columns: 70px minmax(120px, 200px) 1fr; gap: 8px; padding: 6px 0;
    border-bottom: 1px solid var(--divider-color); }
  .activity .when { color: var(--secondary-text-color); }
  .activity .who { font-weight: 500; }
  @media (max-width: 600px) { .activity li { grid-template-columns: 60px 1fr; } .activity .what { grid-column: 1 / -1; } }
  .screen-note { font-size: 13px; color: var(--secondary-text-color); margin: 8px 0 0; }
  .cal-row { display: grid; grid-template-columns: minmax(110px, 160px) 1fr 96px; gap: 12px; align-items: center; padding: 4px 0; }
  .cal-row label { font-size: 14px; color: var(--secondary-text-color); }
  .cal-row input[type=range] { width: 100%; accent-color: var(--primary-color); }
  .cal-row .num { display: flex; align-items: center; gap: 4px; }
  .cal-row input[type=number] { width: 64px; font: inherit; font-size: 14px; padding: 6px; border-radius: 6px;
    border: 1px solid var(--divider-color); background: var(--card-background-color); color: var(--primary-text-color); }
  .cal-row .unit { font-size: 12px; color: var(--secondary-text-color); }
  .cal-live { font-size: 13px; color: var(--secondary-text-color); margin: 8px 0 0; }
  @media (max-width: 600px) { .cal-row { grid-template-columns: 1fr 80px; } .cal-row label { grid-column: 1 / -1; } }
`;

/** Approximate sRGB of a color temperature (Tanner Helland's fit). */
function kelvinToRgb(kelvin) {
  const t = Math.min(40000, Math.max(1000, kelvin)) / 100;
  const clamp = (v) => Math.round(Math.min(255, Math.max(0, v)));
  const r = t <= 66 ? 255 : 329.698727446 * (t - 60) ** -0.1332047592;
  const g = t <= 66 ? 99.4708025861 * Math.log(t) - 161.1195681661 : 288.1221695283 * (t - 60) ** -0.0755148492;
  const b = t >= 66 ? 255 : t <= 19 ? 0 : 138.5177312231 * Math.log(t - 10) - 305.0447927307;
  return `rgb(${clamp(r)}, ${clamp(g)}, ${clamp(b)})`;
}

class AdaptiveHomePanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._tab = "overview";
    this._flow = null; // { kind, id }
    this._overview = null;
    this._cards = [];
    this._forms = [];
    this._editing = null; // alarm id being edited, or "new"
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    for (const el of [...this._cards, ...this._forms]) el.hass = hass;
    if (this._menuButton) this._menuButton.hass = hass;
    if (first) this._init();
    else this._statesChanged();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._menuButton) this._menuButton.narrow = narrow;
  }

  set panel(panel) {
    this._panelConfig = panel?.config || {};
  }

  disconnectedCallback() {
    this._closeFlow();
  }

  // ------------------------------------------------------------------ setup
  async _init() {
    const tabFromUrl = new URLSearchParams(window.location.search).get("tab");
    if (TABS.some((t) => t.id === tabFromUrl)) this._tab = tabFromUrl;
    this._renderShell();
    try {
      await Promise.all([
        this._hass.loadBackendTranslation("options", DOMAIN),
        this._hass.loadBackendTranslation("config_subentries", DOMAIN),
        this._hass.loadBackendTranslation("selector", DOMAIN),
      ]);
    } catch (err) {
      console.warn("Adaptive Home: translations", err);
    }
    await this._loadHelpers();
    this._fetchOverview().catch(() => {});
    this._showTab(this._tab);
  }

  async _loadHelpers() {
    try {
      if (!window.loadCardHelpers) {
        // Card helpers come with the dashboards code: load it like the sidebar does.
        await customElements.whenDefined("partial-panel-resolver");
        const resolver = document.createElement("partial-panel-resolver");
        const routes = resolver._getRoutes([{ component_name: "lovelace", url_path: "a" }]);
        await routes?.routes?.a?.load?.();
        await customElements.whenDefined("ha-panel-lovelace");
      }
      this._helpers = await window.loadCardHelpers();
      if (!customElements.get("ha-form")) {
        // ha-form is loaded on demand; a card editor pulls it in.
        const card = await this._helpers.createCardElement({ type: "entity", entity: "sun.sun" });
        if (card?.constructor?.getConfigElement) await card.constructor.getConfigElement();
      }
      await Promise.race([
        customElements.whenDefined("ha-form"),
        new Promise((resolve) => setTimeout(resolve, 5000)),
      ]);
    } catch (err) {
      console.warn("Adaptive Home: helpers", err);
    }
  }

  _renderShell() {
    const root = this.shadowRoot;
    root.innerHTML = `<style>${STYLE}</style>
      <div class="toolbar"><span class="menu"></span><span class="title">Adaptive Home</span><span class="version"></span></div>
      <div class="tabs"></div>
      <div class="content"></div>`;
    if (customElements.get("ha-menu-button")) {
      this._menuButton = document.createElement("ha-menu-button");
      this._menuButton.hass = this._hass;
      this._menuButton.narrow = this._narrow;
      root.querySelector(".menu").appendChild(this._menuButton);
    }
    const tabs = root.querySelector(".tabs");
    for (const tab of TABS) {
      const b = document.createElement("button");
      b.className = "tab";
      b.dataset.tab = tab.id;
      b.innerHTML = `<ha-icon icon="${tab.icon}"></ha-icon><span></span>`;
      b.querySelector("span").textContent = tab.label;
      b.addEventListener("click", () => this._showTab(tab.id));
      tabs.appendChild(b);
    }
  }

  get _content() {
    return this.shadowRoot.querySelector(".content");
  }

  async _showTab(id) {
    await this._closeFlow();
    this._tab = id;
    this._editing = null;
    const url = new URL(window.location.href);
    url.searchParams.set("tab", id);
    window.history.replaceState(window.history.state, "", url);
    for (const b of this.shadowRoot.querySelectorAll(".tab")) {
      b.toggleAttribute("active", b.dataset.tab === id);
      if (b.dataset.tab === id) b.scrollIntoView({ inline: "center", block: "nearest" });
    }
    this._cards = [];
    this._forms = [];
    this._content.innerHTML = "";
    const tab = TABS.find((t) => t.id === id);
    if (id === "overview") await this._renderOverview();
    else if (id === "alarms") await this._renderAlarms();
    else await this._renderSettings(tab);
  }

  // ------------------------------------------------------------- utilities
  _t(key, placeholders) {
    const text = this._hass.localize(`component.${DOMAIN}.${key}`, placeholders || this._placeholders || {});
    return text || "";
  }

  async _fetchOverview() {
    this._overview = await this._hass.callWS({ type: `${DOMAIN}/overview` });
    const v = this.shadowRoot.querySelector(".version");
    if (v && this._overview.version) v.textContent = `v${this._overview.version}`;
    return this._overview;
  }

  _el(tag, attrs = {}, text) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "class") el.className = v;
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v);
    }
    if (text !== undefined) el.textContent = text;
    return el;
  }

  _button(label, onClick, cls = "") {
    return this._el("button", { class: `btn ${cls}`, onclick: onClick }, label);
  }

  _card(title, intro) {
    const card = this._el("ha-card");
    const body = this._el("div", { class: "card-content" });
    if (title) body.appendChild(this._el("h2", {}, title));
    if (intro) body.appendChild(this._markdown(intro, "intro"));
    card.appendChild(body);
    return { card, body };
  }

  _markdown(text, cls) {
    if (customElements.get("ha-markdown")) {
      const md = document.createElement("ha-markdown");
      md.breaks = true;
      md.content = text;
      if (cls) md.className = cls;
      return md;
    }
    return this._el("p", { class: cls || "" }, text);
  }

  _rows(ids) {
    return ids.filter(Boolean).map((entity) => {
      const name = this._hass.states[entity]?.attributes.friendly_name || "";
      return name.startsWith("Adaptive Home ") ? { entity, name: name.slice(14) } : { entity };
    });
  }

  async _hcard(config) {
    const card = await this._helpers.createCardElement(config);
    card.hass = this._hass;
    this._cards.push(card);
    return card;
  }

  _formatTime(iso) {
    if (!iso) return "—";
    const lang = this._hass.locale?.language || this._hass.language || undefined;
    const opts = { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" };
    // Show Home Assistant's time zone unless the profile says "browser time".
    if (this._hass.locale?.time_zone !== "local" && this._hass.config?.time_zone) opts.timeZone = this._hass.config.time_zone;
    return new Date(iso).toLocaleString(lang, opts);
  }

  _dayName(day) {
    return this._t(`selector.weekday.options.${day}`) || day;
  }

  _statesChanged() {
    if (this._tab !== "alarms" || !this._overview || this._editing) return;
    // Refresh the alarm cards when one of their entities changed.
    const ids = this._overview.alarms.flatMap((a) => [a.switch, a.next_ring_sensor]).filter(Boolean);
    const sig = ids.map((e) => this._hass.states[e]?.last_updated).join("|");
    if (this._alarmSig !== undefined && sig !== this._alarmSig) {
      this._alarmSig = sig;
      this._renderAlarms();
    }
  }

  // --------------------------------------------------------------- overview
  async _renderOverview() {
    const ov = await this._fetchOverview();
    const content = this._content;
    const intro = this._card(
      null,
      "**Adaptive Home** steers all your lights: brightness follows a daily schedule, color " +
        "temperature follows the sun. If you change a light by hand or with a scene, only that " +
        "light is left alone until you switch it off or press **Resume adaptive lighting**.",
    );
    content.appendChild(intro.card);
    const grid = this._el("div", { class: "grid" });
    content.appendChild(grid);
    grid.appendChild(
      await this._hcard({
        type: "entities",
        title: "Master switches",
        state_color: true,
        show_header_toggle: false,
        entities: this._rows([...ov.masters, ov.resume, ov.manual]),
      }),
    );
    grid.appendChild(
      await this._hcard({
        type: "entities",
        title: "Right now",
        entities: this._rows([ov.target_brightness, ov.target_color_temp, ov.next_wake_up, ov.iphone_alarm]),
      }),
    );
    const alarms = this._card("Wake-up alarms");
    if (!ov.alarms.length) {
      alarms.body.appendChild(this._el("p", { class: "muted" }, "No alarms yet."));
    } else {
      for (const a of ov.alarms) {
        alarms.body.appendChild(
          this._el("p", { class: "muted" }, `${a.name}: ${a.time}, next ${this._formatTime(a.next_ring)}`),
        );
      }
    }
    alarms.body.appendChild(this._button("Open wake-up alarms", () => this._showTab("alarms"), "primary"));
    content.appendChild(alarms.card);

    const act = this._card(
      "Recent activity",
      "Why each light was taken over, left alone or adapted. Handy to check what happens after a scene.",
    );
    const list = this._el("ul", { class: "activity" });
    act.body.appendChild(list);
    content.appendChild(act.card);
    const fill = (items) => {
      list.innerHTML = "";
      if (!items.length) list.appendChild(this._el("li", { class: "muted" }, "Nothing yet."));
      for (const item of items) {
        const li = this._el("li");
        const tz = this._hass.locale?.time_zone !== "local" ? this._hass.config?.time_zone : undefined;
        li.appendChild(
          this._el("span", { class: "when" }, new Date(item.time).toLocaleTimeString(this._hass.locale?.language, { hour: "2-digit", minute: "2-digit", second: "2-digit", timeZone: tz })),
        );
        const name = this._hass.states[item.entity_id]?.attributes.friendly_name || item.entity_id;
        li.appendChild(this._el("span", { class: "who" }, name));
        li.appendChild(this._el("span", { class: "what" }, item.text));
        list.appendChild(li);
      }
    };
    fill(ov.activity || []);
    clearInterval(this._activityTimer);
    this._activityTimer = setInterval(async () => {
      if (this._tab !== "overview" || !this.isConnected) {
        clearInterval(this._activityTimer);
        return;
      }
      try {
        fill((await this._fetchOverview()).activity || []);
      } catch (_err) {
        // Reloading.
      }
    }, 3000);
  }

  // ----------------------------------------------------------------- alarms
  async _renderAlarms() {
    await this._closeFlow();
    const ov = await this._fetchOverview();
    this._alarmSig = ov.alarms
      .flatMap((a) => [a.switch, a.next_ring_sensor])
      .filter(Boolean)
      .map((e) => this._hass.states[e]?.last_updated)
      .join("|");
    this._forms = [];
    const content = this._content;
    content.innerHTML = "";
    const head = this._card(
      "Wake-up alarms",
      "Each alarm fades its lights in like a sunrise, reaching full brightness at the alarm time. " +
        "Add one per group of days (for example Workdays, Friday, Weekend). " +
        "*Follow iPhone alarm* uses the phone's next alarm instead of the time, when it's set " +
        "([setup steps](https://github.com/WhatMeansGithub/adaptive-home-lighting#5-iphone-alarm--wake-up)).",
    );
    const actions = this._el("div", { class: "row" });
    actions.appendChild(this._button("+ Add wake-up alarm", () => this._editAlarm("new"), "primary"));
    head.body.appendChild(actions);
    content.appendChild(head.card);
    const formHost = this._el("div", { id: "alarm-form-new" });
    content.appendChild(formHost);
    if (!ov.alarms.length) {
      const empty = this._card();
      empty.body.appendChild(this._el("div", { class: "empty" }, "No wake-up alarms yet. Add your first one above."));
      content.appendChild(empty.card);
    }
    for (const a of ov.alarms) content.appendChild(this._alarmCard(a));
  }

  _alarmCard(a) {
    const { card, body } = this._card();
    const head = this._el("div", { class: "alarm-head" });
    const left = this._el("div");
    left.appendChild(this._el("div", { class: "alarm-time" }, a.time));
    left.appendChild(this._el("div", { class: "name" }, a.name));
    head.appendChild(left);
    head.appendChild(this._el("div", { class: "spacer" }));
    const sw = this._hass.states[a.switch];
    if (a.switch && customElements.get("ha-switch")) {
      const toggle = document.createElement("ha-switch");
      toggle.checked = sw?.state === "on";
      toggle.addEventListener("change", () =>
        this._hass.callService("switch", toggle.checked ? "turn_on" : "turn_off", { entity_id: a.switch }),
      );
      head.appendChild(toggle);
    }
    body.appendChild(head);

    const chips = this._el("div", { class: "chips" });
    for (const day of WEEKDAYS) {
      chips.appendChild(this._el("span", { class: `chip ${a.days.includes(day) ? "on" : ""}` }, this._dayName(day).slice(0, 3)));
    }
    body.appendChild(chips);

    const lines = [];
    lines.push(sw?.state === "off" ? "Switched off" : `Next: ${this._formatTime(a.next_ring)}${a.source === "iphone" ? " (iPhone alarm)" : ""}`);
    const names = a.lights.map((e) => this._hass.states[e]?.attributes.friendly_name || e);
    lines.push(`Lights: ${names.join(", ")}`);
    lines.push(`Fades in over ${a.duration} min${a.follow_iphone ? " · follows iPhone alarm" : ""}`);
    if (a.presence.length) {
      const who = a.presence.map((e) => this._hass.states[e]?.attributes.friendly_name || e);
      lines.push(`Only when home: ${who.join(", ")}`);
    }
    if (a.auto_off === "after") lines.push(`Lights off ${a.auto_off_minutes} min after the alarm`);
    if (a.auto_off === "at") lines.push(`Lights off at ${a.auto_off_time}`);
    for (const l of lines) body.appendChild(this._el("div", { class: "muted" }, l));

    const actions = this._el("div", { class: "row" });
    actions.style.marginTop = "12px";
    actions.appendChild(this._button("Edit", () => this._editAlarm(a.id)));
    if (a.test) {
      actions.appendChild(
        this._button("Test (2 min)", () => this._hass.callService("button", "press", { entity_id: a.test })),
      );
    }
    actions.appendChild(this._el("div", { class: "spacer" }));
    actions.appendChild(this._button("Delete", () => this._deleteAlarm(a), "danger"));
    body.appendChild(actions);
    const formHost = this._el("div", { id: `alarm-form-${a.id}` });
    body.appendChild(formHost);
    return card;
  }

  async _deleteAlarm(a) {
    if (!window.confirm(`Delete the wake-up alarm "${a.name}"?`)) return;
    await this._hass.callWS({
      type: "config_entries/subentries/delete",
      entry_id: this._overview.entry_id,
      subentry_id: a.id,
    });
    setTimeout(() => this._renderAlarms(), 1500);
  }

  async _editAlarm(id) {
    await this._closeFlow();
    if (this._editing) {
      const old = this.shadowRoot.getElementById(`alarm-form-${this._editing}`);
      if (old) old.innerHTML = "";
    }
    this._editing = id;
    const host = this.shadowRoot.getElementById(`alarm-form-${id}`);
    const body = { handler: [this._overview.entry_id, "wake_up_alarm"], show_advanced_options: true };
    if (id !== "new") body.subentry_id = id;
    const step = await this._hass.callApi("POST", "config/config_entries/subentries/flow", body);
    this._flow = { kind: "subentries", id: step.flow_id };
    const container = id === "new" ? this._card(this._t("config_subentries.wake_up_alarm.initiate_flow.user") || "Add wake-up alarm") : { card: this._el("div"), body: null };
    if (!container.body) {
      container.body = container.card;
      container.card.style.marginTop = "16px";
    }
    host.innerHTML = "";
    host.appendChild(container.card);
    this._renderFlowForm(container.body, step, {
      prefix: "config_subentries.wake_up_alarm",
      saveLabel: id === "new" ? "Add alarm" : "Save",
      onCancel: () => {
        this._closeFlow();
        this._editing = null;
        host.innerHTML = "";
      },
      onDone: () => {
        this._flow = null;
        this._editing = null;
        setTimeout(() => this._renderAlarms(), 1500);
      },
    });
    host.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  // --------------------------------------------------------------- settings
  async _renderSettings(tab) {
    const content = this._content;
    let step;
    try {
      const init = await this._hass.callApi("POST", "config/config_entries/options/flow", {
        handler: this._panelConfig.entry_id || (await this._fetchOverview()).entry_id,
        show_advanced_options: true,
      });
      this._flow = { kind: "options", id: init.flow_id };
      step = await this._hass.callApi("POST", `config/config_entries/options/flow/${init.flow_id}`, {
        next_step_id: tab.step,
      });
    } catch (err) {
      content.appendChild(this._el("p", { class: "error" }, `Could not open the settings: ${err.message || err}`));
      return;
    }
    const title = this._t(`options.step.${tab.step}.title`) || tab.label;
    const { card, body } = this._card(title);
    content.appendChild(card);
    this._renderFlowForm(body, step, {
      prefix: "options",
      saveLabel: tab.step === "calibrate" ? "Apply" : "Save",
      onDone: () => {
        this._flow = null;
        // Settings saved: the integration reloads. Show the page again.
        setTimeout(() => {
          if (this._tab === tab.id) this._showTab(tab.id).then(() => this._flash("Saved"));
        }, 1200);
      },
    });
  }

  _flash(text) {
    const note = this._el("div", { class: "saved" }, text);
    const actions = this.shadowRoot.querySelector(".form-actions");
    if (actions) {
      actions.prepend(note);
      setTimeout(() => note.remove(), 3000);
    }
  }

  _renderFlowForm(body, step, opts) {
    const stepId = step.step_id;
    this._placeholders = step.description_placeholders || {};
    const base = `${opts.prefix}.step.${stepId}`;
    const description = this._t(`${base}.description`);
    // Keep the title (if any) and replace the rest.
    for (const el of [...body.children]) if (el.tagName !== "H2") el.remove();
    if (description) body.appendChild(this._markdown(description, "intro"));

    if (step.type !== "form") {
      body.appendChild(this._el("p", { class: "error" }, step.reason || "This page is not available."));
      return;
    }
    if (stepId === "calibrate" && opts.prefix === "options") {
      this._renderCalibration(body, step, opts);
      return;
    }
    const sections = (step.data_schema || []).filter((s) => s.type === "expandable").map((s) => s);
    const findSection = (name) => sections.find((s) => (s.schema || []).some((f) => f.name === name))?.name;
    const lookup = (field, kind, path) => {
      const section = path?.length ? path[path.length - 1] : findSection(field);
      if (section) {
        const v = this._t(`${base}.sections.${section}.${kind}.${field}`);
        if (v) return v;
      }
      return this._t(`${base}.${kind}.${field}`);
    };

    let data = {};
    for (const s of step.data_schema || []) {
      if (s.type === "expandable") {
        data[s.name] = {};
        for (const f of s.schema || []) if (f.default !== undefined) data[s.name][f.name] = f.default;
      } else if (s.default !== undefined) data[s.name] = s.default;
      else if (s.description?.suggested_value !== undefined) data[s.name] = s.description.suggested_value;
    }
    for (const s of sections) {
      for (const f of s.schema || []) {
        if (f.description?.suggested_value !== undefined && data[s.name][f.name] === undefined) {
          data[s.name][f.name] = f.description.suggested_value;
        }
      }
    }

    const form = document.createElement("ha-form");
    form.hass = this._hass;
    form.data = data;
    form.schema = step.data_schema;
    form.error = step.errors || {};
    form.computeLabel = (schema, _d, options) => {
      if (schema.type === "expandable") {
        return this._t(`${base}.sections.${schema.name}.name`) || schema.name;
      }
      return lookup(schema.name, "data", options?.path) || schema.name;
    };
    form.computeHelper = (schema, options) => {
      if (schema.type === "expandable") return this._t(`${base}.sections.${schema.name}.description`);
      const text = lookup(schema.name, "data_description", options?.path);
      if (text && text.includes("](")) return this._markdown(text);
      return text;
    };
    form.computeError = (error) => this._t(`${opts.prefix}.error.${error}`) || error;
    form.localizeValue = (key) => this._t(`selector.${key}`);
    form.addEventListener("value-changed", (ev) => {
      data = ev.detail.value;
      form.data = data;
    });
    this._forms.push(form);
    body.appendChild(form);

    const actions = this._el("div", { class: "form-actions" });
    const status = this._el("span", { class: "muted" });
    actions.appendChild(status);
    if (opts.onCancel) actions.appendChild(this._button("Cancel", opts.onCancel));
    const save = this._button(opts.saveLabel || "Save", async () => {
      save.disabled = true;
      status.textContent = "";
      try {
        const kind = this._flow?.kind || "options";
        const result = await this._hass.callApi(
          "POST",
          `config/config_entries/${kind}/flow/${step.flow_id}`,
          this._clean(data, step.data_schema),
        );
        if (result.type === "form") {
          this._forms = this._forms.filter((f) => f !== form);
          this._renderFlowForm(body, result, opts);
          if (!result.errors || !Object.keys(result.errors).length) this._flash("Applied");
        } else {
          if (result.type === "abort" && result.reason !== "reconfigure_successful") {
            status.textContent = this._t(`${opts.prefix}.abort.${result.reason}`) || result.reason;
          }
          opts.onDone?.(result);
        }
      } catch (err) {
        status.className = "error";
        status.textContent = err?.body?.message || err?.message || String(err);
      } finally {
        save.disabled = false;
      }
    }, "primary");
    actions.appendChild(save);
    body.appendChild(actions);
  }

  /**
   * Calibration: one row per value (name, slider, number box), and the bulbs
   * change while you drag. Saved only with "Save calibration".
   */
  _renderCalibration(body, step, opts) {
    const wrap = this._el("div", { class: "cal" });
    body.appendChild(wrap);
    const data = {};
    let timer = null;
    let sending = false;
    let again = false;
    const hint = "Changes show on the lights as you move a slider. Lights that are off don't change: switch them on first.";
    const live = this._el("p", { class: "cal-live" }, hint);
    const preview = async () => {
      if (sending) {
        again = true;
        return;
      }
      sending = true;
      try {
        await this._hass.callWS({ type: `${DOMAIN}/calibration_preview`, values: data });
        live.textContent = hint;
      } catch (err) {
        live.textContent = `Couldn't show the change: ${err.message || err.code || err}`;
      } finally {
        sending = false;
        if (again) {
          again = false;
          preview();
        }
      }
    };
    const schedule = () => {
      clearTimeout(timer);
      timer = setTimeout(preview, 120);
    };
    const row = (field, label, target) => {
      const sel = field.selector?.number || {};
      const value = field.default ?? sel.min ?? 0;
      target[field.name] = value;
      const r = this._el("div", { class: "cal-row" });
      r.appendChild(this._el("label", {}, label));
      const range = this._el("input", { type: "range", min: sel.min, max: sel.max, step: sel.step || 1 });
      range.value = value;
      const num = this._el("input", { type: "number", min: sel.min, max: sel.max, step: sel.step || 1 });
      num.value = value;
      const set = (v) => {
        const n = Number(v);
        if (Number.isNaN(n)) return;
        target[field.name] = n;
        range.value = n;
        num.value = n;
        this._calSwatches?.();
        schedule();
      };
      range.addEventListener("input", () => set(range.value));
      num.addEventListener("change", () => set(num.value));
      const box = this._el("div", { class: "num" });
      box.appendChild(num);
      box.appendChild(this._el("span", { class: "unit" }, sel.unit_of_measurement || ""));
      r.appendChild(range);
      r.appendChild(box);
      return r;
    };
    // Swatches: what the reference (and each bulb with its offset) should look like.
    const swatches = [];
    const refData = () => data.reference || {};
    const updateSwatches = () => {
      for (const sw of swatches) sw();
    };
    const box = (title, sub, swatchFn, big) => {
      const el = this._el("div", { class: "bulb" });
      const head = this._el("div", { class: "bulb-head" });
      const h = this._el("h3", {}, title);
      if (sub) h.appendChild(this._el("span", { class: "eid" }, sub));
      head.appendChild(h);
      if (swatchFn) {
        const k = this._el("span", { class: "swatch-k" });
        const sq = this._el("div", { class: `swatch ${big ? "big" : ""}` });
        head.appendChild(k);
        head.appendChild(sq);
        swatches.push(() => {
          const kelvin = swatchFn();
          sq.style.background = kelvinToRgb(kelvin);
          k.textContent = `${Math.round(kelvin)} K`;
        });
      }
      el.appendChild(head);
      wrap.appendChild(el);
      return el;
    };
    const stateFor = (name) =>
      Object.values(this._hass.states).find(
        (st) => st.entity_id.startsWith("light.") && (st.attributes.friendly_name === name || st.entity_id === name),
      );
    const bulbs = new Map();
    for (const field of step.data_schema || []) {
      if (field.type === "expandable") {
        data[field.name] = {};
        const el = box(
          this._t(`options.step.calibrate.sections.${field.name}.name`) || "Reference",
          "what every light shows now",
          () => Number(refData().reference_color || 2700),
          true,
        );
        for (const f of field.schema || []) {
          const label = this._t(`options.step.calibrate.sections.${field.name}.data.${f.name}`) || f.name;
          el.appendChild(row(f, label.replace(/^Reference (\w)/, (_m, c) => c.toUpperCase()), data[field.name]));
        }
        el.appendChild(
          this._el(
            "p",
            { class: "screen-note" },
            "The color squares are only a guide: every screen shows colors a little differently. " +
              "For the closest match, turn off Night Shift, True Tone and any blue-light or night filter on this screen.",
          ),
        );
      } else if (field.selector?.number) {
        const [bulb, kind] = field.name.split(" · ");
        if (!bulbs.has(bulb)) {
          const st = stateFor(bulb);
          const lo = st?.attributes.min_color_temp_kelvin;
          const hi = st?.attributes.max_color_temp_kelvin;
          const offsetField = `${bulb} · color offset`;
          bulbs.set(
            bulb,
            box(bulb, null, () => {
              let k = Number(refData().reference_color || 2700) + Number(data[offsetField] || 0);
              if (lo) k = Math.max(lo, k);
              if (hi) k = Math.min(hi, k);
              return k;
            }),
          );
        }
        bulbs.get(bulb).appendChild(row(field, kind === "brightness" ? "Brightness" : "Color offset", data));
      }
    }
    updateSwatches();
    this._calSwatches = updateSwatches;
    wrap.appendChild(live);

    const actions = this._el("div", { class: "form-actions" });
    const status = this._el("span", { class: "muted" });
    actions.appendChild(status);
    const save = this._button("Save calibration", async () => {
      save.disabled = true;
      try {
        const result = await this._hass.callApi(
          "POST",
          `config/config_entries/options/flow/${step.flow_id}`,
          { ...data, finish: true },
        );
        if (result.type === "form") this._renderFlowForm(body, result, opts);
        else opts.onDone?.(result);
      } catch (err) {
        status.className = "error";
        status.textContent = err?.body?.message || err?.message || String(err);
      } finally {
        save.disabled = false;
      }
    }, "primary");
    actions.appendChild(save);
    body.appendChild(actions);
  }

  /** Drop empty optional values, like the HA dialogs do. */
  _clean(data, schema) {
    const out = {};
    for (const s of schema || []) {
      const v = data[s.name];
      if (s.type === "expandable") out[s.name] = this._clean(v || {}, s.schema);
      else if (v !== undefined && v !== null && v !== "") out[s.name] = v;
    }
    return out;
  }

  async _closeFlow() {
    const flow = this._flow;
    this._flow = null;
    if (!flow || !this._hass) return;
    try {
      await this._hass.callApi("DELETE", `config/config_entries/${flow.kind}/flow/${flow.id}`);
    } catch (_err) {
      // Already finished.
    }
  }
}

customElements.define("adaptive-home-panel", AdaptiveHomePanel);
