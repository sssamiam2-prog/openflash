(() => {
  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => [...document.querySelectorAll(sel)];

  const state = {
    connected: false,
    monitoring: false,
    groupById: false,
    paused: false,
    messages: [],
    latestById: {},
    baselineById: null,
    changedIds: null,
    maxRows: 300,
    simRunning: false,
    vehicleId: "ford_f150_2019",
    vehicleName: "2019 Ford F-150 Lariat",
    calibrating: false,
    calChannel: "headlight_l",
    calDirty: false,
    showMarkers: true,
    selectedFrame: null,
  };

  let CHANNELS = [
    "headlight_l","headlight_r","high_beam_l","high_beam_r","turn_l","turn_r",
    "fog_l","fog_r","fog_rear","brake","reverse","backup_camera","drl_l","drl_r",
    "park_l","park_r","side_marker_l","side_marker_r","cargo","bed",
  ];

  const stateTruckView = { view: "front" };
  const DEFAULT_COLORS = {
    headlight_l: "#fff4c2", headlight_r: "#fff4c2",
    high_beam_l: "#ffffff", high_beam_r: "#ffffff",
    turn_l: "#ff9a1a", turn_r: "#ff9a1a",
    fog_l: "#ffe08a", fog_r: "#ffe08a", fog_rear: "#ff3b30",
    brake: "#ff2a2a", reverse: "#f5f8ff", backup_camera: "#dce9ff",
    drl_l: "#e8f2ff", drl_r: "#e8f2ff",
    park_l: "#ffc14d", park_r: "#ffc14d",
    side_marker_l: "#ff9a1a", side_marker_r: "#ff9a1a",
    cargo: "#fff7d6", bed: "#ffe08a",
    lightbar: "#6ec8ff",
  };

  function lampStyle(m) {
    const s = m.s != null ? m.s : Math.max(m.w || 10, m.h || 10);
    const w = m.w != null ? m.w : s;
    const h = m.h != null ? m.h : s;
    return `--x:${m.x}%;--y:${m.y}%;--s:${s}%;--w:${w}%;--h:${h}%;--c:${m.c}`;
  }

  function syncLightBounds() {
    const views = window.OpenFlashTruckViews;
    if (!views || !views.syncPhotoBounds) return;
    const stage = $("#truckStage");
    const photo = $("#truckPhoto");
    views.syncPhotoBounds(stage, photo, $("#lightLayer"));
    views.syncPhotoBounds(stage, photo, $("#calLayer"));
  }

  function ensureViewMaps(viewName) {
    const views = window.OpenFlashTruckViews;
    if (!views.maps) views.maps = {};
    if (!views.maps[viewName]) views.maps[viewName] = {};
    if (!views.extras) views.extras = { front: [], side: [], rear: [] };
    if (!views.extras[viewName]) views.extras[viewName] = [];
    return views;
  }

  function buildCalLayer(viewName) {
    const layer = $("#calLayer");
    const stage = $("#truckStage");
    if (stage) stage.classList.toggle("hide-markers", !state.showMarkers);
    if (!layer) return;
    if (!state.calibrating || !state.showMarkers) {
      layer.hidden = true;
      layer.innerHTML = "";
      return;
    }
    const views = ensureViewMaps(viewName);
    const map = views.maps[viewName] || {};
    const extras = views.extras[viewName] || [];
    const pins = Object.entries(map).map(([ch, m]) => {
      const selected = ch === state.calChannel ? " selected" : "";
      return `<button type="button" class="cal-pin${selected}" data-kind="map" data-channel="${ch}" data-label="${ch}" style="--x:${m.x}%;--y:${m.y}%;--c:${m.c || DEFAULT_COLORS[ch] || "#ffe566"}" title="${ch}"></button>`;
    });
    const extraPins = extras.map((m) => {
      const selected = `extra:${m.id}` === state.calChannel ? " selected" : "";
      return `<button type="button" class="cal-pin${selected}" data-kind="extra" data-extra-id="${m.id}" data-channel="${m.channel}" data-label="${m.id}" style="--x:${m.x}%;--y:${m.y}%;--c:${m.c || "#ffe566"}" title="extra ${m.id} → ${m.channel}"></button>`;
    });
    layer.hidden = false;
    layer.innerHTML = pins.join("") + extraPins.join("");
    syncLightBounds();
  }

  function buildLightLayer(viewName) {
    const views = window.OpenFlashTruckViews || {};
    const map = (views.maps && views.maps[viewName]) || {};
    const extras = (views.extras && views.extras[viewName]) || [];
    const layer = $("#lightLayer");
    if (!layer) return;
    const lamps = Object.entries(map).map(([ch, m]) => {
      const shape = m.shape || "burst";
      return `<span id="light-${ch}" class="light-hot ${shape}" data-channel="${ch}" style="${lampStyle(m)}"></span>`;
    });
    const extraLamps = extras.map((m) =>
      `<span id="light-extra-${m.id}" class="light-hot ${m.shape || "burst"}" data-channel="${m.channel}" style="${lampStyle(m)}"></span>`
    );
    const hl = map.headlight_l || map.headlight_r || { x: 26, y: 50 };
    const hr = map.headlight_r || { x: 74, y: 50 };
    const beams = viewName === "front"
      ? `<span class="beam-cone" id="beam-l" style="--x:${hl.x}%;--y:${hl.y}%"></span>
         <span class="beam-cone right" id="beam-r" style="--x:${hr.x}%;--y:${hr.y}%"></span>`
      : viewName === "side"
        ? `<span class="beam-cone" id="beam-l" style="--x:${(map.headlight_l || { x: 8 }).x - 3}%;--y:${(map.headlight_l || { y: 50 }).y}%"></span><span class="beam-cone" id="beam-r" style="display:none"></span>`
        : `<span class="beam-cone" id="beam-l" style="display:none"></span><span class="beam-cone" id="beam-r" style="display:none"></span>`;
    layer.innerHTML = lamps.join("") + extraLamps.join("") + beams;
    buildCalLayer(viewName);
    syncLightBounds();
    if (state.calibrating) previewCalChannel();
  }

  function setTruckView(viewName) {
    const views = window.OpenFlashTruckViews;
    if (!views || !views.images[viewName]) return;
    stateTruckView.view = viewName;
    const stage = $("#truckStage");
    if (stage) {
      stage.dataset.view = viewName;
      stage.setAttribute("aria-label", `${state.vehicleName} lighting preview`);
    }
    const photo = $("#truckPhoto");
    if (photo) {
      photo.src = views.images[viewName];
      photo.alt = `${state.vehicleName} ${viewName} view`;
      photo.addEventListener("load", syncLightBounds, { once: true });
    }
    buildLightLayer(viewName);
    fillCalChannelSelect();
    $$("#truckViewSwitch [data-truck-view]").forEach((b) => {
      b.classList.toggle("active", b.dataset.truckView === viewName);
    });
  }

  function renderCapability(profile) {
    const banner = $("#capabilityBanner");
    const list = $("#capabilityLimitations");
    const armBtn = $("#btnVehicleArm");
    const armPanel = $("#armPanel");
    const cap = (profile && (profile.capability_banner || profile.capabilities)) || {};
    const tx = !!cap.obd_lighting_tx;
    if (banner) {
      const title = cap.title || (tx ? "OBD lighting ready" : "OBD lighting not available");
      const summary = cap.summary || "";
      const bus = cap.preferred_bus ? ` Bus: <strong>${cap.preferred_bus}</strong>.` : "";
      const supported = (cap.supported_channels || []).join(", ");
      const partial = (cap.partial_channels || []).join(", ");
      banner.innerHTML = `<strong>${title}.</strong> ${summary}${bus}`
        + (supported ? `<br>Live channels: ${supported}` : "")
        + (partial ? `<br>Needs setup: ${partial}` : "");
      banner.hidden = false;
      banner.style.borderColor = tx ? "" : "#b42318";
    }
    if (list) {
      const items = [].concat(cap.limitations || [], cap.next_steps || []);
      list.innerHTML = items.map((t) => `<li>${t}</li>`).join("");
      list.hidden = !items.length;
    }
    if (armBtn) {
      armBtn.disabled = !tx;
      armBtn.title = tx ? "" : "Selected vehicle has no OBD lighting TX map";
    }
    if (armPanel) armPanel.style.opacity = tx ? "1" : "0.55";
    state.obdLightingTx = tx;
    state.capability = cap;
    state.mappingPlaybook = cap.mapping_playbook || null;
    if (cap.mapping_playbook) loadMappingLab(state.vehicleId);
  }

  function renderMappingLab(payload) {
    const verdict = $("#mappingVerdict");
    const phasesEl = $("#mappingPhases");
    const candEl = $("#mappingCandidates");
    const books = (payload && payload.playbooks) || [];
    const book = books[0];
    state.mappingBook = book || null;
    state.mappingCandidates = (payload && payload.experimental_candidates) || null;
    if (!book) {
      if (verdict) {
        verdict.textContent = "No self-mapping playbook for this vehicle. Use Snapshot → Show what changed for ad-hoc capture.";
      }
      if (phasesEl) phasesEl.textContent = "";
      if (candEl) candEl.textContent = "";
      return;
    }
    if (verdict) {
      verdict.innerHTML = `<strong>${book.title}</strong><br>${book.verdict || ""}`;
    }
    if (phasesEl) {
      const lines = [];
      (book.phases || []).forEach((ph) => {
        lines.push(`${ph.name}`);
        lines.push(`  Goal: ${ph.goal || ""}`);
        (ph.steps || []).forEach((s) => lines.push(`  • ${s}`));
        if (ph.caution) lines.push(`  Caution: ${ph.caution}`);
        lines.push("");
      });
      phasesEl.textContent = lines.join("\n");
    }
    if (candEl) {
      const cand = state.mappingCandidates;
      if (!cand) {
        candEl.textContent = "";
        return;
      }
      const frames = (cand.frames || []).map((f) => {
        const mut = f.mutate ? ` mutate byte${f.mutate.byte_index}=${f.mutate.value}` : "";
        return `${f.label}: id ${f.can_id}${mut}${f.data_hex ? ` data ${f.data_hex}` : ""}`;
      }).join("\n");
      candEl.innerHTML = `<strong>Experimental candidates (unverified):</strong><br><span style="white-space:pre-wrap">${cand.warning || ""}\n${frames}</span>`;
    }
  }

  async function loadMappingLab(vehicleId) {
    const id = vehicleId || state.vehicleId;
    if (!id) return;
    try {
      const data = await api(`/mapping/for-vehicle/${encodeURIComponent(id)}`);
      renderMappingLab(data);
    } catch (err) {
      const verdict = $("#mappingVerdict");
      if (verdict) verdict.textContent = `Mapping lab unavailable: ${err.message || err}`;
    }
  }

  function applyVehicleProfile(profile) {
    const views = window.OpenFlashTruckViews;
    if (!views || !profile) return;
    views.applyProfile(profile);
    state.vehicleId = profile.id || state.vehicleId;
    state.vehicleName = profile.name || state.vehicleName;
    CHANNELS = Array.isArray(profile.channels) && profile.channels.length
      ? profile.channels.slice()
      : CHANNELS;
    if (!CHANNELS.includes(state.calChannel) && !String(state.calChannel).startsWith("extra:")) {
      state.calChannel = CHANNELS[0] || "headlight_l";
    }
    renderCapability(profile);
    buildChannelPads();
    fillCalChannelSelect();
    fillMapChannelSelect();
    setTruckView(stateTruckView.view || "front");
  }

  function fillCalChannelSelect() {
    const sel = $("#calChannel");
    if (!sel) return;
    const views = ensureViewMaps(stateTruckView.view);
    const extras = views.extras[stateTruckView.view] || [];
    const opts = CHANNELS.map((ch) =>
      `<option value="${ch}">${ch}</option>`
    ).concat(extras.map((m) =>
      `<option value="extra:${m.id}">extra · ${m.id} (${m.channel})</option>`
    ));
    sel.innerHTML = opts.join("");
    if (![...sel.options].some((o) => o.value === state.calChannel)) {
      state.calChannel = CHANNELS[0] || "headlight_l";
    }
    sel.value = state.calChannel;
    syncCalSizeControl();
  }

  function syncCalSizeControl() {
    const size = $("#calSize");
    if (!size) return;
    const views = ensureViewMaps(stateTruckView.view);
    const view = stateTruckView.view;
    let lamp = null;
    if (String(state.calChannel).startsWith("extra:")) {
      const id = state.calChannel.slice(6);
      lamp = (views.extras[view] || []).find((e) => e.id === id) || null;
    } else {
      lamp = (views.maps[view] || {})[state.calChannel] || null;
    }
    size.value = String(lamp && lamp.s != null ? lamp.s : 12);
  }

  function previewCalChannel() {
    if (!state.calibrating) return;
    const lights = {};
    for (const ch of CHANNELS) lights[ch] = 0;
    const ch = String(state.calChannel).startsWith("extra:")
      ? (($("#calChannel")?.selectedOptions[0]?.textContent.match(/\(([^)]+)\)/) || [])[1] || "")
      : state.calChannel;
    const target = ch || state.calChannel;
    if (CHANNELS.includes(target) || target) lights[target] = 1;
    // Prefer explicit channel from map selection
    if (!String(state.calChannel).startsWith("extra:")) lights[state.calChannel] = 1;
    else {
      const views = ensureViewMaps(stateTruckView.view);
      const id = state.calChannel.slice(6);
      const extra = (views.extras[stateTruckView.view] || []).find((e) => e.id === id);
      if (extra) lights[extra.channel] = 1;
    }
    renderLights({ lights, playing: false });
  }

  function setCalibrating(on) {
    state.calibrating = !!on;
    const stage = $("#truckStage");
    const tools = $("#calibrateTools");
    const btn = $("#btnCalibrate");
    if (stage) stage.classList.toggle("calibrating", state.calibrating);
    if (tools) tools.hidden = !state.calibrating;
    if (btn) btn.textContent = state.calibrating ? "Calibrating…" : "Calibrate lights";
    fillCalChannelSelect();
    buildLightLayer(stateTruckView.view);
    const hint = $("#calHint");
    if (hint && state.calibrating) {
      hint.textContent = "Select a channel, click the photo to place it, or drag a pin. Save stores this vehicle’s layout.";
    }
  }

  function pctFromEvent(layer, evt) {
    const rect = layer.getBoundingClientRect();
    if (!rect.width || !rect.height) return null;
    const x = ((evt.clientX - rect.left) / rect.width) * 100;
    const y = ((evt.clientY - rect.top) / rect.height) * 100;
    return {
      x: Math.max(0, Math.min(100, Number(x.toFixed(2)))),
      y: Math.max(0, Math.min(100, Number(y.toFixed(2)))),
    };
  }

  function placeSelectedAt(x, y, { rebuild = true } = {}) {
    const views = ensureViewMaps(stateTruckView.view);
    const view = stateTruckView.view;
    const size = Number($("#calSize")?.value || 12);
    let lampEl = null;
    let pinSel = null;
    if (String(state.calChannel).startsWith("extra:")) {
      const id = state.calChannel.slice(6);
      const extras = views.extras[view] || [];
      const row = extras.find((e) => e.id === id);
      if (!row) return;
      row.x = x;
      row.y = y;
      if (row.s == null) row.s = size;
      lampEl = document.getElementById(`light-extra-${id}`);
      pinSel = `.cal-pin[data-kind="extra"][data-extra-id="${id}"]`;
    } else {
      const ch = state.calChannel;
      const prev = (views.maps[view] || {})[ch] || {};
      views.maps[view][ch] = {
        ...prev,
        x,
        y,
        s: size,
        c: prev.c || DEFAULT_COLORS[ch] || "#ffe566",
        shape: prev.shape || "burst",
      };
      lampEl = document.getElementById(`light-${ch}`);
      pinSel = `.cal-pin[data-kind="map"][data-channel="${ch}"]`;
    }
    state.calDirty = true;
    if (rebuild || !lampEl) {
      buildLightLayer(view);
      scheduleCalAutosave();
      return;
    }
    const lamp = String(state.calChannel).startsWith("extra:")
      ? (views.extras[view] || []).find((e) => e.id === state.calChannel.slice(6))
      : views.maps[view][state.calChannel];
    if (lampEl && lamp) lampEl.setAttribute("style", lampStyle(lamp));
    const pin = pinSel ? $(pinSel) : null;
    if (pin) {
      pin.style.setProperty("--x", `${x}%`);
      pin.style.setProperty("--y", `${y}%`);
    }
    previewCalChannel();
    scheduleCalAutosave();
  }

  let calAutosaveTimer = null;
  function scheduleCalAutosave() {
    if (!state.calibrating) return;
    if (calAutosaveTimer) clearTimeout(calAutosaveTimer);
    calAutosaveTimer = setTimeout(() => {
      saveCalLayout().catch((err) => {
        const hint = $("#calHint");
        if (hint) hint.textContent = `Autosave failed: ${err.message || err}`;
      });
    }, 600);
  }

  async function saveCalLayout() {
    const views = window.OpenFlashTruckViews;
    const profile = await api(`/vehicles/${state.vehicleId}/light-layout`, {
      method: "PUT",
      body: JSON.stringify({
        light_map: views.maps,
        extras: views.extras,
      }),
    });
    // Keep current calibrate selection / view; only refresh stored maps
    views.applyProfile(profile);
    state.calDirty = false;
    const hint = $("#calHint");
    if (hint) hint.textContent = `Saved light layout for ${state.vehicleName}.`;
  }

  async function refreshVehicles() {
    const data = await api("/vehicles");
    const sel = $("#vehicleSelect");
    if (!sel) return;
    const active = data.active_id;
    sel.innerHTML = (data.vehicles || []).map((v) => {
      const tag = v.obd_lighting_tx ? "OBD ready" : (v.capability_status || "preview");
      return `<option value="${v.id}" ${v.id === active ? "selected" : ""}>${v.name} · ${tag}</option>`;
    }).join("");
    const profile = await api("/vehicles/active");
    applyVehicleProfile(profile);
  }

  async function api(path, opts = {}) {
    const res = await fetch(`/api${path}`, {
      headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
      ...opts,
    });
    const text = await res.text();
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch { data = { raw: text }; }
    if (!res.ok) throw new Error((data && data.detail) || res.statusText);
    return data;
  }

  function setStatus(conn) {
    const status = (conn && conn.status) || "disconnected";
    const dot = $("#statusDot");
    const text = $("#statusText");
    text.textContent = status;
    dot.className = "dot";
    if (status === "monitoring" || status === "simulation") dot.classList.add("mon");
    else if (status === "connected") dot.classList.add("ok");
    else if (status === "error") dot.classList.add("err");
    else if (status === "probing") dot.classList.add("warn");

    state.connected = ["connected", "monitoring", "simulation"].includes(status);
    state.monitoring = status === "monitoring" || status === "simulation";
    $("#btnConnect").disabled = state.connected;
    $("#btnDisconnect").disabled = !state.connected;
    $("#btnMonitor").disabled = !state.connected;
    $("#btnMonitor").textContent = state.monitoring ? "Stop monitor" : "Start monitor";

    const info = $("#adapterInfo");
    info.innerHTML = "";
    if (conn && conn.adapter) {
      const a = conn.adapter;
      const rows = [
        ["Adapter", a.adapter_type],
        ["Port", a.port || "—"],
        ["Firmware", a.firmware || "—"],
        ["Voltage", a.voltage || "—"],
        ["Monitor", a.monitor_supported == null ? "—" : String(a.monitor_supported)],
        ["Notes", a.monitor_notes || ""],
      ];
      for (const [k, v] of rows) {
        const dt = document.createElement("dt");
        dt.textContent = k;
        const dd = document.createElement("dd");
        dd.textContent = v;
        info.append(dt, dd);
      }
    }
  }

  async function refreshPorts() {
    const data = await api("/ports");
    const sel = $("#portSelect");
    sel.innerHTML = "";
    if (!data.ports.length) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "No serial ports — use mock adapter";
      sel.appendChild(opt);
    } else {
      const ports = [...data.ports].sort((a, b) => Number(!!b.likely_elm327) - Number(!!a.likely_elm327));
      for (const p of ports) {
        const opt = document.createElement("option");
        opt.value = p.device;
        opt.textContent = `${p.device} — ${p.description}${p.likely_elm327 ? " ★" : ""}`;
        sel.appendChild(opt);
      }
      const prefer = (data.vlinker_candidates && data.vlinker_candidates[0])
        || (data.elm_candidates && data.elm_candidates[0]);
      if (prefer && prefer.device) sel.value = prefer.device;
    }
    refreshHost().catch(() => {});
    return data;
  }

  function setQrImage(imgEl, target, bust) {
    if (!imgEl) return;
    const q = `target=${encodeURIComponent(target || "scout")}&_=${bust || Date.now()}`;
    imgEl.src = `/api/host/qr?${q}`;
    imgEl.onerror = () => {
      imgEl.alt = "QR unavailable — open the phone URL below";
    };
  }

  async function refreshHost() {
    const host = await api("/host");
    const bust = Date.now();
    const urlBox = $("#phoneUrlList");
    const pubInput = $("#publicBaseInput");
    if (pubInput && document.activeElement !== pubInput) {
      pubInput.value = host.public_base_url || "";
    }
    if (urlBox) {
      const publicScout = host.public_scout_url;
      const scouts = host.scout_urls || [];
      const phones = host.phone_urls || [];
      let html = "";
      if (publicScout) {
        html += `<div><strong>Public Scout (any network):</strong> <a href="${publicScout}" target="_blank" rel="noopener">${publicScout}</a></div>`;
      }
      html += scouts.length
        ? `<div style="margin-top:0.35rem"><strong>Scout links:</strong> ${scouts.map((u) => `<a href="${u}" target="_blank" rel="noopener">${u}</a>`).join("<br>")}</div>`
        : "<div>No LAN IP found — start OpenFlash with --host 0.0.0.0 on the same Wi‑Fi.</div>";
      if (phones.length) {
        html += `<div style="margin-top:0.35rem"><strong>Phone home:</strong> ${phones.map((u) => `<a href="${u}" target="_blank" rel="noopener">${u}</a>`).join("<br>")}</div>`;
      }
      urlBox.innerHTML = html;
    }
    setQrImage($("#phoneQrImg"), "scout", bust);
    setQrImage($("#scoutQrImg"), "scout", bust);
    const scoutBox = $("#scoutPhoneUrl");
    if (scoutBox) {
      const preferred = host.public_scout_url || (host.scout_urls || [])[0];
      scoutBox.innerHTML = preferred
        ? `Scan the QR or open: <a href="${preferred}" target="_blank" rel="noopener">${preferred}</a>`
        : "Phone Scout needs a LAN IP or a public tunnel URL.";
    }
    const steps = $("#readySteps");
    if (steps) {
      const list = host.next_steps || [];
      steps.innerHTML = list.map((s) => `<div>• ${s}</div>`).join("");
    }
    return host;
  }

  function fillMapChannelSelect() {
    const sel = $("#mapChannel");
    if (!sel) return;
    const cur = sel.value;
    sel.innerHTML = CHANNELS.map((ch) => `<option value="${ch}">${ch}</option>`).join("");
    if (cur && CHANNELS.includes(cur)) sel.value = cur;
  }

  function updateSelectedFrameHint() {
    const el = $("#selectedFrameHint");
    if (!el) return;
    const f = state.selectedFrame;
    el.textContent = f
      ? `Selected frame: ${f.can_id_hex}  ${f.data_hex}`
      : "Selected frame: none — click a row in CAN monitor first";
  }

  async function connect() {
    const body = {
      port: $("#portSelect").value || null,
      adapter: $("#adapterSelect").value,
      baud_rate: Number($("#baudSelect").value),
      can_bus: $("#busSelect").value,
      read_only: true,
      verify_before_connect: true,
      use_simulation: $("#adapterSelect").value === "mock",
    };
    const conn = await api("/connection/connect", { method: "POST", body: JSON.stringify(body) });
    setStatus(conn);
    await refreshDiagnostics();
  }

  async function disconnect() {
    const conn = await api("/connection/disconnect", { method: "POST", body: "{}" });
    setStatus(conn);
  }

  async function toggleMonitor() {
    if (state.monitoring) {
      setStatus(await api("/connection/monitor/stop", { method: "POST", body: "{}" }));
    } else {
      setStatus(await api("/connection/monitor/start", { method: "POST", body: "{}" }));
    }
  }

  async function applyBus() {
    if (!state.connected) return;
    setStatus(await api("/connection/bus", {
      method: "POST",
      body: JSON.stringify({ can_bus: $("#busSelect").value }),
    }));
  }

  function trackLatest(batch) {
    if (!batch || !batch.length) return;
    for (const m of batch) {
      if (m && m.can_id_hex) state.latestById[m.can_id_hex] = m;
    }
  }

  function renderMessages(batch) {
    if (batch && batch.length) {
      trackLatest(batch);
      if (!state.paused) {
        state.messages.push(...batch);
        if (state.messages.length > state.maxRows) {
          state.messages = state.messages.slice(-state.maxRows);
        }
      }
    }
    if (state.paused && batch && batch.length) {
      // Keep latestById fresh while paused, but don't thrash the table.
      return;
    }
    const body = $("#msgBody");
    let rows;
    if (state.changedIds && state.changedIds.size) {
      rows = [...state.changedIds]
        .map((id) => state.latestById[id])
        .filter(Boolean)
        .sort((a, b) => String(a.can_id_hex).localeCompare(String(b.can_id_hex)));
    } else if (state.groupById) {
      rows = Object.values(state.latestById);
    } else {
      rows = state.messages;
    }

    const selectedKey = state.selectedFrame
      ? `${state.selectedFrame.can_id_hex}|${state.selectedFrame.data_hex}`
      : "";
    body.innerHTML = rows.slice(-200).map((m) => {
      const t = (m.timestamp || "").toString().split("T")[1] || m.timestamp || "";
      const key = `${m.can_id_hex}|${m.data_hex}`;
      const sel = key === selectedKey ? " selected-msg" : "";
      const chg = state.changedIds && state.changedIds.has(m.can_id_hex) ? " changed-msg" : "";
      const before = state.baselineById && state.baselineById[m.can_id_hex];
      const note = before && before !== m.data_hex
        ? `<div class="hint" style="margin:0">was ${before}</div>`
        : (before == null && state.changedIds && state.changedIds.has(m.can_id_hex)
          ? `<div class="hint" style="margin:0">new ID</div>`
          : "");
      return `<tr class="msg-row${sel}${chg}" data-can-id="${m.can_id_hex}" data-data-hex="${m.data_hex}" data-extended="${m.extended ? "1" : "0"}">
        <td>${t.replace("Z","").slice(0,12)}</td>
        <td class="can-id">${m.can_id_hex}</td>
        <td>${m.dlc}</td>
        <td>${m.data_hex}${note}</td>
        <td>${m.bus}</td>
        <td>${m.source}</td>
      </tr>`;
    }).join("");
  }

  function snapshotBaseline() {
    const snap = {};
    for (const [id, m] of Object.entries(state.latestById)) {
      snap[id] = m.data_hex || "";
    }
    state.baselineById = snap;
    state.changedIds = null;
    $("#btnShowChanged").disabled = Object.keys(snap).length === 0;
    const hint = $("#diffHint");
    if (hint) {
      hint.textContent = `Baseline saved (${Object.keys(snap).length} IDs). Flip the light ON, wait ~1s, then click “Show what changed”.`;
    }
    state.paused = true;
    $("#btnPauseMsg").textContent = "Resume";
    renderMessages([]);
  }

  function showChanged() {
    if (!state.baselineById) return;
    const changed = new Set();
    for (const [id, m] of Object.entries(state.latestById)) {
      const before = state.baselineById[id];
      const now = m.data_hex || "";
      if (before == null || before !== now) changed.add(id);
    }
    // IDs that disappeared entirely are less useful for lighting ON; skip
    state.changedIds = changed;
    state.groupById = true;
    $("#btnGroup").textContent = "Ungroup";
    state.paused = true;
    $("#btnPauseMsg").textContent = "Resume";
    const hint = $("#diffHint");
    if (hint) {
      hint.textContent = changed.size
        ? `${changed.size} ID(s) changed — click a yellow row, then assign it under Vehicle control.`
        : "No changes detected. Keep key in RUN, wait for traffic, snapshot again, then flip the light.";
    }
    renderMessages([]);
  }

  function clearDiff() {
    state.baselineById = null;
    state.changedIds = null;
    $("#btnShowChanged").disabled = true;
    const hint = $("#diffHint");
    if (hint) {
      hint.textContent = "Too fast to watch? Snapshot with the light off → flip the light on → Show what changed.";
    }
    renderMessages([]);
  }

  async function applyFilter() {
    const ids = $("#idFilter").value
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    await api("/monitor/filter", {
      method: "POST",
      body: JSON.stringify({
        ids,
        search: $("#searchBox").value,
        group_by_id: state.groupById,
      }),
    });
  }

  function renderLights(preview) {
    if (!preview || !preview.lights) return;
    const stage = $(".truck-stage");
    if (stage) stage.classList.toggle("playing", !!preview.playing);
    for (const ch of CHANNELS) {
      const v = preview.lights[ch] || 0;
      const on = v > 0.15;
      const el = document.getElementById(`light-${ch}`);
      if (el) {
        el.classList.toggle("on", on);
        el.style.setProperty("--i", String(Math.max(0.35, v)));
      }
    }
    // Paired extra blooms (fog L/R, dual tails, etc.)
    $$("#lightLayer [data-channel]").forEach((el) => {
      const ch = el.dataset.channel;
      const v = preview.lights[ch] || 0;
      el.classList.toggle("on", v > 0.15);
      el.style.setProperty("--i", String(Math.max(0.35, v)));
    });
    const hl = (preview.lights.headlight_l || 0) > 0.15 || (preview.lights.high_beam_l || 0) > 0.15;
    const hr = (preview.lights.headlight_r || 0) > 0.15 || (preview.lights.high_beam_r || 0) > 0.15;
    const beamL = $("#beam-l");
    const beamR = $("#beam-r");
    if (beamL) beamL.classList.toggle("on", (stateTruckView.view === "front" && hl) || (stateTruckView.view === "side" && hl));
    if (beamR) beamR.classList.toggle("on", stateTruckView.view === "front" && hr);

    // Suggest a useful camera angle while a pattern plays
    if (preview.playing && preview.lights) {
      const rearish = (preview.lights.brake || 0) + (preview.lights.reverse || 0)
        + (preview.lights.backup_camera || 0) + (preview.lights.fog_rear || 0);
      const frontish = (preview.lights.headlight_l || 0) + (preview.lights.headlight_r || 0)
        + (preview.lights.high_beam_l || 0) + (preview.lights.fog_l || 0) + (preview.lights.fog_r || 0);
      if (rearish > frontish + 0.5 && stateTruckView.view === "front") {
        /* keep manual control — don't auto-steal view */
      }
    }

    const hudName = $("#patternHudName");
    const hudStep = $("#patternHudStep");
    if (hudName && hudStep) {
      const live = !!preview.live_vehicle_linked;
      if (preview.playing && preview.pattern_name) {
        hudName.textContent = preview.pattern_name;
        hudStep.textContent = live
          ? `Step ${Number(preview.step_index || 0) + 1} · LIVE TX to truck`
          : `Step ${Number(preview.step_index || 0) + 1} · preview only`;
      } else {
        const active = Object.entries(preview.lights).filter(([, v]) => v > 0.15).map(([k]) => k);
        hudName.textContent = active.length ? (live ? "Manual LIVE" : "Manual preview") : "Idle";
        hudStep.textContent = active.length
          ? active.join(", ")
          : `Tap a pattern or channel${live ? " — armed TX" : ""}`;
      }
    }
    $$(".ch-btn").forEach((btn) => {
      const ch = btn.dataset.channel;
      btn.classList.toggle("active", (preview.lights[ch] || 0) > 0.15);
    });
  }

  function buildChannelPads() {
    const root = $("#channelPads");
    if (!root) return;
    root.innerHTML = CHANNELS.map((ch) =>
      `<button type="button" class="ch-btn" data-channel="${ch}">${ch.replaceAll("_"," ")}</button>`
    ).join("");
    if (!root.dataset.bound) {
      root.dataset.bound = "1";
      root.addEventListener("click", async (e) => {
        const btn = e.target.closest(".ch-btn");
        if (!btn) return;
        const ch = btn.dataset.channel;
        const on = !btn.classList.contains("active");
        const preview = await api("/lighting/manual", {
          method: "POST",
          body: JSON.stringify({ channel: ch, intensity: on ? 1 : 0 }),
        });
        renderLights(preview);
      });
    }
  }

  async function refreshPatterns() {
    const data = await api("/lighting/patterns");
    const root = $("#patternList");
    root.innerHTML = data.patterns.map((p) => {
      const canned = String(p.id || "").startsWith("canned-");
      return `
      <div class="pattern-item">
        <div>
          <strong>${p.name}</strong>
          <span>${p.description || p.execution_mode} · ${p.steps.length} steps${canned ? "" : " · custom"}</span>
        </div>
        <div class="pattern-actions">
          <button class="btn secondary" data-play="${p.id}" type="button">Play</button>
          <button class="btn secondary" data-copy="${p.id}" type="button">Copy</button>
          ${canned ? "" : `<button class="btn danger" data-del="${p.id}" type="button">Delete</button>`}
        </div>
      </div>`;
    }).join("");
    root.onclick = async (e) => {
      const play = e.target.closest("[data-play]");
      if (play) {
        const preview = await api(`/lighting/play/${play.dataset.play}`, { method: "POST", body: "{}" });
        renderLights(preview);
        return;
      }
      const copy = e.target.closest("[data-copy]");
      if (copy) {
        const src = (data.patterns || []).find((p) => p.id === copy.dataset.copy);
        if (!src) return;
        const name = prompt("Name for copied pattern", `Copy of ${src.name}`);
        if (!name) return;
        await api("/lighting/patterns", {
          method: "POST",
          body: JSON.stringify({
            name,
            description: src.description || "",
            loop: src.loop !== false,
            execution_mode: "simulation_only",
            steps: src.steps,
          }),
        });
        await refreshPatterns();
        return;
      }
      const del = e.target.closest("[data-del]");
      if (del) {
        if (!confirm("Delete this custom pattern?")) return;
        await api(`/lighting/patterns/${del.dataset.del}`, { method: "DELETE" });
        await refreshPatterns();
      }
    };
  }

  function renderHorn(preview) {
    if (!preview) return;
    const bar = $("#hornLevelBar");
    if (bar) bar.style.width = `${Math.round((preview.level || 0) * 100)}%`;
    const freq = $("#hornFreqPill");
    if (freq) freq.textContent = preview.level > 0 ? `${Math.round(preview.frequency_hz || 0)} Hz` : "0 Hz";
    const name = $("#hornPatternPill");
    if (name) name.textContent = preview.playing && preview.pattern_name ? preview.pattern_name : (preview.playing ? "Honking" : "Idle");
    const wave = $("#hornWavePill");
    if (wave) wave.textContent = preview.muted ? "muted" : (preview.level > 0 ? "audio on" : "silent");
    if (window.OpenFlashHornAudio) window.OpenFlashHornAudio.update(preview);
    const muteBtn = $("#btnHornMute");
    if (muteBtn) muteBtn.textContent = preview.muted ? "Unmute audio" : "Mute audio";
  }

  async function refreshHornPatterns() {
    const data = await api("/horn/patterns");
    const root = $("#hornPatternList");
    if (!root) return;
    root.innerHTML = data.patterns.map((p) => `
      <div class="pattern-item">
        <div>
          <strong>${p.name}</strong>
          <span>${p.description || ""} · ${p.steps.length} steps${p.loop ? "" : " · one-shot"}</span>
        </div>
        <button class="btn secondary" data-horn-play="${p.id}" type="button">Play</button>
      </div>`).join("");
    root.onclick = async (e) => {
      const btn = e.target.closest("[data-horn-play]");
      if (!btn) return;
      if (window.OpenFlashHornAudio) await window.OpenFlashHornAudio.ensure();
      renderHorn(await api(`/horn/play/${btn.dataset.hornPlay}`, { method: "POST", body: "{}" }));
    };
  }

  let hornMuted = false;

  function renderVehicle(v) {
    if (!v) return;
    const armed = !!(v.arm && v.arm.armed);
    const cap = v.capability || state.capability || {};
    const txOk = !!cap.obd_lighting_tx;
    const pill = $("#vehicleArmPill");
    if (pill) {
      pill.textContent = armed ? "ARMED" : "disarmed";
      pill.style.background = armed ? "#b42318" : "";
      pill.style.color = armed ? "#fff" : "";
    }
    const modePill = $("#lightingModePill");
    if (modePill) {
      modePill.textContent = armed ? "LIVE TX" : (txOk ? "preview" : "no OBD TX");
      modePill.style.background = armed ? "#b42318" : "";
      modePill.style.color = armed ? "#fff" : "";
    }
    const armBtn = $("#btnVehicleArm");
    if (armBtn) {
      armBtn.disabled = !txOk || armed;
      armBtn.title = txOk ? "" : "Selected vehicle has no OBD lighting TX map";
    }
    const banner = $("#lightingBanner");
    if (banner) {
      if (armed) {
        banner.hidden = false;
        banner.innerHTML = "<strong>LIVE TX armed.</strong> Supported channels/patterns send to the truck. Disarm anytime.";
      } else {
        banner.hidden = true;
      }
    }
    const pills = $("#vehiclePills");
    if (pills) {
      const g = v.gesture || {};
      const cfg = g.config || {};
      const stalk = (v.map && v.map.stalk_channels) || [];
      const uds = (v.map && v.map.uds_channels) || [];
      pills.innerHTML = [
        armed ? "TX on" : "TX off",
        txOk ? "map ready" : "preview only",
        `bus ${cap.preferred_bus || (v.map && v.map.preferred_bus) || "—"}`,
        stalk.length ? `stalk ${stalk.length}` : null,
        uds.length ? `uds ${uds.length}` : null,
        g.learning ? "LEARNING" : null,
      ].filter(Boolean).map((t) => `<span class="pill">${t}</span>`).join("");
    }
    const hint = $("#gestureHint");
    if (hint && v.gesture) hint.textContent = v.gesture.last_event || hint.textContent;
    const mapHint = $("#mapHint");
    if (mapHint && v.map) {
      const n = (v.map.configured_channels || []).length;
      mapHint.textContent = n
        ? `TX-ready: ${n} / ${v.map.total_channels} — ${(v.map.configured_channels || []).join(", ")}`
        : `TX-ready: 0 / ${v.map.total_channels}`;
    }
    const udsHint = $("#udsHint");
    if (udsHint && v.map) {
      const uds = v.map.uds_channels || [];
      udsHint.textContent = uds.length
        ? `UDS enabled: ${uds.join(", ")}. Probe finds candidate DIDs; assign one per lamp and test on private property.`
        : "No UDS lamp DIDs enabled yet. Arm TX → Probe BCM DIDs → assign a hit to headlight/fog/park.";
    }
    if (v.probe && Array.isArray(v.probe.hits)) {
      const dl = $("#udsDidHits");
      if (dl) {
        dl.innerHTML = v.probe.hits.map((h) => `<option value="${h.did_hex}">`).join("");
      }
      const pr = $("#probeResultHint");
      if (pr) {
        pr.textContent = `Last probe: checked ${v.probe.checked || 0}, hits ${(v.probe.hits || []).length}`
          + ((v.probe.hits || []).length ? ` — ${(v.probe.hits || []).slice(0, 12).map((h) => h.did_hex).join(", ")}` : "");
      }
    }
    if (cfgFieldsReady && v.gesture && v.gesture.config) {
      $("#pressCount").value = v.gesture.config.presses_to_toggle;
      $("#pressWindow").value = v.gesture.config.window_ms;
    }
  }

  let cfgFieldsReady = false;

  async function refreshVehicle() {
    const v = await api("/vehicle");
    renderVehicle(v);
    // populate bound pattern select from lighting patterns
    const lp = await api("/lighting/patterns");
    const sel = $("#boundPattern");
    if (sel) {
      const cur = (v.gesture && v.gesture.config && v.gesture.config.bound_pattern_id) || "";
      sel.innerHTML = `<option value="">(none)</option>` + lp.patterns.map((p) =>
        `<option value="${p.id}">${p.name}</option>`
      ).join("");
      if (cur) sel.value = cur;
    }
    cfgFieldsReady = true;
  }

  async function refreshRecordings() {
    const data = await api("/recordings");
    const status = await api("/recordings/status");
    $("#recStatus").textContent = status.active
      ? `Recording “${status.name}” — ${status.message_count} msgs`
      : "Idle";
    const list = $("#recList");
    list.innerHTML = (data.recordings || []).map((r) => `
      <div class="pattern-item">
        <div>
          <strong>${r.name}</strong>
          <span>${r.message_count} msgs · ${r.bus} · ${r.created_at}</span>
        </div>
        <a class="btn secondary" href="/api/recordings/${r.id}/export?fmt=csv">CSV</a>
      </div>`).join("") || "<p class='hint'>No recordings yet.</p>";

    for (const sel of [$("#cmpA"), $("#cmpB")]) {
      const cur = sel.value;
      sel.innerHTML = (data.recordings || []).map((r) =>
        `<option value="${r.id}">${r.name} (${r.message_count})</option>`
      ).join("");
      if (cur) sel.value = cur;
    }
  }

  async function refreshProfiles() {
    const data = await api("/profiles");
    $("#profileList").innerHTML = data.profiles.map((p) => `
      <div class="pattern-item">
        <div>
          <strong>${p.name}</strong>
          <span>${p.description || ""}</span>
        </div>
        <button class="btn secondary" data-load-profile="${p.name}" type="button">Load</button>
      </div>`).join("");
    $("#profileList").onclick = async (e) => {
      const btn = e.target.closest("[data-load-profile]");
      if (!btn) return;
      const profile = await api(`/profiles/${encodeURIComponent(btn.dataset.loadProfile)}`);
      $("#baudSelect").value = String(profile.connection.baud_rate);
      $("#busSelect").value = profile.connection.can_bus;
      $("#adapterSelect").value = profile.connection.adapter === "auto" ? "auto" : profile.connection.adapter;
      alert(`Loaded profile “${profile.name}” (read-only enforced).`);
    };
  }

  async function refreshDiagnostics() {
    const d = await api("/diagnostics");
    setStatus(d.connection);
    $("#diagPills").innerHTML = [
      `v${d.version}`,
      `safety:${d.safety_mode}`,
      `rate:${d.monitor.message_rate_hz}Hz`,
      `total:${d.monitor.total_messages}`,
      `sim:${d.simulation.running ? "on" : "off"}`,
    ].map((t) => `<span class="pill">${t}</span>`).join("");
    const kv = $("#diagKv");
    kv.innerHTML = "";
    const rows = [
      ["Caps", (d.adapter_capabilities || []).join(", ") || "—"],
      ["Rec", d.recording.active ? d.recording.name : "idle"],
      ["Lighting", d.lighting.playing ? d.lighting.pattern_name : "idle"],
    ];
    for (const [k, v] of rows) {
      const dt = document.createElement("dt"); dt.textContent = k;
      const dd = document.createElement("dd"); dd.textContent = v;
      kv.append(dt, dd);
    }
    state.simRunning = !!d.simulation.running;
    $("#btnSimNet").textContent = state.simRunning ? "Stop sim network" : "Start sim network";
  }

  function connectWs() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws/live`);
    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.messages) renderMessages(msg.messages);
      if (msg.stats) $("#ratePill").textContent = `${msg.stats.message_rate_hz} Hz`;
      if (msg.connection) setStatus(msg.connection);
      if (msg.lighting) renderLights(msg.lighting);
      if (msg.horn) renderHorn(msg.horn);
      if (msg.vehicle) renderVehicle(msg.vehicle);
      if (msg.recording) {
        $("#recStatus").textContent = msg.recording.active
          ? `Recording “${msg.recording.name}” — ${msg.recording.message_count} msgs`
          : $("#recStatus").textContent.startsWith("Recording") ? "Idle" : $("#recStatus").textContent;
      }
    };
    ws.onclose = () => setTimeout(connectWs, 1500);
  }

  // Main section tabs only (not Front/Side/Rear truck view chips)
  $$(".tabs > .tab[data-view]").forEach((tab) => {
    tab.addEventListener("click", () => {
      $$(".tabs > .tab[data-view]").forEach((t) => t.classList.remove("active"));
      $$(".view").forEach((v) => v.classList.remove("active"));
      tab.classList.add("active");
      const panel = $(`#view-${tab.dataset.view}`);
      if (panel) panel.classList.add("active");
    });
  });

  // Bindings
  $("#btnRefreshPorts").onclick = () => refreshPorts().catch(alert);
  const btnRefreshQr = $("#btnRefreshQr");
  if (btnRefreshQr) {
    btnRefreshQr.onclick = () => refreshHost().catch((err) => alert(err.message || String(err)));
  }
  const btnSavePublicUrl = $("#btnSavePublicUrl");
  if (btnSavePublicUrl) {
    btnSavePublicUrl.onclick = async () => {
      try {
        await api("/host/public-base", {
          method: "POST",
          body: JSON.stringify({ url: ($("#publicBaseInput")?.value || "").trim() }),
        });
        await refreshHost();
      } catch (err) {
        alert(err.message || String(err));
      }
    };
  }
  const btnClearPublicUrl = $("#btnClearPublicUrl");
  if (btnClearPublicUrl) {
    btnClearPublicUrl.onclick = async () => {
      try {
        await api("/host/public-base", { method: "POST", body: JSON.stringify({ url: "" }) });
        await refreshHost();
      } catch (err) {
        alert(err.message || String(err));
      }
    };
  }
  $("#btnConnect").onclick = () => connect().catch(alert);
  $("#btnDisconnect").onclick = () => disconnect().catch(alert);
  $("#btnMonitor").onclick = () => toggleMonitor().catch(alert);
  $("#busSelect").onchange = () => applyBus().catch(alert);
  $("#btnApplyFilter").onclick = () => applyFilter().catch(alert);
  $("#btnGroup").onclick = async () => {
    state.groupById = !state.groupById;
    if (!state.groupById) state.changedIds = null;
    $("#btnGroup").textContent = state.groupById ? "Ungroup" : "Group by ID";
    await applyFilter();
    renderMessages([]);
  };
  $("#btnPauseMsg").onclick = () => {
    state.paused = !state.paused;
    $("#btnPauseMsg").textContent = state.paused ? "Resume" : "Pause";
    if (!state.paused) renderMessages([]);
  };
  $("#btnSnapBaseline").onclick = () => snapshotBaseline();
  $("#btnShowChanged").onclick = () => showChanged();
  $("#btnClearDiff").onclick = () => clearDiff();
  const btnLoadPlaybook = $("#btnLoadPlaybook");
  if (btnLoadPlaybook) {
    btnLoadPlaybook.onclick = () => loadMappingLab(state.vehicleId).catch((err) => alert(err.message || String(err)));
  }
  const btnWatchIds = $("#btnWatchIds");
  if (btnWatchIds) {
    btnWatchIds.onclick = async () => {
      const book = state.mappingBook;
      const ids = [];
      (book && book.phases || []).forEach((ph) => (ph.watch_ids || []).forEach((id) => ids.push(id)));
      const cand = state.mappingCandidates;
      (cand && cand.also_watch || []).forEach((id) => ids.push(id));
      const uniq = [...new Set(ids.map(String))];
      if (!uniq.length) {
        alert("Load a playbook first (Toyota / Ford Police).");
        return;
      }
      $("#idFilter").value = uniq.join(",");
      await applyFilter();
    };
  }

  function renderDiscovery(d) {
    state.discovery = d || null;
    const el = $("#discStatus");
    const hitsEl = $("#discHits");
    if (!el) return;
    if (!d) {
      el.textContent = "Discovery idle.";
      if (hitsEl) hitsEl.textContent = "";
      return;
    }
    const cur = d.current ? `0x${d.current.did_hex}` : "—";
    const pulse = d.last_pulse ? ` last=${d.last_pulse.did_hex}` : "";
    el.textContent = `${d.message || ""} | ${d.queue_index}/${d.queue_total} current=${cur}${pulse}`
      + (d.awaiting_mark ? " — awaiting mark" : "");
    if (hitsEl) {
      const lines = (d.hits || []).map((h) => {
        return `${h.did_hex}${h.channel ? " → " + h.channel : ""} ${h.notes || ""}`;
      });
      hitsEl.textContent = lines.length ? ("Hits:\n" + lines.join("\n")) : "No hits yet.";
    }
  }

  function discBody(mode, source) {
    const custom = ($("#discCustom").value || "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    return {
      acknowledge_risk: !!$("#discAckRisk").checked,
      acknowledge_legal: !!$("#discAckLegal").checked,
      mode,
      source: source || $("#discSource").value || "candidates",
      custom_dids: custom,
      limit: Number($("#discLimit").value || 40),
      hold_ms: Number($("#discHold").value || 450),
    };
  }

  async function refreshDiscovery() {
    renderDiscovery(await api("/discovery"));
  }

  if ($("#btnDiscSafe")) {
    $("#btnDiscSafe").onclick = async () => {
      try {
        let d = await api("/discovery/start", {
          method: "POST",
          body: JSON.stringify(discBody("return_control", $("#discSource").value === "discovered" ? "discovered" : "candidates")),
        });
        renderDiscovery(d);
        d = await api("/discovery/batch", { method: "POST", body: JSON.stringify({ max_steps: Number($("#discLimit").value || 40) }) });
        renderDiscovery(d);
      } catch (err) {
        alert(err.message || String(err));
      }
    };
  }
  if ($("#btnDiscFlash")) {
    $("#btnDiscFlash").onclick = async () => {
      try {
        const src = $("#discSource").value || "discovered";
        renderDiscovery(await api("/discovery/start", {
          method: "POST",
          body: JSON.stringify(discBody("flash_test", src === "candidates" ? "discovered" : src)),
        }));
      } catch (err) {
        alert(err.message || String(err));
      }
    };
  }
  if ($("#btnDiscPulse")) {
    $("#btnDiscPulse").onclick = async () => {
      try {
        renderDiscovery(await api("/discovery/pulse", { method: "POST", body: "{}" }));
      } catch (err) {
        alert(err.message || String(err));
      }
    };
  }
  if ($("#btnDiscHit")) {
    $("#btnDiscHit").onclick = async () => {
      try {
        renderDiscovery(await api("/discovery/mark", {
          method: "POST",
          body: JSON.stringify({ result: "hit", channel: $("#discChannel").value }),
        }));
      } catch (err) {
        alert(err.message || String(err));
      }
    };
  }
  if ($("#btnDiscMiss")) {
    $("#btnDiscMiss").onclick = async () => {
      try {
        renderDiscovery(await api("/discovery/mark", {
          method: "POST",
          body: JSON.stringify({ result: "miss" }),
        }));
      } catch (err) {
        alert(err.message || String(err));
      }
    };
  }
  if ($("#btnDiscSkip")) {
    $("#btnDiscSkip").onclick = async () => {
      try {
        renderDiscovery(await api("/discovery/mark", {
          method: "POST",
          body: JSON.stringify({ result: "skip" }),
        }));
      } catch (err) {
        alert(err.message || String(err));
      }
    };
  }
  if ($("#btnDiscAssign")) {
    $("#btnDiscAssign").onclick = async () => {
      try {
        const hits = (state.discovery && state.discovery.hits) || [];
        const hit = [...hits].reverse().find((h) => h.channel && h.did_hex);
        if (!hit) {
          alert("No channel-tagged hit yet. Pulse → Mark HIT with a channel first.");
          return;
        }
        const res = await api("/discovery/assign", {
          method: "POST",
          body: JSON.stringify({ did_hex: hit.did_hex, channel: hit.channel, enable: true }),
        });
        renderDiscovery(res.discovery || state.discovery);
        alert(`Assigned DID ${hit.did_hex} → ${hit.channel}`);
      } catch (err) {
        alert(err.message || String(err));
      }
    };
  }
  if ($("#btnDiscStop")) {
    $("#btnDiscStop").onclick = async () => {
      try {
        renderDiscovery(await api("/discovery/stop", { method: "POST", body: "{}" }));
      } catch (err) {
        alert(err.message || String(err));
      }
    };
  }
  refreshDiscovery().catch(() => {});
  $("#btnClearMsg").onclick = async () => {
    state.messages = [];
    state.latestById = {};
    clearDiff();
    await api("/monitor/clear", { method: "POST", body: "{}" });
    renderMessages([]);
  };
  $("#btnSimNet").onclick = async () => {
    if (state.simRunning) await api("/simulation/stop", { method: "POST", body: "{}" });
    else await api("/simulation/start", { method: "POST", body: "{}" });
    await refreshDiagnostics();
  };
  $("#btnLightsOff").onclick = async () => renderLights(await api("/lighting/all-off", { method: "POST", body: "{}" }));
  $("#btnStopPattern").onclick = async () => renderLights(await api("/lighting/stop", { method: "POST", body: "{}" }));
  $("#btnVehicleArm").onclick = async () => {
    try {
      const res = await api("/vehicle/arm", {
        method: "POST",
        body: JSON.stringify({
          acknowledge_risk: $("#ackRisk").checked,
          acknowledge_legal: $("#ackLegal").checked,
          enable_lighting_tx: true,
          enable_horn_tx: false,
        }),
      });
      renderVehicle(res.status || (await api("/vehicle")));
    } catch (e) { alert(e.message); }
  };
  $("#btnVehicleDisarm").onclick = async () => {
    await api("/vehicle/disarm", { method: "POST", body: "{}" });
    await refreshVehicle();
  };
  const btnProbe = $("#btnProbeBcm");
  if (btnProbe) {
    btnProbe.onclick = async () => {
      try {
        btnProbe.disabled = true;
        btnProbe.textContent = "Probing…";
        const limit = Number($("#probeLimit")?.value || 80);
        const res = await api("/vehicle/bcm/probe-dids", {
          method: "POST",
          body: JSON.stringify({ limit }),
        });
        renderVehicle(res.status || (await api("/vehicle")));
        const n = (res.probe && res.probe.hits && res.probe.hits.length) || 0;
        alert(n ? `Probe done — ${n} DID hit(s). Pick one in the DID field and Assign.` : "Probe done — no IOControl hits. Try key RUN, HS-CAN, higher limit, or capture DIDs from FORScan.");
      } catch (e) {
        alert(e.message);
      } finally {
        btnProbe.disabled = false;
        btnProbe.textContent = "Probe BCM DIDs";
      }
    };
  }
  const btnAssignUds = $("#btnAssignUds");
  if (btnAssignUds) {
    btnAssignUds.onclick = async () => {
      try {
        const channel = $("#udsChannel")?.value;
        const did_hex = ($("#udsDid")?.value || "").trim();
        if (!channel || !did_hex) {
          alert("Pick a channel and DID hex");
          return;
        }
        const res = await api("/vehicle/lighting-map/assign-uds", {
          method: "POST",
          body: JSON.stringify({ channel, did_hex, enable: true }),
        });
        renderVehicle(res.status || (await api("/vehicle")));
        alert(`Enabled UDS ${did_hex} → ${channel}`);
      } catch (e) {
        alert(e.message);
      }
    };
  }
  $("#btnLearnStart").onclick = async () => {
    const g = await api("/vehicle/gesture/learn/start", { method: "POST", body: "{}" });
    $("#gestureHint").textContent = g.last_event || "Learning…";
  };
  $("#btnLearnSave").onclick = async () => {
    const g = await api("/vehicle/gesture/learn/stop", { method: "POST", body: JSON.stringify({ save: true }) });
    $("#gestureHint").textContent = g.last_event || "Saved";
    await refreshVehicle();
  };
  $("#btnSaveGesture").onclick = async () => {
    const cur = await api("/vehicle");
    const cfg = cur.gesture.config;
    cfg.presses_to_toggle = Number($("#pressCount").value);
    cfg.window_ms = Number($("#pressWindow").value);
    const pid = $("#boundPattern").value || null;
    cfg.bound_pattern_id = pid;
    const opt = $("#boundPattern").selectedOptions[0];
    cfg.bound_pattern_name = pid ? opt.textContent : null;
    await api("/vehicle/gesture", { method: "POST", body: JSON.stringify(cfg) });
    await refreshVehicle();
  };
  $("#btnHonk").onclick = async () => {
    if (window.OpenFlashHornAudio) await window.OpenFlashHornAudio.ensure();
    renderHorn(await api("/horn/honk", { method: "POST", body: JSON.stringify({ duration_ms: 280 }) }));
  };
  $("#btnHornStop").onclick = async () => renderHorn(await api("/horn/stop", { method: "POST", body: "{}" }));
  $("#btnHornMute").onclick = async () => {
    hornMuted = !hornMuted;
    if (window.OpenFlashHornAudio) window.OpenFlashHornAudio.setEnabled(!hornMuted);
    renderHorn(await api("/horn/mute", { method: "POST", body: JSON.stringify({ muted: hornMuted }) }));
  };
  $("#btnSavePattern").onclick = async () => {
    let steps;
    try { steps = JSON.parse($("#patternSteps").value); }
    catch { alert("Invalid steps JSON"); return; }
    await api("/lighting/patterns", {
      method: "POST",
      body: JSON.stringify({
        name: $("#patternName").value || "Custom",
        description: "User pattern",
        execution_mode: "simulation_only",
        steps,
      }),
    });
    await refreshPatterns();
  };
  $("#btnRecStart").onclick = async () => {
    await api("/recordings/start", {
      method: "POST",
      body: JSON.stringify({ bus: $("#busSelect").value }),
    });
    await refreshRecordings();
  };
  $("#btnRecStop").onclick = async () => {
    await api("/recordings/stop", { method: "POST", body: "{}" });
    await refreshRecordings();
  };
  $("#btnRecRefresh").onclick = () => refreshRecordings().catch(alert);
  $("#btnCompare").onclick = async () => {
    const out = await api("/recordings/compare", {
      method: "POST",
      body: JSON.stringify({ a_id: $("#cmpA").value, b_id: $("#cmpB").value }),
    });
    $("#cmpOut").textContent = JSON.stringify({
      only_in_a: out.only_in_a,
      only_in_b: out.only_in_b,
      common_ids: out.common_ids,
      a_count: out.a.message_count,
      b_count: out.b.message_count,
    }, null, 2);
  };
  $("#btnSaveProfile").onclick = async () => {
    const base = await api("/profiles/default");
    base.name = $("#profileName").value || `profile_${Date.now()}`;
    base.description = "Saved from OpenFlash UI";
    base.connection.baud_rate = Number($("#baudSelect").value);
    base.connection.can_bus = $("#busSelect").value;
    base.connection.adapter = $("#adapterSelect").value;
    await api("/profiles", { method: "POST", body: JSON.stringify(base) });
    await refreshProfiles();
  };

  // Truck view switcher
  const viewSwitch = $("#truckViewSwitch");
  if (viewSwitch) {
    viewSwitch.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-truck-view]");
      if (!btn) return;
      setTruckView(btn.dataset.truckView);
    });
  }

  const vehicleSelect = $("#vehicleSelect");
  if (vehicleSelect) {
    vehicleSelect.addEventListener("change", async () => {
      try {
        if (state.calDirty && !confirm("Discard unsaved light placement changes?")) {
          vehicleSelect.value = state.vehicleId;
          return;
        }
        try { await api("/vehicle/disarm", { method: "POST", body: "{}" }); } catch (_) {}
        const profile = await api("/vehicles/active", {
          method: "POST",
          body: JSON.stringify({ id: vehicleSelect.value }),
        });
        state.calDirty = false;
        applyVehicleProfile(profile);
        await refreshVehicle();
      } catch (err) {
        alert(err.message || String(err));
      }
    });
  }

  const btnCalibrate = $("#btnCalibrate");
  if (btnCalibrate) {
    btnCalibrate.onclick = () => setCalibrating(!state.calibrating);
  }
  const chkShowMarkers = $("#chkShowMarkers");
  if (chkShowMarkers) {
    chkShowMarkers.onchange = () => {
      state.showMarkers = !!chkShowMarkers.checked;
      buildCalLayer(stateTruckView.view);
    };
  }
  const btnCalDone = $("#btnCalDone");
  if (btnCalDone) {
    btnCalDone.onclick = () => {
      if (state.calDirty && !confirm("Leave calibrate without saving?")) return;
      setCalibrating(false);
    };
  }
  const btnCalSave = $("#btnCalSave");
  if (btnCalSave) {
    btnCalSave.onclick = () => saveCalLayout().catch((err) => alert(err.message || String(err)));
  }
  const calChannel = $("#calChannel");
  if (calChannel) {
    calChannel.onchange = () => {
      state.calChannel = calChannel.value;
      syncCalSizeControl();
      buildCalLayer(stateTruckView.view);
      previewCalChannel();
    };
  }
  const calSize = $("#calSize");
  if (calSize) {
    calSize.oninput = () => {
      const views = ensureViewMaps(stateTruckView.view);
      const view = stateTruckView.view;
      const s = Number(calSize.value);
      if (String(state.calChannel).startsWith("extra:")) {
        const id = state.calChannel.slice(6);
        const row = (views.extras[view] || []).find((e) => e.id === id);
        if (row) row.s = s;
      } else if (views.maps[view][state.calChannel]) {
        views.maps[view][state.calChannel].s = s;
      } else {
        return;
      }
      state.calDirty = true;
      buildLightLayer(view);
    };
  }

  // Calibrate: click to place, drag pins
  const calLayer = $("#calLayer");
  if (calLayer) {
    let drag = null;
    calLayer.addEventListener("pointerdown", (e) => {
      if (!state.calibrating) return;
      const pin = e.target.closest(".cal-pin");
      if (pin) {
        e.preventDefault();
        const kind = pin.dataset.kind;
        state.calChannel = kind === "extra" ? `extra:${pin.dataset.extraId}` : pin.dataset.channel;
        if (calChannel) calChannel.value = state.calChannel;
        syncCalSizeControl();
        drag = { pointerId: e.pointerId };
        pin.classList.add("dragging", "selected");
        calLayer.setPointerCapture(e.pointerId);
        previewCalChannel();
        buildCalLayer(stateTruckView.view);
        return;
      }
      const pct = pctFromEvent(calLayer, e);
      if (!pct) return;
      placeSelectedAt(pct.x, pct.y);
    });
    calLayer.addEventListener("pointermove", (e) => {
      if (!drag || e.pointerId !== drag.pointerId) return;
      const pct = pctFromEvent(calLayer, e);
      if (!pct) return;
      placeSelectedAt(pct.x, pct.y, { rebuild: false });
    });
    const endDrag = (e) => {
      if (!drag || e.pointerId !== drag.pointerId) return;
      drag = null;
      try { calLayer.releasePointerCapture(e.pointerId); } catch {}
      buildLightLayer(stateTruckView.view);
    };
    calLayer.addEventListener("pointerup", endDrag);
    calLayer.addEventListener("pointercancel", endDrag);
  }

  window.addEventListener("resize", () => syncLightBounds());

  // Device preview: Windows / Tablet / Phone
  function setDevicePreview(mode) {
    const next = ["windows", "tablet", "phone"].includes(mode) ? mode : "windows";
    document.body.dataset.preview = next;
    $$("#devicePreview [data-preview]").forEach((b) => {
      b.classList.toggle("active", b.dataset.preview === next);
    });
    try { localStorage.setItem("openflash.preview", next); } catch {}
    // Relayout lighting overlay after frame resize
    requestAnimationFrame(() => {
      syncLightBounds();
      window.dispatchEvent(new Event("resize"));
    });
  }
  const devicePreview = $("#devicePreview");
  if (devicePreview) {
    devicePreview.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-preview]");
      if (!btn) return;
      setDevicePreview(btn.dataset.preview);
    });
    let saved = "windows";
    try { saved = localStorage.getItem("openflash.preview") || "windows"; } catch {}
    setDevicePreview(saved);
  }

  const msgBody = $("#msgBody");
  if (msgBody) {
    msgBody.addEventListener("click", (e) => {
      const row = e.target.closest("tr.msg-row");
      if (!row) return;
      state.selectedFrame = {
        can_id_hex: row.dataset.canId,
        data_hex: row.dataset.dataHex,
        extended: row.dataset.extended === "1",
      };
      updateSelectedFrameHint();
      $$("#msgBody tr.msg-row").forEach((r) => r.classList.toggle("selected-msg", r === row));
    });
  }

  const btnAssignFrame = $("#btnAssignFrame");
  if (btnAssignFrame) {
    btnAssignFrame.addEventListener("click", async () => {
      const f = state.selectedFrame;
      if (!f) {
        alert("Click a CAN monitor row first to select a frame.");
        return;
      }
      const channel = $("#mapChannel")?.value;
      const mapState = $("#mapState")?.value || "on";
      if (!channel) return;
      const res = await api("/vehicle/lighting-map/assign", {
        method: "POST",
        body: JSON.stringify({
          channel,
          state: mapState,
          can_id: f.can_id_hex,
          data_hex: f.data_hex,
          extended: !!f.extended,
          replace: true,
        }),
      });
      renderVehicle(res.status);
      refreshHost().catch(() => {});
      alert(`Assigned ${f.can_id_hex} → ${channel} ${mapState.toUpperCase()}`);
    });
  }
  const btnClearChannelMap = $("#btnClearChannelMap");
  if (btnClearChannelMap) {
    btnClearChannelMap.addEventListener("click", async () => {
      const channel = $("#mapChannel")?.value;
      if (!channel) return;
      const current = await api("/vehicle/lighting-map");
      if (!current.channels || !current.channels[channel]) return;
      current.channels[channel] = { on: [], off: [] };
      await api("/vehicle/lighting-map", { method: "POST", body: JSON.stringify(current) });
      await refreshVehicle();
      refreshHost().catch(() => {});
    });
  }

  // Boot
  buildChannelPads();
  fillMapChannelSelect();
  updateSelectedFrameHint();
  Promise.all([
    refreshVehicles(),
    refreshPorts(),
    refreshPatterns(),
    refreshHornPatterns(),
    refreshVehicle(),
    refreshRecordings(),
    refreshProfiles(),
    refreshDiagnostics(),
    refreshHost(),
  ]).catch(console.error);
  connectWs();
})();
