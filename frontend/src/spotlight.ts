import { useEffect, type RefObject } from "react";

/**
 * A soft light that follows the pointer. The position goes into the CSS custom properties --mx and
 * --my of the element, at most once per animation frame, with no React state. When `enabled` is
 * false (reduced motion) nothing is registered and the stylesheet's static default applies.
 */
export function useSpotlight(ref: RefObject<HTMLElement | null>, enabled: boolean): void {
  useEffect(() => {
    const element = ref.current;
    if (!enabled || element === null) {
      return undefined;
    }
    let frame = 0;
    let x = 0;
    let y = 0;

    function flush(): void {
      frame = 0;
      element?.style.setProperty("--mx", `${x}px`);
      element?.style.setProperty("--my", `${y}px`);
    }

    function onMove(event: PointerEvent): void {
      x = event.clientX;
      y = event.clientY;
      if (frame === 0) {
        frame = window.requestAnimationFrame(flush);
      }
    }

    window.addEventListener("pointermove", onMove, { passive: true });
    return () => {
      window.removeEventListener("pointermove", onMove);
      if (frame !== 0) {
        window.cancelAnimationFrame(frame);
      }
      element.style.removeProperty("--mx");
      element.style.removeProperty("--my");
    };
  }, [ref, enabled]);
}
