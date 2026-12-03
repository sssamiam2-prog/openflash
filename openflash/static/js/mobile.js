(() => {
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => [...document.querySelectorAll(s)];

  // When Light Scout is opened from GitHub Pages (or another origin), set ?host=https://your-tunnel
  // so API/WebSocket calls hit the laptop tunnel instead of github.io.
  const API_BASE = (() => {
    const params = new URLSearchParams(location.search);
    const q = params.get("host") || params.get("api");
    if (q) {
      try {
        localStorage.setItem("openflash_api_base", String(q).replace(/\/$/, ""));
      } catch { /* ignore */ }
    }
    try {
      return (localStorage.getItem("openflash_api_base") || "").replace(/\/$/, "");
    } catch {
      return "";
    }
  })();

  const state = {
    connected: false,
    monitoring: false,
    sim: false,
    messages: [],
    truckView: "front",
    vehicleName: "2019 Ford F-150 Lariat",
    discovery: null,
    wake: null,
    apiBase: API_BASE,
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
    const res = await fetch(`${state.apiBase}/api${path}`, {
      headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
      credentials: state.apiBase ? "include" : "same-origin",
      ...opts,
    });
    const text = await res.text();
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch { data = { raw: text }; }
    if (!res.ok) throw new Error((data && (data.detail || data.raw)) || res.statusText);
    return data;
  }

  function wsUrl() {
    if (state.apiBase) {
      const u = new URL(state.apiBase);
      const proto = u.protocol === "https:" ? "wss" : "ws";
      return `${proto}://${u.host}/ws/live`;
    }
    const proto = location.protocol === "https:" ? "wss" : "ws";
    return `${proto}://${location.host}/ws/live`;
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

  function buzz(ms = 180) {
    try { if (navigator.vibrate) navigator.vibrate(ms); } catch { /* ignore */ }
  }

  async function keepAwake(on) {
    try {
      if (!on) {
        if (state.wake) { await state.wake.release(); state.wake = null; }
        return;
      }
      if (navigator.wakeLock && !state.wake) {
        state.wake = await navigator.wakeLock.request("screen");
        state.wake.addEventListener("release", () => { state.wake = null; });
      }
    } catch { /* unsupported / denied */ }
  }

  function renderScout(d) {
    state.discovery = d || null;
    const didEl = $("#scoutDid");
    const msgEl = $("#scoutMsg");
    const awaitEl = $("#scoutAwait");
    const statusBox = $("#scoutStatus");
    const pills = $("#scoutPills");
    const hitsEl = $("#scoutHits");
    const lampSel = $("#scoutLampSelect");
    const confirmBtn = $("#scoutConfirm");
    const replayBtn = $("#scoutReplay");
    if (!didEl) return;

    const awaiting = !!(d && d.awaiting_mark);
    const cur = d && d.current ? `0x${d.current.did_hex}` : "—";
    const last = d && d.last_pulse ? d.last_pulse.did_hex : null;
    didEl.textContent = awaiting && last ? `0x${last}` : cur;
    msgEl.textContent = (d && d.message) || "Start a session, then send a trigger.";
    if (statusBox) statusBox.classList.toggle("awaiting", awaiting);
    if (awaitEl) {
      awaitEl.textContent = awaiting
        ? "Watch the truck. Choose the lamp that flashed on/off, or No flash observed — then Confirm."
        : (d && d.active ? "Ready — tap Send trigger, then walk around the vehicle." : "Session idle — run Safe scan, then Start session.");
    }
    if (pills) {
      pills.innerHTML = [
        d && d.active ? "active" : "idle",
        d && d.mode ? d.mode : "",
        d ? `${d.queue_index || 0}/${d.queue_total || 0}` : "",
        awaiting ? "REPORT WHAT YOU SAW" : "",
      ].filter(Boolean).map((t) => `<span class="pill">${t}</span>`).join("");
    }
    if (hitsEl) {
      const hits = (d && d.hits) || [];
      hitsEl.textContent = hits.length
        ? hits.map((h) => `${h.did_hex}${h.channel ? " → " + h.channel : ""}`).join("\n")
        : "None yet.";
    }
    const canReport = !!(d && d.active && awaiting && d.mode === "flash_test");
    if (lampSel) {
      lampSel.disabled = !canReport;
      if (!canReport) lampSel.value = "";
    }
    if (confirmBtn) confirmBtn.disabled = !canReport;
    if (replayBtn) replayBtn.disabled = !canReport;
    const chip = $("#modeChip");
    if (chip) chip.textContent = awaiting ? "Watch!" : (d && d.active ? "Scout" : "Wi‑Fi");
    if (awaiting) buzz(120);
    keepAwake(!!(d && d.active));
  }

  function scoutAcks() {
    return {
      acknowledge_risk: !!$("#scoutAckRisk")?.checked,
      acknowledge_legal: !!$("#scoutAckLegal")?.checked,
    };
  }

  async function scoutMark(result, channel) {
    const body = {
      result,
      channel: channel || null,
      auto_pulse_next: !!$("#scoutAutoPulse")?.checked,
      notes: "Marked from phone Light Scout",
    };
    renderScout(await api("/discovery/mark", { method: "POST", body: JSON.stringify(body) }));
  }

  function showView(name) {
    $$(".nav button").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
    $$(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${name}`));
    if (name === "scout") {
      api("/discovery").then(renderScout).catch(() => {});
      location.hash = "scout";
    } else if (location.hash === "#scout" && name !== "scout") {
      history.replaceState(null, "", location.pathname + location.search);
    }
  }

  function connectWs() {
    const ws = new WebSocket(wsUrl());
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
      if (msg.discovery) renderScout(msg.discovery);
      if (msg.simulation) {
        state.sim = !!msg.simulation.running;
        $("#btnSim").textContent = state.sim ? "Stop sim" : "Sim network";
      }
    };
    ws.onclose = () => setTimeout(connectWs, 1600);
  }

  // Nav
  $$(".nav button").forEach((btn) => {
    btn.addEventListener("click", () => showView(btn.dataset.view));
  });
  if (location.hash === "#scout") showView("scout");
  window.addEventListener("hashchange", () => {
    if (location.hash === "#scout") showView("scout");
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

  const scoutSafe = $("#scoutSafe");
  if (scoutSafe) {
    scoutSafe.onclick = async () => {
      try {
        const acks = scoutAcks();
        let d = await api("/discovery/start", {
          method: "POST",
          body: JSON.stringify({
            ...acks,
            mode: "return_control",
            source: "candidates",
            limit: 40,
          }),
        });
        renderScout(d);
        d = await api("/discovery/batch", { method: "POST", body: JSON.stringify({ max_steps: 40 }) });
        renderScout(d);
        alert(`Safe scan done. Support hits: ${(d.hits || []).length}. Now Start flash.`);
      } catch (e) { alert(e.message || String(e)); }
    };
  }
  function scoutRepeats() {
    return Number($("#scoutRepeats")?.value || 3);
  }

  const scoutStart = $("#scoutStart");
  if (scoutStart) {
    scoutStart.onclick = async () => {
      try {
        const d = await api("/discovery/start", {
          method: "POST",
          body: JSON.stringify({
            ...scoutAcks(),
            mode: "flash_test",
            source: "discovered",
            limit: 40,
            hold_ms: Number($("#scoutHold")?.value || 500),
          }),
        });
        renderScout(d);
        buzz(80);
      } catch (e) { alert(e.message || String(e)); }
    };
  }
  const scoutPulse = $("#scoutPulse");
  if (scoutPulse) {
    scoutPulse.onclick = async () => {
      try {
        renderScout(await api("/discovery/pulse", {
          method: "POST",
          body: JSON.stringify({ repeats: scoutRepeats() }),
        }));
        buzz(200);
      } catch (e) { alert(e.message || String(e)); }
    };
  }
  const scoutStop = $("#scoutStop");
  if (scoutStop) {
    scoutStop.onclick = async () => {
      try {
        renderScout(await api("/discovery/stop", { method: "POST", body: "{}" }));
        keepAwake(false);
      } catch (e) { alert(e.message || String(e)); }
    };
  }
  const scoutConfirm = $("#scoutConfirm");
  if (scoutConfirm) {
    scoutConfirm.onclick = async () => {
      const val = $("#scoutLampSelect")?.value || "";
      if (!val) {
        alert("Choose a lamp from the list, or “No flash observed”.");
        return;
      }
      try {
        if (val === "__none__") await scoutMark("miss");
        else await scoutMark("hit", val);
        if ($("#scoutLampSelect")) $("#scoutLampSelect").value = "";
      } catch (e) { alert(e.message || String(e)); }
    };
  }
  const scoutReplay = $("#scoutReplay");
  if (scoutReplay) {
    scoutReplay.onclick = async () => {
      try {
        renderScout(await api("/discovery/replay", {
          method: "POST",
          body: JSON.stringify({ repeats: scoutRepeats() }),
        }));
        buzz(200);
      } catch (e) { alert(e.message || String(e)); }
    };
  }

  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && state.discovery && state.discovery.active) {
      keepAwake(true);
    }
  });

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/static/sw.js").catch(() => {});
  }

  const apiBaseInput = $("#apiBaseInput");
  if (apiBaseInput) apiBaseInput.value = state.apiBase || "";
  const btnSaveApiBase = $("#btnSaveApiBase");
  if (btnSaveApiBase) {
    btnSaveApiBase.onclick = () => {
      const v = (apiBaseInput?.value || "").trim().replace(/\/$/, "");
      try {
        if (v) localStorage.setItem("openflash_api_base", v);
        else localStorage.removeItem("openflash_api_base");
      } catch { /* ignore */ }
      location.href = v ? `${location.pathname}?host=${encodeURIComponent(v)}${location.hash}` : `${location.pathname}${location.hash}`;
    };
  }

  Promise.all([
    api("/health").then(() => api("/diagnostics")).then((d) => setConn(d.connection)),
    refreshVehicles(),
    refreshPorts(),
    refreshPatterns(),
    refreshHornPatterns(),
    api("/discovery").then(renderScout).catch(() => {}),
  ]).catch((e) => {
    $("#statusText").textContent = "host offline";
    $("#hostHint").textContent = e.message + (state.apiBase ? "" : " — if you are off Wi‑Fi, paste the tunnel URL above.");
  });
  connectWs();
})();
