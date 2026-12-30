// Every browser records in its own format; the server only wants 24 kHz mono WAV.
const RATE = 24000;

// Browsers inside other apps can leave a promise hanging for ever. Nothing here waits without a limit.
function within(work, seconds, code = "slow") {
  let timer;
  const late = new Promise((_, no) => { timer = setTimeout(() => no({ code }), seconds * 1000); });
  return Promise.race([work, late]).finally(() => clearTimeout(timer));
}

async function toWav(blob) {
  const context = new (window.AudioContext || window.webkitAudioContext)();
  let decoded;
  try { decoded = await context.decodeAudioData(await blob.arrayBuffer()); }
  finally { context.close(); }
  const offline = new OfflineAudioContext(1, Math.max(1, Math.ceil(decoded.duration * RATE)), RATE);
  const source = offline.createBufferSource();
  source.buffer = decoded;
  source.connect(offline.destination);
  source.start();
  const samples = (await offline.startRendering()).getChannelData(0);
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const text = (at, s) => [...s].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF"); view.setUint32(4, 36 + samples.length * 2, true); text(8, "WAVEfmt ");
  view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
  view.setUint32(24, RATE, true); view.setUint32(28, RATE * 2, true);
  view.setUint16(32, 2, true); view.setUint16(34, 16, true);
  text(36, "data"); view.setUint32(40, samples.length * 2, true);
  samples.forEach((v, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, v)) * 32767, true));
  return { wav: new Blob([view.buffer], { type: "audio/wav" }), seconds: decoded.duration };
}

// Redrawing the photo makes it small and drops the location hidden inside it.
async function toJpeg(file) {
  const image = await createImageBitmap(file, { imageOrientation: "from-image" });
  const scale = Math.min(1, 1600 / Math.max(image.width, image.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(image.width * scale);
  canvas.height = Math.round(image.height * scale);
  const pen = canvas.getContext("2d");
  pen.fillStyle = "#fff";
  pen.fillRect(0, 0, canvas.width, canvas.height);
  pen.drawImage(image, 0, 0, canvas.width, canvas.height);
  return new Promise((ok, no) => canvas.toBlob(b => b ? ok(b) : no(new Error("photo")), "image/jpeg", 0.85));
}

class Recorder {
  async start(onLevel) {
    const asked = navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    try { this.stream = await within(asked, 30, "mic"); }
    catch (error) { asked.then(s => s.getTracks().forEach(t => t.stop()), () => {}); throw error; }   // a late yes must not leave it open
    this.context = new (window.AudioContext || window.webkitAudioContext)();
    const meter = this.context.createAnalyser();
    meter.fftSize = 512;
    this.context.createMediaStreamSource(this.stream).connect(meter);
    const wave = new Uint8Array(meter.fftSize);
    const tick = () => {
      meter.getByteTimeDomainData(wave);
      onLevel(Math.min(1, Math.sqrt(wave.reduce((s, v) => s + (v - 128) ** 2, 0) / wave.length) / 40));
      this.frame = requestAnimationFrame(tick);
    };
    this.chunks = [];
    this.media = new MediaRecorder(this.stream);
    this.media.ondataavailable = e => this.chunks.push(e.data);
    this.media.start();
    tick();
  }
  stop() {
    return new Promise(done => {
      let timer;
      const end = () => {
        if (!timer) return;
        clearTimeout(timer); timer = 0; this.release(); done(new Blob(this.chunks, { type: this.media.mimeType }));
      };
      timer = setTimeout(end, 4000); this.media.onstop = end;
      try { this.media.stop(); } catch { end(); }       // it already stopped by itself: a phone call, for instance
    });
  }
  release() {
    cancelAnimationFrame(this.frame);
    this.stream.getTracks().forEach(t => t.stop());
    this.context.close();
  }
}
