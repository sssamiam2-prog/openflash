/** Multi-vehicle light maps + photo-bounds sync for object-fit:contain stages. */
window.OpenFlashTruckViews = {
  id: "ford_f150_2019",
  name: "2019 Ford F-150 Lariat",
  channels: [
    "headlight_l", "headlight_r", "high_beam_l", "high_beam_r",
    "turn_l", "turn_r", "fog_l", "fog_r", "fog_rear",
    "brake", "reverse", "backup_camera", "drl_l", "drl_r",
    "park_l", "park_r", "side_marker_l", "side_marker_r", "cargo", "bed",
  ],
  images: {
    front: "/static/img/vehicles/ford_f150_2019/front.jpg",
    side: "/static/img/vehicles/ford_f150_2019/side.jpg",
    rear: "/static/img/vehicles/ford_f150_2019/rear.jpg",
  },
  maps: {},
  extras: { front: [], side: [], rear: [] },

  applyProfile(profile) {
    if (!profile) return this;
    this.id = profile.id || this.id;
    this.name = profile.name || this.name;
    this.channels = Array.isArray(profile.channels) ? profile.channels.slice() : this.channels;
    this.images = Object.assign({}, this.images, profile.images || {});
    // Deep clone so calibrate edits / saves can't mutate stale API objects
    const maps = profile.light_map || {};
    this.maps = {
      front: Object.assign({}, maps.front || {}),
      side: Object.assign({}, maps.side || {}),
      rear: Object.assign({}, maps.rear || {}),
    };
    for (const view of ["front", "side", "rear"]) {
      for (const [ch, lamp] of Object.entries(this.maps[view])) {
        this.maps[view][ch] = Object.assign({}, lamp || {});
      }
    }
    const extras = profile.extras || {};
    this.extras = {
      front: (extras.front || []).map((e) => Object.assign({}, e)),
      side: (extras.side || []).map((e) => Object.assign({}, e)),
      rear: (extras.rear || []).map((e) => Object.assign({}, e)),
    };
    return this;
  },

  /**
   * Align the overlay layer to the letterboxed / pillarboxed photo content
   * so % hotspot coords match the vehicle in the image, not the stage chrome.
   */
  syncPhotoBounds(stageEl, photoEl, layerEl) {
    if (!stageEl || !photoEl || !layerEl) return;
    const apply = () => {
      const sw = stageEl.clientWidth;
      const sh = stageEl.clientHeight;
      const nw = photoEl.naturalWidth || 0;
      const nh = photoEl.naturalHeight || 0;
      if (!sw || !sh || !nw || !nh) {
        layerEl.style.left = "0";
        layerEl.style.top = "0";
        layerEl.style.width = "100%";
        layerEl.style.height = "100%";
        return;
      }
      const scale = Math.min(sw / nw, sh / nh);
      const rw = nw * scale;
      const rh = nh * scale;
      const left = (sw - rw) / 2;
      const top = (sh - rh) / 2;
      layerEl.style.left = `${left}px`;
      layerEl.style.top = `${top}px`;
      layerEl.style.width = `${rw}px`;
      layerEl.style.height = `${rh}px`;
      layerEl.style.right = "auto";
      layerEl.style.bottom = "auto";
    };
    apply();
    if (!photoEl.complete || !photoEl.naturalWidth) {
      photoEl.addEventListener("load", apply, { once: true });
    }
  },
};
