"use client";
import { useEffect, useRef } from "react";

const whites = ["#ffffff", "#ffffff", "#ffffff"];
const random = Math.random;
const tau = 2 * Math.PI;

// Project a rotating cloud of points onto a transparent, non-interactive canvas.
export default function Particles({
  particleColors = whites,
  particleCount = 200,
  particleSpread = 10,
  speed = 0.1,
  particleBaseSize = 100,
  glow = 0.5,
  twinkle = 0.3,
  moveParticlesOnHover = true,
  particleHoverFactor = 1,
  sizeRandomness = 1,
  cameraDistance = 20,
  opacity = 1,
  disableRotation = false,
  clickBurst = true,
  intro = true,
  lightMode = false,
  paused = false,
}) {
  const ref = useRef(null);
  const pause = useRef(null);
  useEffect(() => { pause.current?.(paused); }, [paused]);
  useEffect(() => {
    const canvas = ref.current,
      host = canvas.closest("[data-particles],main"),
      ctx = canvas.getContext("2d");
    if (!ctx) return;
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    const stars = Array.from({ length: particleCount }, (_, i) => ({
      x: (random() * 2 - 1) * particleSpread,
      y: (random() * 2 - 1) * particleSpread,
      z: (random() * 2 - 1) * particleSpread,
      phase: random() * tau,
      radius:
        (particleBaseSize / 100) *
        (1.15 + sizeRandomness * (random() - 0.5) * 1.45),
      color: lightMode ? "#111111" : particleColors[i % particleColors.length],
    }));
    let w,
      h,
      t = 0,
      last = 0,
      frame = 0,
      dx = 0,
      dy = 0,
      mx = 0,
      my = 0;
    let sparks = [];
    let frozen = paused;
    function dot(x, y, r, alpha, color) {
      ctx.fillStyle = color;
      ctx.globalAlpha = alpha * opacity;
      ctx.beginPath();
      ctx.arc(x, y, r, 0, tau);
      ctx.fill();
    }
    function draw(now) {
      const dt = last ? Math.min(0.06, (now - last) / 1000) : 0;
      last = now;
      const still = motion.matches;
      if (!still) t += dt;
      const angle = disableRotation || still ? 0 : t * speed * 0.24;
      const sin = Math.sin(angle),
        cos = Math.cos(angle);
      dx = still ? 0 : dx + (mx - dx) * (1 - Math.exp(-5 * dt));
      dy = still ? 0 : dy + (my - dy) * (1 - Math.exp(-5 * dt));
      const fade = intro && !still ? Math.min(1, 0.4 + t) : 1;
      ctx.clearRect(0, 0, w, h);
      const scale = w < 600 ? 0.74 : 1;
      for (const p of stars) {
        const z = p.z * cos - p.x * sin;
        const depth = cameraDistance / (cameraDistance - z);
        const x = w / 2 + (((p.x * cos + p.z * sin) * w) / 20 + dx) * depth;
        const y = h / 2 + ((p.y * h) / 20 + dy) * depth;
        const r = p.radius * depth * scale;
        if (x < -10 || x > w + 10 || y < -10 || y > h + 10) continue;
        const a =
          Math.min(
            0.95,
            (lightMode ? 0.36 : 0.65) *
              depth *
              (1 - (twinkle * (1 + Math.sin(t * 1.3 + p.phase))) / 2),
          ) * fade;
        if (r > 1.1 && glow) {
          dot(x, y, r * 2.9, a * glow * 0.09, p.color);
          dot(x, y, r * 1.8, a * glow * 0.2, p.color);
        }
        dot(x, y, r, a, p.color);
      }
      sparks = sparks.filter((s) => t - s.start < 0.85);
      for (const s of sparks) {
        const age = (t - s.start) / 0.85,
          d = s.length * (1 - (1 - age) ** 3);
        dot(
          s.x + s.vx * d,
          s.y + s.vy * d,
          1.8 - age,
          0.8 * (1 - age),
          lightMode ? "#111" : "#fff",
        );
      }
    }
    function loop(now) {
      if (now - last >= 1000 / 32) draw(now);
      frame = requestAnimationFrame(loop);
    }
    function restart() {
      cancelAnimationFrame(frame);
      last = 0;
      sparks = [];
      if (document.hidden) return;
      draw(performance.now());
      if (!frozen && !motion.matches) frame = requestAnimationFrame(loop);
    }
    function resize() {
      const ratio = Math.min(devicePixelRatio, 2);
      w = host.clientWidth;
      h = host.clientHeight;
      canvas.width = w * ratio;
      canvas.height = h * ratio;
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      restart();
    }
    function move(e) {
      if (!moveParticlesOnHover || motion.matches || e.pointerType === "touch")
        return;
      const b = canvas.getBoundingClientRect();
      mx = ((e.clientX - b.left) / w - 0.5) * 36 * particleHoverFactor;
      my = ((e.clientY - b.top) / h - 0.5) * 36 * particleHoverFactor;
    }
    function leave() {
      mx = my = 0;
    }
    function burst(e) {
      if (
        !clickBurst ||
        motion.matches ||
        !e.detail ||
        e.target.closest(
          "button,input,textarea,select,article,header,#composer,dialog",
        )
      )
        return;
      const b = canvas.getBoundingClientRect();
      sparks = sparks.slice(-64);
      for (let i = 0; i < 20; i++) {
        const a = random() * tau;
        sparks.push({
          start: t,
          x: e.clientX - b.left,
          y: e.clientY - b.top,
          vx: Math.cos(a),
          vy: Math.sin(a),
          length: 25 + random() * 70,
        });
      }
    }
    pause.current = (value) => {
      frozen = value;
      if (frozen) cancelAnimationFrame(frame);
      else restart();
    };
    const observer = new ResizeObserver(resize);
    observer.observe(host);
    const events = new AbortController(),
      opts = { signal: events.signal };
    host.addEventListener("pointermove", move, opts);
    host.addEventListener("pointerleave", leave, opts);
    host.addEventListener("click", burst, opts);
    document.addEventListener("visibilitychange", restart, opts);
    motion.addEventListener("change", restart, opts);
    return () => {
      pause.current = null;
      events.abort();
      observer.disconnect();
      cancelAnimationFrame(frame);
    };
  }, [
    particleColors,
    particleCount,
    particleSpread,
    speed,
    particleBaseSize,
    glow,
    twinkle,
    moveParticlesOnHover,
    particleHoverFactor,
    sizeRandomness,
    cameraDistance,
    opacity,
    disableRotation,
    clickBurst,
    intro,
    lightMode,
  ]);
  return (
    <div className="particles-container" aria-hidden="true">
      <canvas className="particles-canvas" ref={ref} />
    </div>
  );
}
