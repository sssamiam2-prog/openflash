(() => {
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => [...document.querySelectorAll(s)];

  const state = {
    connected: false,
    monitoring: false,
    sim: false,
    messages: [],
    truckView: "front",
    vehicleName: "2019 Ford F-150 Lariat",
  };

  function syncLightBounds() {
    const views = window.OpenFlashTruckViews;
    if (!views || !views.syncPhotoBounds) return;
    views.syncPhotoBounds($("#mobileTruckStage"), $("#mTruckPhoto"), $("#mLightLayer"));
  }

  function setTruckView(viewName) {
    const views = window.OpenFlashTruckViews;
    if (!views || !views.images[viewName]) return;
    state.truckView = viewName;
    const photo = $("#mTruckPhoto");
    if (photo) {
      photo.src = views.images[viewName];
      photo.alt = `${state.vehicleName} ${viewName}`;
      photo.addEventListener("load", syncLightBounds, { once: true });
    }
    const map = views.maps[viewName] || {};
    const extras = (views.extras && views.extras[viewName]) || [];
    const layer = $("#mLightLayer");
    if (layer) {
      const styleOf = (m) => {
        const s = m.s != null ? m.s : Math.max(m.w || 10, m.h || 10);
        return `--x:${m.x}%;--y:${m.y}%;--s:${s}%;--w:${m.w || s}%;--h:${m.h || s}%;--c:${m.c}`;
      };
      layer.innerHTML = Object.entries(map).map(([ch, m]) =>
        `<span id="m-${ch}" class="light-hot ${m.shape || "burst"}" data-channel="${ch}" style="${styleOf(m)}"></span>`
      ).join("") + extras.map((m) =>
        `<span id="m-extra-${m.id}" class="light-hot ${m.shape || "burst"}" data-channel="${m.channel}" style="${styleOf(m)}"></span>`
      ).join("");
    }
    syncLightBounds();
    $$("#mViewSwitch [data-truck-view]").forEach((b) => {
      b.classList.toggle("accent", b.dataset.truckView === viewName);
      b.classList.toggle("secondary", b.dataset.truckView !== viewName);
    });
  }

  function applyVehicleProfile(profile) {
    const views = window.OpenFlashTruckViews;
    if (!views || !profile) return;
    views.applyProfile(profile);
    state.vehicleName = profile.name || state.vehicleName;
    setTruckView(state.truckView || "front");
  }

  async function refreshVehicles() {
    const data = await api("/vehicles");
    const sel = $("#mVehicleSelect");
    if (!sel) return;
    sel.innerHTML = (data.vehicles || []).map((v) =>
      `<option value="${v.id}" ${v.id === data.active_id ? "selected" : ""}>${v.name}</option>`
    ).join("");
    applyVehicleProfile(await api("/vehicles/active"));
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

  function setConn(conn) {
    const status = (conn && conn.status) || "disconnected";
    $("#statusText").textContent = status;
    const dot = $("#statusDot");
    dot.className = "dot";
    if (status === "monitoring" || status === "simulation") dot.classList.add("mon");
    else if (status === "connected") dot.classList.add("on");

    state.connected = ["connected", "monitoring", "simulation"].includes(status);
    state.monitoring = status === "monitoring" || status === "simulation";
    $("#btnConnect").disabled = state.connected;
    $("#btnDisconnect").disabled = !state.connected;
    $("#btnMonitor").disabled = !state.connected;
    $("#btnMonitor").textContent = state.monitoring ? "Stop mon" : "Monitor";

    const pills = $("#hostPills");
    const a = conn && conn.adapter;
    pills.innerHTML = [
      a ? a.adapter_type : "no adapter",
      a && a.port ? a.port : "—",
      a && a.firmware ? String(a.firmware).slice(0, 28) : "",
      conn && conn.can_bus ? conn.can_bus : "",
    ].filter(Boolean).map((t) => `<span class="pill">${t}</span>`).join("");
  }

  async function refreshPorts() {
    const data = await api("/ports");
    const sel = $("#portSelect");
    sel.innerHTML = "";
    if (!data.ports.length) {
      sel.innerHTML = `<option value="">No COM ports — pair vLinker or use Mock</option>`;
    } else {
      for (const p of data.ports) {
        const opt = document.createElement("option");
        opt.value = p.device;
        const star = p.likely_elm327 ? " ★" : "";
        opt.textContent = `${p.device} — ${p.description}${star}`;
        sel.appendChild(opt);
      }
    }
    if (data.bluetooth_spp_hint) {
      $("#hostHint").textContent = data.bluetooth_spp_hint;
    }
    return data;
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
    setConn(await api("/connection/connect", { method: "POST", body: JSON.stringify(body) }));
  }

  async function disconnect() {
    setConn(await api("/connection/disconnect", { method: "POST", body: "{}" }));
  }

  async function toggleMonitor() {
    if (state.monitoring) setConn(await api("/connection/monitor/stop", { method: "POST", body: "{}" }));
    else setConn(await api("/connection/monitor/start", { method: "POST", body: "{}" }));
  }

  function renderMsgs(batch) {
    if (batch && batch.length) {
      state.messages.push(...batch);
      if (state.messages.length > 120) state.messages = state.messages.slice(-120);
    }
    $("#msgBox").innerHTML = state.messages.slice(-80).map((m) => {
      const t = String(m.timestamp || "").split("T")[1] || "";
      return `<div class="msg-row"><span>${t.slice(0, 8)}</span><span class="id">${m.can_id_hex}</span><span>${m.data_hex}</span></div>`;
    }).join("");
  }

  function renderLights(preview) {
    if (!preview || !preview.lights) return;
    const stage = $("#mobileTruckStage");
    if (stage) stage.classList.toggle("playing", !!preview.playing);
    $$("#mLightLayer [data-channel]").forEach((el) => {
      const val = preview.lights[el.dataset.channel] || 0;
      el.classList.toggle("on", val > 0.15);
      el.style.setProperty("--i", String(Math.max(0.35, val)));
    });
    const hudName = $("#mHudName");
    const hudStep = $("#mHudStep");
    if (hudName && hudStep) {
      if (preview.playing && preview.pattern_name) {
        hudName.textContent = preview.pattern_name;
        hudStep.textContent = `Step ${Number(preview.step_index || 0) + 1} · sim only`;
      } else {
        const active = Object.entries(preview.lights).filter(([, v]) => v > 0.15).map(([k]) => k);
        hudName.textContent = active.length ? "Manual preview" : "Idle";
        hudStep.textContent = active.length ? active.join(", ") : "Play a pattern to preview";
      }
    }
  }

  async function refreshPatterns() {
    const data = await api("/lighting/patterns");
    $("#patternList").innerHTML = data.patterns.map((p) => `
      <div class="pat">
        <div><strong>${p.name}</strong><span>${p.steps.length} steps · sim only</span></div>
        <div class="row" style="gap:0.35rem">
          <button class="btn secondary" type="button" data-play="${p.id}">Play</button>
          <button class="btn secondary" type="button" data-copy="${p.id}">Copy</button>
        </div>
      </div>`).join("");
    $("#patternList").onclick = async (e) => {
      const play = e.target.closest("[data-play]");
      if (play) {
        renderLights(await api(`/lighting/play/${play.dataset.play}`, { method: "POST", body: "{}" }));
        return;
      }
      const copy = e.target.closest("[data-copy]");
      if (!copy) return;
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
    };
  }

  function renderHorn(preview) {
    if (!preview) return;
    const freq = $("#mHornFreq");
    const name = $("#mHornName");
    if (freq) freq.textContent = preview.level > 0 ? `${Math.round(preview.frequency_hz || 0)} Hz` : "0 Hz";
    if (name) name.textContent = preview.playing && preview.pattern_name ? preview.pattern_name : (preview.playing ? "Honking" : "Idle");
    if (window.OpenFlashHornAudio) window.OpenFlashHornAudio.update(preview);
  }

  async function refreshHornPatterns() {
    const data = await api("/horn/patterns");
    const root = $("#mHornPatterns");
    if (!root) return;
    root.innerHTML = data.patterns.map((p) => `
      <div class="pat">
        <div><strong>${p.name}</strong><span>${p.description || "sim only"}</span></div>
        <button class="btn secondary" type="button" data-horn-play="${p.id}">Play</button>
      </div>`).join("");
    root.onclick = async (e) => {
      const btn = e.target.closest("[data-horn-play]");
      if (!btn) return;
      if (window.OpenFlashHornAudio) await window.OpenFlashHornAudio.ensure();
      renderHorn(await api(`/horn/play/${btn.dataset.hornPlay}`, { method: "POST", body: "{}" }));
    };
  }

  function connectWs() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws/live`);
    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.connection) setConn(msg.connection);
      if (msg.messages) renderMsgs(msg.messages);
      if (msg.stats) {
        $("#ratePill").textContent = `${msg.stats.message_rate_hz} Hz`;
        $("#totalPill").textContent = `${msg.stats.total_messages} msgs`;
      }
      if (msg.lighting) renderLights(msg.lighting);
      if (msg.horn) renderHorn(msg.horn);
      if (msg.simulation) {
        state.sim = !!msg.simulation.running;
        $("#btnSim").textContent = state.sim ? "Stop sim" : "Sim network";
      }
    };
    ws.onclose = () => setTimeout(connectWs, 1600);
  }

  // Nav
  $$(".nav button").forEach((btn) => {
    btn.addEventListener("click", () => {
      $$(".nav button").forEach((b) => b.classList.remove("active"));
      $$(".view").forEach((v) => v.classList.remove("active"));
      btn.classList.add("active");
      $(`#view-${btn.dataset.view}`).classList.add("active");
    });
  });

  $("#btnRefresh").onclick = () => refreshPorts().catch((e) => alert(e.message));
  $("#btnConnect").onclick = () => connect().catch((e) => alert(e.message));
  $("#btnDisconnect").onclick = () => disconnect().catch((e) => alert(e.message));
  $("#btnMonitor").onclick = () => toggleMonitor().catch((e) => alert(e.message));
  $("#busSelect").onchange = async () => {
    if (!state.connected) return;
    try {
      setConn(await api("/connection/bus", {
        method: "POST",
        body: JSON.stringify({ can_bus: $("#busSelect").value }),
      }));
    } catch (e) { alert(e.message); }
  };
  $("#btnClear").onclick = async () => {
    state.messages = [];
    await api("/monitor/clear", { method: "POST", body: "{}" });
    renderMsgs([]);
  };
  $("#btnSim").onclick = async () => {
    if (state.sim) await api("/simulation/stop", { method: "POST", body: "{}" });
    else await api("/simulation/start", { method: "POST", body: "{}" });
  };
  $("#btnLightsOff").onclick = async () => renderLights(await api("/lighting/all-off", { method: "POST", body: "{}" }));
  $("#btnStopPat").onclick = async () => renderLights(await api("/lighting/stop", { method: "POST", body: "{}" }));
  const mHonk = $("#mBtnHonk");
  if (mHonk) mHonk.onclick = async () => {
    if (window.OpenFlashHornAudio) await window.OpenFlashHornAudio.ensure();
    renderHorn(await api("/horn/honk", { method: "POST", body: JSON.stringify({ duration_ms: 280 }) }));
  };
  const mHornStop = $("#mBtnHornStop");
  if (mHornStop) mHornStop.onclick = async () => renderHorn(await api("/horn/stop", { method: "POST", body: "{}" }));

  const mViewSwitch = $("#mViewSwitch");
  if (mViewSwitch) {
    mViewSwitch.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-truck-view]");
      if (!btn) return;
      setTruckView(btn.dataset.truckView);
    });
  }

  const mVehicleSelect = $("#mVehicleSelect");
  if (mVehicleSelect) {
    mVehicleSelect.addEventListener("change", async () => {
      try {
        applyVehicleProfile(await api("/vehicles/active", {
          method: "POST",
          body: JSON.stringify({ id: mVehicleSelect.value }),
        }));
      } catch (err) {
        alert(err.message || String(err));
      }
    });
  }

  window.addEventListener("resize", () => syncLightBounds());

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/static/sw.js").catch(() => {});
  }

  Promise.all([
    api("/health").then(() => api("/diagnostics")).then((d) => setConn(d.connection)),
    refreshVehicles(),
    refreshPorts(),
    refreshPatterns(),
    refreshHornPatterns(),
  ]).catch((e) => {
    $("#statusText").textContent = "host offline";
    $("#hostHint").textContent = e.message;
  });
  connectWs();
})();
