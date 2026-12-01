/** Web Audio horn / siren synthesizer — driven by OpenFlash horn preview. */
(function () {
  class HornAudio {
    constructor() {
      this.ctx = null;
      this.osc = null;
      this.gain = null;
      this.enabled = true;
      this._lastFreq = 0;
    }

    async ensure() {
      if (!this.ctx) {
        const AC = window.AudioContext || window.webkitAudioContext;
        if (!AC) return false;
        this.ctx = new AC();
        this.osc = this.ctx.createOscillator();
        this.gain = this.ctx.createGain();
        this.osc.type = "sawtooth";
        this.gain.gain.value = 0;
        this.osc.connect(this.gain);
        this.gain.connect(this.ctx.destination);
        this.osc.start();
      }
      if (this.ctx.state === "suspended") {
        try { await this.ctx.resume(); } catch { /* user gesture needed */ }
      }
      return true;
    }

    setEnabled(on) {
      this.enabled = !!on;
      if (!on) this.silence();
    }

    silence() {
      if (!this.gain || !this.ctx) return;
      const t = this.ctx.currentTime;
      this.gain.gain.cancelScheduledValues(t);
      this.gain.gain.setTargetAtTime(0, t, 0.02);
    }

    /**
     * @param {{ level?: number, frequency_hz?: number, muted?: boolean, playing?: boolean }} preview
     */
    update(preview) {
      if (!preview || !this.enabled || preview.muted) {
        this.silence();
        return;
      }
      if (!this.ctx) return; // wait until user gesture called ensure()
      const level = Math.max(0, Math.min(1, Number(preview.level) || 0));
      const freq = Math.max(40, Math.min(4000, Number(preview.frequency_hz) || 0));
      const t = this.ctx.currentTime;
      if (level <= 0.01 || freq <= 0) {
        this.gain.gain.setTargetAtTime(0, t, 0.03);
        return;
      }
      if (Math.abs(freq - this._lastFreq) > 0.5) {
        this.osc.frequency.setTargetAtTime(freq, t, 0.015);
        this._lastFreq = freq;
      }
      // Keep modest volume — sirens get harsh quickly
      const vol = 0.045 + level * 0.09;
      this.gain.gain.setTargetAtTime(vol, t, 0.02);
    }
  }

  window.OpenFlashHornAudio = new HornAudio();
})();
