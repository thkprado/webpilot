// Page script: DOM mutation counting, quiet time, and presence checks that the service worker polls.

import { w, deepFirst, isVisible } from "./dom";

const PAUSE_MS = 500; // the DOM is quiet once it has gone this long without a mutation

/** Starts counting DOM mutations (once per document) and restarts the quiet timer. Returns the count so far. */
export function arm() {
  if (!w.__wpObserver) {
    w.__wpMutCount = 0;
    w.__wpMutAt = -Infinity; // the last mutation itself: __wpLastMut is also reset by every arm()
    w.__wpChurnFrom = 0; // when the current run of mutations, with no pause in it, began
    w.__wpObserver = new MutationObserver((records) => {
      const real = records.filter((r) => r.attributeName !== "data-wp-ref" && r.attributeName !== "data-wp-frame" &&
        r.attributeName !== "data-wp-upload").length;
      if (!real) return;
      const now = performance.now();
      if (now - w.__wpMutAt >= PAUSE_MS) w.__wpChurnFrom = now;
      w.__wpMutAt = now;
      w.__wpMutCount += real;
      w.__wpLastMut = now;
    });
    w.__wpObserver.observe(document, { subtree: true, childList: true, attributes: true, characterData: true });
  }
  w.__wpLastMut = performance.now();
  return { count: w.__wpMutCount as number };
}

/**
 * How long the DOM has been quiet, and how many mutations happened in this document so far. `churnMs` is for
 * how long it has been changing without a pause (0 when it is quiet now), and `doc` tells this document from
 * the next one in the same tab.
 */
export function idle() {
  if (!w.__wpObserver) arm();
  const busy = Array.from(document.querySelectorAll('[aria-busy="true"]')).some(isVisible);
  const now = performance.now();
  const churnMs = now - w.__wpMutAt < PAUSE_MS ? Math.round(now - w.__wpChurnFrom) : 0;
  return {
    sinceMs: Math.round(now - w.__wpLastMut), count: w.__wpMutCount as number, busy, url: location.href,
    churnMs, doc: performance.timeOrigin,
  };
}

export function check(selector: string | null, text: string | null): boolean {
  if (selector) {
    const el = deepFirst(selector);
    if (!el || !isVisible(el)) return false;
  }
  if (text && !(document.body?.innerText || "").includes(text)) return false;
  return true;
}

export const visibility = () => document.visibilityState;
