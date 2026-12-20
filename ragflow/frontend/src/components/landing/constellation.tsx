"use client";

import { useEffect, useRef } from "react";

/**
 * A field of drifting points joined by faint lines, pulled gently toward the pointer:
 * documents becoming one connected index. Plain 2D canvas (no WebGL), paused when the
 * page is hidden or scrolled away, and a still picture for people who prefer less motion.
 */
export function Constellation({ className }: { className?: string }) {
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const element = canvas.current;
    const context = element?.getContext("2d");
    if (!element || !context) return;
    const ctx = context;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    let width = 0;
    let height = 0;
    let visible = true;
    let frame = 0;
    const pointer = { x: -999, y: -999 };
    type Dot = { x: number; y: number; vx: number; vy: number };
    let dots: Dot[] = [];

    const color = () => {
      const style = getComputedStyle(element);
      return style.getPropertyValue("--primary").trim() || "#8b8cf8";
    };

    function resize() {
      const box = element!.getBoundingClientRect();
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      width = box.width;
      height = box.height;
      element!.width = Math.floor(width * ratio);
      element!.height = Math.floor(height * ratio);
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      const count = Math.round(Math.min(70, Math.max(24, (width * height) / 16000)));
      dots = Array.from({ length: count }, () => ({
        x: Math.random() * width,
        y: Math.random() * height,
        vx: (Math.random() - 0.5) * 0.25,
        vy: (Math.random() - 0.5) * 0.25,
      }));
    }

    function draw(move: boolean) {
      ctx.clearRect(0, 0, width, height);
      const tint = color();
      ctx.fillStyle = tint;
      ctx.strokeStyle = tint;
      for (const dot of dots) {
        if (move) {
          dot.x += dot.vx;
          dot.y += dot.vy;
          if (dot.x < 0 || dot.x > width) dot.vx *= -1;
          if (dot.y < 0 || dot.y > height) dot.vy *= -1;
          const dx = pointer.x - dot.x;
          const dy = pointer.y - dot.y;
          const near = dx * dx + dy * dy;
          if (near < 22000) {
            dot.x += dx * 0.004;
            dot.y += dy * 0.004;
          }
        }
        ctx.globalAlpha = 0.7;
        ctx.beginPath();
        ctx.arc(dot.x, dot.y, 1.6, 0, Math.PI * 2);
        ctx.fill();
      }
      for (let i = 0; i < dots.length; i++) {
        for (let j = i + 1; j < dots.length; j++) {
          const dx = dots[i].x - dots[j].x;
          const dy = dots[i].y - dots[j].y;
          const gap = dx * dx + dy * dy;
          if (gap < 11000) {
            ctx.globalAlpha = (1 - gap / 11000) * 0.35;
            ctx.beginPath();
            ctx.moveTo(dots[i].x, dots[i].y);
            ctx.lineTo(dots[j].x, dots[j].y);
            ctx.stroke();
          }
        }
      }
      ctx.globalAlpha = 1;
    }

    function loop() {
      draw(true);
      frame = requestAnimationFrame(loop);
    }
    const run = () => {
      cancelAnimationFrame(frame);
      if (!still && visible && !document.hidden) frame = requestAnimationFrame(loop);
    };

    resize();
    draw(false);
    const observer = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      run();
    });
    observer.observe(element);
    const onMove = (event: PointerEvent) => {
      const box = element.getBoundingClientRect();
      pointer.x = event.clientX - box.left;
      pointer.y = event.clientY - box.top;
    };
    const resizeAndDraw = () => {
      resize();
      draw(false);
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("resize", resizeAndDraw);
    document.addEventListener("visibilitychange", run);
    run();
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("resize", resizeAndDraw);
      document.removeEventListener("visibilitychange", run);
    };
  }, []);

  return <canvas ref={canvas} aria-hidden className={className} />;
}
