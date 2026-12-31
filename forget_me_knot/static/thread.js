// Real yarn, one strand per guest, drawn with plain WebGL2.
// knot.bin holds a square knot tightened by a physics simulation (demo/knot/sim.py); the ends are
// strings that carry each voice, as in a tin-can telephone.
const Thread = (() => {
  const POINTS = 720, SIDES = 30, WAVE = 200;
  const lin = hex => [1, 3, 5].map(i => (parseInt(hex.slice(i, i + 2), 16) / 255) ** 2.2);
  const mix = (a, b, t) => a + (b - a) * t;
  const smooth = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
  let baked;
  const version = new URL(document.currentScript.src).search;
  const knot = () => baked ||= fetch("/static/knot.bin" + version).then(r => r.arrayBuffer()).then(b => {
    const v = new Int16Array(b), [frames, a, c] = v;
    return { frames, a, b: c, data: v.subarray(4) };
  });

  const YARN = `
  uniform sampler2D curve; uniform mat4 view; uniform float swell;
  in vec2 uv; flat out int row; out float angle; out float along; out vec3 world; out vec3 nrm; out vec3 bin; out vec3 tan_;
  uniform int strand;
  float lobe(float a, float s) { return pow(abs(sin(a * 1.5 + s * 1.12)), .72); }
  void main() {
    ivec2 at = ivec2(int(uv.x), strand * 2);
    vec4 p = texelFetch(curve, at, 0), n = texelFetch(curve, at + ivec2(0, 1), 0);
    vec3 q = texelFetch(curve, ivec2(min(at.x + 1, ${POINTS - 1}), at.y), 0).xyz, o = texelFetch(curve, ivec2(max(at.x - 1, 0), at.y), 0).xyz;
    vec3 t = normalize(q - o), side = cross(t, n.xyz);
    angle = uv.y; along = p.w; row = strand; tan_ = t;
    nrm = cos(angle) * n.xyz + sin(angle) * side; bin = cross(t, nrm);
    world = p.xyz + nrm * (.80 + .24 * lobe(angle, along)) * swell;
    gl_Position = view * vec4(world, 1.);
  }`;
  const COMMON = `
  float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
  float value(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + 1.), f.x), f.y); }
  uniform highp sampler2DShadow shade; uniform mat4 lamp; uniform vec3 sun; uniform vec3 cloth;
  float lit(vec3 w, float wide, float bias) {
    vec3 p = (lamp * vec4(w, 1.)).xyz * .5 + .5; float turn = hash(gl_FragCoord.xy) * 6.283, sum = 0.;
    for (int i = 0; i < 14; i++) { float r = sqrt((float(i) + .5) / 14.) * wide, a = float(i) * 2.39996 + turn;
      sum += texture(shade, vec3(p.xy + vec2(cos(a), sin(a)) * r, p.z - bias)); }
    return sum / 14.;
  }
  vec3 finish(vec3 c) { return pow(clamp(c, 0., 1.), vec3(1. / 2.2)); }`;
  const YARN_FS = `
  in float angle; in float along; in vec3 world; in vec3 nrm; in vec3 bin; in vec3 tan_; flat in int row;
  uniform vec3 tint; uniform vec3 eye; uniform float glow; uniform float shell; out vec4 color;
  ${COMMON}
  void main() {
    vec3 v = normalize(eye - world);
    if (shell > 0.) {                      // loose fibres around the edge
      float hair = value(vec2(angle * 9. + along * 5., along * 1.7 - angle * 2.)) * value(vec2(angle * 23. - along * 9., along * 6.));
      float rim = 1. - abs(dot(normalize(nrm), v));
      float a = smoothstep(.42, .62, hair) * smoothstep(.35, .95, rim) * .55;
      if (a < .02) discard;
      color = vec4(finish(tint * mix(.55, 1.05, lit(world, .004, .003))), a); return;
    }
    float f = angle * 1.5 + along * 1.12, w = abs(sin(f)), ply = pow(w, .72);
    float slope = .24 * .72 * pow(max(w, .05), -.28) * cos(f) * sign(sin(f));
    float fib = value(vec2(angle * 11. + along * 6.5, along * 1.3 - angle * 3.)), fib2 = value(vec2(angle * 31. + along * 17., along * 3.));
    float e = .02, fd = value(vec2((angle + e) * 11. + along * 6.5, along * 1.3 - (angle + e) * 3.)) - fib;
    vec3 n = normalize(nrm - bin * (slope * 1.5 + fd * 2.6) - tan_ * slope * 1.12);
    float sh = lit(world + nrm * .05, .0035, .0022);
    float d = clamp(dot(n, sun) * .82 + .18, 0., 1.) * sh;
    float groove = mix(.38, 1., smoothstep(.05, .75, ply)), fr = pow(1. - max(dot(n, v), 0.), 3.);
    vec3 base = tint * (.86 + .20 * fib + .10 * fib2);
    vec3 up = mix(cloth * .55 + tint * .12, vec3(.62, .66, .74), n.z * .5 + .5);
    vec3 c = base * (d * 1.12 + up * .62 * groove) + tint * fr * .28 * (.4 + .6 * sh);
    c += vec3(1., .96, .9) * pow(max(dot(n, normalize(sun + v)), 0.), 22.) * .09 * sh;
    color = vec4(finish(c * mix(.80, 1.12, glow)), 1.);
  }`;
  const CLOTH_VS = `in vec2 uv; uniform mat4 view; uniform float floor_; out vec3 world;
  void main() { world = vec3(uv * 260., floor_); gl_Position = view * vec4(world, 1.); }`;
  const CLOTH_FS = `
  in vec3 world; uniform vec3 eye; uniform float bare; out vec4 color;
  ${COMMON}
  void main() {
    if (bare > 0.) { color = vec4(0., 0., 0., (1. - lit(world, .010, .0012)) * .46); return; }   // only the shadow
    vec2 p = world.xy / .42, cell = floor(p), q = fract(p); float over = mod(cell.x + cell.y, 2.);
    float fade = 1. - smoothstep(.25, .75, max(fwidth(p.x), fwidth(p.y)));
    vec2 bend = over > .5 ? vec2(cos(3.1416 * q.x), .35 * cos(3.1416 * q.y)) : vec2(.35 * cos(3.1416 * q.x), cos(3.1416 * q.y));
    float gap = over > .5 ? sin(3.1416 * q.x) : sin(3.1416 * q.y), yarnTone = hash(over > .5 ? vec2(cell.x, 3.) : vec2(7., cell.y));
    vec2 s = world.xy * .035; float h = value(s), e = .05;
    vec2 fold = vec2(value(s + vec2(e, 0)) - h, value(s + vec2(0, e)) - h) / e;
    vec3 n = normalize(vec3(-bend * .55 * fade * -1. - fold * .16, 1.));
    float sh = lit(world, .010, .0012), d = max(dot(n, sun), 0.) * mix(.30, 1., sh);
    float tone = mix(1., (.80 + .20 * gap) * (.93 + .14 * yarnTone), fade);
    float pool = 1.08 - .34 * smoothstep(10., 95., length(world.xy - vec2(-12., 14.)));
    color = vec4(finish(cloth * tone * (d * 1.16 + .30) * pool), 1.);
  }`;

  function mul(a, b) { const o = new Float32Array(16); for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) o[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k]; return o; }
  function look(eye, at) {
    const f = unit([at[0] - eye[0], at[1] - eye[1], at[2] - eye[2]]), s = unit(cross(f, [0, 1, 0])), u = cross(s, f);
    return new Float32Array([s[0], u[0], -f[0], 0, s[1], u[1], -f[1], 0, s[2], u[2], -f[2], 0, -dot(s, eye), -dot(u, eye), dot(f, eye), 1]);
  }
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const unit = a => { const l = Math.hypot(...a) || 1; return a.map(v => v / l); };

  // Loose strands: no knot, just crossing the cloth under the others.
  const LOOSE = {
    C: t => [mix(-86, 92, t), 24 - 46 * smooth(.265, .94, t) + 3.5 * Math.sin(t * 15), -3.1],
    D: t => [mix(-34, 96, t), -40 + 33 * smooth(0, .62, t) + 2.5 * Math.sin(t * 13), -3.2],
    E: t => [mix(-86, 92, t), -4 + 9 * Math.sin(t * 7.5 + 1.2), -3.1],
    H: t => [mix(-12, 60, t), -31 + 35 * smooth(0, .8, t) + 1.6 * Math.sin(t * 11), -3.3],     // when E would cross the title
    // Tall screens: over and under the knot, away from the menu and the words.
    F: t => [mix(-60, 60, t), 11 - 3 * t + 1.5 * Math.sin(t * 17), -3.1],
    G: t => [mix(-60, 60, t), -13 + 3.5 * t + 1.5 * Math.sin(t * 15 + 2), -3.2],
    I: t => [mix(-60, 60, t), -8 + .5 * Math.sin(t * 17 + 1), -3.3],
    solo: t => [mix(-90, 90, t), 1.4 * Math.sin(t * 11 + .6), -2.6],
  };

  class Scene {
    constructor(canvas, { strands, cloth, view, intro = true, bare = false }) {
      this.canvas = canvas; this.view = view; this.bare = bare; this.still = matchMedia("(prefers-reduced-motion: reduce)").matches;
      this.cloth = lin(cloth); this.clothTo = this.cloth.slice();
      this.strands = strands.map(s => ({ ...s, tint: lin(s.color), u: new Float32Array(WAVE), v: new Float32Array(WAVE), glow: .5, phase: 0 }));
      this.speaking = -1; this.level = () => 0; this.labels = []; this.tie = intro && !this.still ? 0 : 1;
      this.pointer = null; this.scale = Math.min(devicePixelRatio || 1, 2); this.slow = 0;
    }
    async start() {
      const gl = this.gl = this.canvas.getContext("webgl2", { antialias: true, alpha: this.bare, powerPreference: "high-performance" });
      if (!gl) throw new Error("no webgl2");
      this.bake = await knot();
      this.yarn = this.program(YARN, YARN_FS); this.floor = this.program(CLOTH_VS, CLOTH_FS);
      this.depth = this.program(YARN, "out vec4 c; void main() { c = vec4(1); }");
      const grid = new Float32Array(POINTS * (SIDES + 1) * 2), index = new Uint32Array((POINTS - 1) * SIDES * 6);
      for (let i = 0, k = 0; i < POINTS; i++) for (let j = 0; j <= SIDES; j++) { grid[k++] = i; grid[k++] = j / SIDES * Math.PI * 2; }
      for (let i = 0, k = 0; i < POINTS - 1; i++) for (let j = 0; j < SIDES; j++) {
        const a = i * (SIDES + 1) + j, b = a + SIDES + 1; index.set([a, b, a + 1, a + 1, b, b + 1], k); k += 6;
      }
      this.count = index.length;
      this.tube = this.mesh(grid, index); this.quad = this.mesh(new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), new Uint32Array([0, 1, 2, 2, 1, 3]));
      this.curve = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, this.curve);
      gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA32F, POINTS, this.strands.length * 2);
      for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.NEAREST);
      this.points = new Float32Array(POINTS * 8 * this.strands.length);
      this.map = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, this.map); this.size = 2048;
      gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT24, this.size, this.size);
      for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.LINEAR);
      for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE);
      this.frame = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, this.frame);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, this.map, 0); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.enable(gl.DEPTH_TEST);
      addEventListener("resize", this.onsize = () => { this.resize(); this.still && this.draw(0); });
      this.canvas.addEventListener("webglcontextlost", e => { e.preventDefault(); this.stop(); });
      this.track = e => { this.pointer = [e.clientX, e.clientY, e.movementX || 0, e.movementY || 0]; };
      if (!this.still) addEventListener("pointermove", this.track, { passive: true });
      this.resize(); this.draw(0);
      this.seen = new IntersectionObserver(([e]) => { this.visible = e.isIntersecting; this.visible && this.run(); });
      this.seen.observe(this.canvas);
      return this;
    }
    stop() { this.dead = true; cancelAnimationFrame(this.raf); this.seen?.disconnect(); removeEventListener("resize", this.onsize); removeEventListener("pointermove", this.track); }
    program(vs, fs) {
      const gl = this.gl, p = gl.createProgram(), head = "#version 300 es\nprecision highp float; precision highp int; precision highp sampler2D;\n";
      for (const [kind, text] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
        const s = gl.createShader(kind); gl.shaderSource(s, head + text); gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
        gl.attachShader(p, s);
      }
      gl.bindAttribLocation(p, 0, "uv"); gl.linkProgram(p);
      if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
      const at = {};
      for (let i = 0, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i < n; i++) { const { name } = gl.getActiveUniform(p, i); at[name] = gl.getUniformLocation(p, name); }
      return { p, at };
    }
    mesh(points, index) {
      const gl = this.gl, vao = gl.createVertexArray(); gl.bindVertexArray(vao);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, points, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, index, gl.STATIC_DRAW);
      return vao;
    }
    resize() {
      const { clientWidth: w, clientHeight: h } = this.canvas; if (!w || !h) return;
      this.canvas.width = Math.round(w * this.scale); this.canvas.height = Math.round(h * this.scale);
      const { span, x, y } = this.view(w, h), aspect = w / h, fov = 0.42, far = span / 2 / Math.tan(fov / 2);
      const at = [-x * span * aspect, -y * span, 0]; this.eye = [at[0], at[1] - far * .20, far * .98];
      const t = 1 / Math.tan(fov / 2), near = far * .4, end = far * 2.2;
      const lens = new Float32Array([t / aspect, 0, 0, 0, 0, t, 0, 0, 0, 0, (end + near) / (near - end), -1, 0, 0, 2 * end * near / (near - end), 0]);
      this.camera = mul(lens, look(this.eye, at)); this.at = at;
      this.sun = unit([-.52, .60, .72]); const r = Math.max(span * .72, span * aspect * .60);
      const box = new Float32Array([1 / r, 0, 0, 0, 0, 1 / r, 0, 0, 0, 0, -1 / 90, 0, 0, 0, 0, 1]);
      this.lamp = mul(box, look(this.sun.map((v, i) => at[i] + v * 60), at)); this.half = span * aspect / 2;
    }
    // Where a baked node sits at this moment of the tying.
    node(first, i, tie, out) {
      const { frames, a, b, data } = this.bake, f = tie * (frames - 1), k = Math.min(frames - 2, Math.floor(f)), t = f - k, n = a + b;
      for (let c = 0; c < 3; c++) out[c] = mix(data[((k * n) + first + i) * 3 + c], data[(((k + 1) * n) + first + i) * 3 + c], t) / 256;
    }
    shape(s, index, time) {
      const pts = this.points, base = index * POINTS * 8, raw = this.raw ||= new Float32Array(POINTS * 3), p = [0, 0, 0], q = [0, 0, 0];
      const tied = s.path === "A" || s.path === "B", n = tied ? this.bake[s.path === "A" ? "a" : "b"] : 0, first = s.path === "B" ? this.bake.a : 0, extra = 50;
      const ease = this.pull || this.tie === 1 ? this.tie : 1 - Math.pow(1 - this.tie, 3);
      for (let i = 0; i < POINTS; i++) {
        const t = i / (POINTS - 1); let x, y, z, free = 1;
        if (tied) {
          let g = t * (n - 1 + extra * 2) - extra, over = 0;
          if (g < 0) { over = -g; g = 0; } else if (g > n - 1) { over = g - n + 1; g = n - 1; }
          const k = Math.min(n - 2, Math.floor(g)), f = g - k;
          this.node(first, k, ease, p); this.node(first, k + 1, ease, q);
          x = mix(p[0], q[0], f); y = mix(p[1], q[1], f); z = mix(p[2], q[2], f);
          x += (s.path === "A" ? -1 : 1) * over * .9;
          const d = Math.max(0, Math.abs(x) - 9), up = t < .5 ? 1 : -1;
          y += up * (s.path === "A" ? (up > 0 ? .0075 : .0009) : (up > 0 ? .0045 : .0085)) * d * d + Math.sin(d * .11 + up + first) * Math.min(1, d / 14) * 1.3;
          z = mix(z, -3.0, smooth(8, 30, d)); free = smooth(4, 16, d);
        } else {
          [x, y, z] = LOOSE[s.path](t);
          free = s.path === "solo" ? smooth(0, .12, t) * smooth(0, .12, 1 - t) : .8;
        }
        const wave = t * (WAVE - 1), w = Math.min(WAVE - 2, Math.floor(wave));
        const lift = mix(s.u[w], s.u[w + 1], wave - w) * free;
        const calm = this.still ? 0 : Math.sin(time * .5 + t * 9 + index * 2) * .22 * free;
        raw[i * 3] = x; raw[i * 3 + 1] = y + lift + calm; raw[i * 3 + 2] = z + Math.abs(lift) * .5;
      }
      let nx = 0, ny = 0, nz = 1, length = 0;
      for (let i = 0; i < POINTS; i++) {
        const a = Math.max(0, i - 1) * 3, b = Math.min(POINTS - 1, i + 1) * 3, o = i * 3;
        let tx = raw[b] - raw[a], ty = raw[b + 1] - raw[a + 1], tz = raw[b + 2] - raw[a + 2]; const l = Math.hypot(tx, ty, tz) || 1; tx /= l; ty /= l; tz /= l;
        const d = nx * tx + ny * ty + nz * tz; nx -= d * tx; ny -= d * ty; nz -= d * tz; const m = Math.hypot(nx, ny, nz) || 1; nx /= m; ny /= m; nz /= m;
        if (i) length += Math.hypot(raw[o] - raw[o - 3], raw[o + 1] - raw[o - 2], raw[o + 2] - raw[o - 1]);
        const at = base + i * 4, bt = at + POINTS * 4;
        pts[at] = raw[o]; pts[at + 1] = raw[o + 1]; pts[at + 2] = raw[o + 2]; pts[at + 3] = length;
        pts[bt] = nx; pts[bt + 1] = ny; pts[bt + 2] = nz; pts[bt + 3] = 0;
      }
    }
    pluck() {
      const c = this.pointer; this.pointer = null; if (!c) return;
      const box = this.canvas.getBoundingClientRect(), px = c[0] - box.left, py = c[1] - box.top;
      if (px < 0 || py < 0 || px > box.width || py > box.height) return;
      const unitPx = box.height / this.view(box.width, box.height).span, x = this.at[0] + (px - box.width / 2) / unitPx, y = this.at[1] - (py - box.height / 2) / unitPx;
      const push = Math.max(-1, Math.min(1, -c[3] / unitPx));
      this.strands.forEach((s, index) => {
        let best = 9, at = 0;
        for (let i = 0; i < POINTS; i += 4) { const o = (index * POINTS * 2 + i) * 4, d = Math.hypot(this.points[o] - x, this.points[o + 1] - y); if (d < best) { best = d; at = i; } }
        if (best < 2.4) { const w = at / POINTS * WAVE; for (let k = -7; k <= 7; k++) { const j = Math.round(w) + k; if (j > 1 && j < WAVE - 2) s.u[j] = Math.max(-3, Math.min(3, s.u[j] + push * Math.exp(-k * k / 14) * .8)); } }
      });
    }
    hum(dt) {
      const level = this.level(), steps = Math.max(1, Math.ceil(dt / .005)), h = dt / steps;
      this.strands.forEach((s, i) => {
        const on = this.speaking === i; s.glow += ((this.speaking < 0 ? .72 : on ? 1 : .25) - s.glow) * Math.min(1, dt * 6);
        for (let k = 0; k < steps; k++) {
          s.phase += h * (30 + level * 14);
          for (let j = 1; j < WAVE - 1; j++) s.v[j] += ((s.u[j - 1] + s.u[j + 1] - 2 * s.u[j]) * 11000 - s.v[j] * 2.6 - s.u[j] * 14) * h;
          for (let j = 1; j < WAVE - 1; j++) s.u[j] += s.v[j] * h;
          // The voice enters at the far end and the string carries it to the knot.
          s.u[0] = on ? Math.sin(s.phase) * level * 2.6 : 0; s.u[WAVE - 1] = on && s.path === "solo" ? Math.sin(s.phase) * level * 2.6 : 0;
        }
      });
    }
    draw(time) {
      const gl = this.gl;
      this.strands.forEach((s, i) => this.shape(s, i, time));
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, this.curve);
      gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, POINTS, this.strands.length * 2, gl.RGBA, gl.FLOAT, this.points);
      const yarn = ({ p, at }, view, swell) => {
        gl.useProgram(p); gl.uniform1i(at.curve, 0); gl.uniformMatrix4fv(at.view, false, view); gl.uniform1f(at.swell, swell); gl.bindVertexArray(this.tube);
      };
      const strands = ({ at }) => this.strands.forEach((s, i) => { gl.uniform1i(at.strand, i); at.tint && gl.uniform3fv(at.tint, s.tint); at.glow && gl.uniform1f(at.glow, s.glow); gl.drawElements(gl.TRIANGLES, this.count, gl.UNSIGNED_INT, 0); });
      gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, null);
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.frame); gl.viewport(0, 0, this.size, this.size); gl.clear(gl.DEPTH_BUFFER_BIT);
      yarn(this.depth, this.lamp, 1); strands(this.depth);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, this.canvas.width, this.canvas.height); gl.clear(gl.DEPTH_BUFFER_BIT | gl.COLOR_BUFFER_BIT);
      gl.bindTexture(gl.TEXTURE_2D, this.map);
      const light = ({ at }) => { gl.uniform1i(at.shade, 1); gl.uniformMatrix4fv(at.lamp, false, this.lamp); gl.uniform3fv(at.sun, this.sun); gl.uniform3fv(at.cloth, this.cloth); at.eye && gl.uniform3fv(at.eye, this.eye); };
      gl.useProgram(this.floor.p); light(this.floor); gl.uniformMatrix4fv(this.floor.at.view, false, this.camera); gl.uniform1f(this.floor.at.floor_, -4.3); gl.uniform1f(this.floor.at.bare, this.bare ? 1 : 0);
      gl.bindVertexArray(this.quad); gl.drawElements(gl.TRIANGLES, 6, gl.UNSIGNED_INT, 0);
      yarn(this.yarn, this.camera, 1); light(this.yarn); gl.uniform1f(this.yarn.at.shell, 0); strands(this.yarn);
      gl.enable(gl.BLEND); gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false);
      gl.uniform1f(this.yarn.at.swell, 1.13); gl.uniform1f(this.yarn.at.shell, 1); strands(this.yarn);
      gl.depthMask(true); gl.disable(gl.BLEND);
      this.place();
    }
    // Names ride on their own strand.
    place() {
      const w = this.canvas.clientWidth, h = this.canvas.clientHeight, m = this.camera;
      this.labels.forEach(({ node, strand, at, left }) => {
        const want = at(w), off = strand * POINTS * 2 * 4; let best = 1e9, x = 0, y = 0;
        for (let i = 0; i < POINTS; i += 2) {
          const o = off + i * 4, a = this.points[o], b = this.points[o + 1], c = this.points[o + 2], d = m[3] * a + m[7] * b + m[11] * c + m[15];
          const sx = ((m[0] * a + m[4] * b + m[8] * c + m[12]) / d * .5 + .5) * w, sy = (.5 - (m[1] * a + m[5] * b + m[9] * c + m[13]) / d * .5) * h;
          const miss = Math.hypot(sx - want[0], (sy - want[1]) * .35); if (miss < best) { best = miss; x = sx; y = sy; }
        }
        x = Math.max(8, Math.min(left ? x - node.offsetWidth : x, w - node.offsetWidth - 12));
        const top = y + node.offsetTop, right = x + node.offsetWidth, taken = (this.labels.taken || []).some(r => x < r.right + 8 && right > r.left - 8 && top < r.bottom + 4 && top + 24 > r.top - 4);
        node.style.visibility = top < 6 || top + 34 > h || taken ? "hidden" : "";
        node.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
      });
    }
    run() {
      if (this.still || this.dead) return;
      cancelAnimationFrame(this.raf); let last = performance.now();
      const tick = now => {
        if (!this.visible || this.dead) return;
        const dt = Math.min(.05, (now - last) / 1000); last = now;
        if (this.pull) this.tie += (this.pull() - this.tie) * Math.min(1, dt * 7); else if (this.tie < 1) this.tie = Math.min(1, this.tie + dt / 2.6);
        for (let i = 0; i < 3; i++) this.cloth[i] += (this.clothTo[i] - this.cloth[i]) * Math.min(1, dt * 3);
        this.pluck(); this.hum(dt); this.draw(now / 1000);
        this.slow = this.slow * .95 + dt * 50;                      // running mean of the frame, in ms
        if (this.slow > 27 && this.scale > 1 && now > 4000) { this.scale = 1; this.slow = 0; this.resize(); }
        this.raf = requestAnimationFrame(tick);
      };
      this.raf = requestAnimationFrame(tick);
    }
    dye(hex) { this.clothTo = lin(hex); if (this.still) { this.cloth = this.clothTo; this.gl && this.draw(0); } }
  }
  return { Scene };
})();
