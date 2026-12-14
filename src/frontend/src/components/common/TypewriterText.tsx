import { useEffect, useState } from "react";

const prefersReducedMotion = () =>
  typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

/**
 * Types `lines` out one character at a time, then calls `onDone`.
 * The untyped rest of each line is kept invisible, so centred text never shifts while typing.
 * Screen readers get the full text at once; with reduced motion the text appears immediately.
 */
export default function TypewriterText({
  lines,
  speedMs = 55,
  startDelayMs = 300,
  onDone,
}: {
  lines: string[];
  speedMs?: number;
  startDelayMs?: number;
  onDone?: () => void;
}) {
  const total = lines.reduce((n, l) => n + l.length, 0);
  const [typed, setTyped] = useState(() => (prefersReducedMotion() ? total : 0));

  useEffect(() => {
    if (typed >= total) {
      onDone?.();
      return;
    }
    const id = window.setTimeout(() => setTyped((n) => n + 1), typed === 0 ? startDelayMs : speedMs);
    return () => window.clearTimeout(id);
  }, [typed, total, speedMs, startDelayMs, onDone]);

  // The caret sits on the line being typed and stays on the last line when done.
  let caretLine = lines.length - 1;
  for (let i = 0, end = 0; i < lines.length; i++) {
    end += lines[i].length;
    if (typed < end) {
      caretLine = i;
      break;
    }
  }

  let remaining = typed;
  return (
    <>
      <span className="sr-only">{lines.join(" ")}</span>
      <span aria-hidden="true">
        {lines.map((line, i) => {
          const shown = Math.max(0, Math.min(line.length, remaining));
          remaining -= line.length;
          return (
            <span key={i} className="block">
              {line.slice(0, shown)}
              {i === caretLine && <span className="typing-caret" />}
              <span className="invisible">{line.slice(shown)}</span>
            </span>
          );
        })}
      </span>
    </>
  );
}
