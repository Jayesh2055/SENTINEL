"use client";
import { useLayoutEffect, useRef } from "react";

export default function SplitText({
  text,
  delay = 50,
  duration = 1.25,
  threshold = 0.1,
  rootMargin = "-100px",
  onLetterAnimationComplete,
}) {
  const heading = useRef(null);
  useLayoutEffect(() => {
    const node = heading.current;
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    if (motion.matches || !node.animate || !window.IntersectionObserver) return;
    const letters = [...node.querySelectorAll(".split-letter")];
    const animations = [];
    let active = true;
    node.classList.add("waiting");
    const observer = new IntersectionObserver(([entry]) => {
      if (!active || !entry.isIntersecting || entry.intersectionRatio < threshold) return;
      observer.disconnect();
      node.classList.remove("waiting");
      letters.forEach((letter, index) => {
        animations.push(letter.animate(
          [
            { opacity: 0, transform: "translateY(0.85em)" },
            { opacity: 1, transform: "translateY(0)" },
          ],
          {
            duration: duration * 1000,
            delay: index * delay,
            easing: "cubic-bezier(0.16, 1, 0.3, 1)",
            fill: "backwards",
          }
        ));
      });
      Promise.all(animations.map(a => a.finished)).then(() => {
        if (active) onLetterAnimationComplete?.();
      }, () => {});
    }, { threshold, rootMargin });
    observer.observe(node);
    function stop() {
      active = false;
      observer.disconnect();
      node.classList.remove("waiting");
      animations.forEach(a => a.cancel());
    }
    motion.addEventListener("change", stop);
    return () => {
      motion.removeEventListener("change", stop);
      stop();
    };
  }, [text, delay, duration, threshold, rootMargin, onLetterAnimationComplete]);

  return (
    <h1 className="split-heading" aria-label={text} ref={heading}>
      <span aria-hidden="true">
        {text.split(/(\s+)/).map((word, i) => /\s/.test(word) ? word : (
          <span className="split-word" key={i}>
            {Array.from(word, (letter, j) => (
              <span className="split-letter" key={j}><span>{letter}</span></span>
            ))}
          </span>
        ))}
      </span>
    </h1>
  );
}
