// Service worker: running page.js functions in a tab's frames, and telling a page blocked by a dialog.

import { sleep } from "./config";

/** How long a call waits for its document to finish loading before it runs on what has arrived (once per document). */
const LOADING_MS = 3000;

/**
 * Runs in the page (self-contained: executeScript sends its source). Async so that page functions may return a
 * Promise (executeScript awaits the one returned here).
 *
 * It is injected at once (injectImmediately) and waits here for what executeScript would otherwise wait for,
 * document_idle: the document parsed, then its load or 200 ms. A document whose content stops arriving never
 * gets there and held the call for good, so this waits for loadingMs at most, once per document.
 */
const callWp = async (n: string, a: any[], loadingMs: number) => {
  const g = globalThis as any;
  if (!g.__wpIdle && document.readyState !== "complete") {
    await new Promise<void>((done) => {
      const soon = () => setTimeout(done, 200);
      addEventListener("load", () => done(), { once: true });
      if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", soon, { once: true });
      else soon();
      setTimeout(done, loadingMs);
    });
  }
  g.__wpIdle = true;
  if (!document.body && document.readyState === "loading") {
    return { error: "the page has sent no content yet (it is still loading): try again in a moment, or goto it again" };
  }
  const wp = g.__wp;
  // Missing, or injected by an older build of the extension that lacks this function.
  if (!wp || typeof wp[n] !== "function") return { missing: true };
  try { return { value: await wp[n](...a) }; } catch (e: any) { return { error: String(e?.message ?? e) }; }
};

export const RESTRICTED = "could not run script in this tab: it shows a page no extension may script (chrome:// or edge:// " +
  "pages, the extension store, a PDF); goto a normal web page first";

/** Chrome's errors for pages an extension cannot script, with what to do instead. */
export function explain(e: any): Error {
  if (e instanceof PageBlocked) return e;
  const m = String(e?.message ?? e);
  if (/cannot access|cannot be scripted/i.test(m)) return new Error(`${RESTRICTED} (${m})`);
  if (/showing error page/i.test(m)) {
    return new Error(`the tab shows the browser's error page (site unreachable?); goto the URL again or another page (${m})`);
  }
  return e instanceof Error ? e : new Error(m);
}

/** A page whose main thread no longer runs scripts: almost always a dialog the shim did not answer. */
export class PageBlocked extends Error {}

const NOT_ANSWERING = "the page is not answering: a dialog it opened (alert, confirm) may be blocking it; " +
  "`webpilot reload` or `goto` closes it, or ask the user to answer it in the browser";
// While the tab loads there is a second cause: no script runs in a page whose server has sent nothing but headers.
const NOT_ANSWERING_LOADING = "the page is not answering: it is still loading and may have sent no content yet, " +
  "or a dialog it opened (alert, confirm) is blocking it; `webpilot reload` or `goto` starts it over, or ask the " +
  "user to look at it in the browser";

/** Lets PageBlocked through the catch blocks that retry while a page navigates. */
export function rethrowBlocked(e: unknown) {
  if (e instanceof PageBlocked) throw e;
}

/** How long a page call may go unanswered before the page is checked (a snapshot of 60k elements takes 0.7 s). */
const CHECK_AFTER_MS = 5000;

/**
 * Waits for p, a script run in the tab's frames. A JavaScript dialog blocks the page, and with it every script
 * an extension runs there, without an error: when p has not settled after CHECK_AFTER_MS, a trivial script is
 * run in the same frames, and if that does not return within 5 s either, fails with PageBlocked.
 */
export async function answering<T>(tabId: number, frames: number[] | "all", p: Promise<T>): Promise<T> {
  let done = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const probe = new Promise<never>((_, reject) => {
    const check = async () => {
      const target = frames === "all" ? { tabId, allFrames: true } : { tabId, frameIds: frames };
      const alive = await Promise.race([
        chrome.scripting.executeScript({ target, func: () => 1, injectImmediately: true }).then(() => true, () => true),
        sleep(5000).then(() => false),
      ]);
      if (done) return;
      if (alive) timer = setTimeout(check, CHECK_AFTER_MS);
      else {
        const loading = await chrome.tabs.get(tabId).then((t) => t.status === "loading", () => false);
        reject(new PageBlocked(loading ? NOT_ANSWERING_LOADING : NOT_ANSWERING));
      }
    };
    timer = setTimeout(check, CHECK_AFTER_MS);
  });
  try {
    return await Promise.race([p, probe]);
  } finally {
    done = true;
    clearTimeout(timer);
  }
}

/** What callWp returned in one frame of the tab ({value} or {error}), injecting page.js first if needed. */
async function rawCall(tabId: number, frameId: number, name: string, args: any[]): Promise<any> {
  const target = { tabId, frameIds: [frameId] };
  const run = async () => (await chrome.scripting.executeScript({
    target, func: callWp, args: [name, args, LOADING_MS], injectImmediately: true,
  }))[0]?.result as any;
  let r = await run();
  if (r?.missing) {
    await chrome.scripting.executeScript({ target, files: ["page.js"], injectImmediately: true });
    r = await run();
  }
  return r;
}

/** Calls globalThis.__wp[name](...args) in one frame of the tab, injecting page.js first if needed. */
export async function frameCall<T = any>(tabId: number, frameId: number, name: string, ...args: any[]): Promise<T> {
  const r = await answering(tabId, [frameId], rawCall(tabId, frameId, name, args)).catch((e) => { throw explain(e); });
  if (!r) throw new Error(RESTRICTED);
  if (r.error) throw new Error(r.error);
  if (r.value && typeof r.value === "object" && r.value.error) throw new Error(r.value.error);
  return r.value;
}

/** Calls globalThis.__wp[name](...args) in the tab's main frame. */
export const pageCall = <T = any>(tabId: number, name: string, ...args: any[]) => frameCall<T>(tabId, 0, name, ...args);

/** How long the iframes have to answer a call to all frames, counted from the main frame's answer. */
const FRAME_MS = 1000;

/**
 * Iframes that did not answer a call in time, by tab: frame id -> document id. A call waits for its frame to be
 * free, and up to LOADING_MS for the frame's document to finish loading, so one iframe that is busy, or whose
 * content stopped arriving, would hold every call to all frames. Such a frame is left out until the call it holds
 * returns.
 */
const stuck = new Map<number, Map<number, string>>();

function setStuck(tabId: number, frameId: number, documentId?: string) {
  const frames = stuck.get(tabId) ?? new Map<number, string>();
  if (documentId === undefined) frames.delete(frameId);
  else frames.set(frameId, documentId);
  if (frames.size) stuck.set(tabId, frames);
  else stuck.delete(tabId);
}

/** How many of the tab's iframes are not answering (still loading, or busy), as of the last call to all frames. */
export const stuckFrames = (tabId: number) => stuck.get(tabId)?.size ?? 0;

/**
 * Calls globalThis.__wp[name](...args) in every frame that allows scripts; frames that fail are left out, and so
 * are iframes that do not answer within FRAME_MS of the main frame (see `stuck`). Each frame is asked on its own:
 * a single executeScript for all frames returns only when the slowest frame has answered.
 */
export async function allFramesCall(tabId: number, name: string, ...args: any[]): Promise<{ frameId: number; value: any }[]> {
  const frames = (await chrome.webNavigation.getAllFrames({ tabId })) ?? [];
  const docs = new Map(frames.map((f) => [f.frameId, f.documentId ?? ""]));
  for (const [frameId, doc] of stuck.get(tabId) ?? []) {
    if (docs.get(frameId) !== doc) setStuck(tabId, frameId); // the frame is gone, or shows another document
  }
  let main: Promise<any> | undefined;
  const subs: { frameId: number; done: boolean; result?: any; settled: Promise<void> }[] = [];
  for (const frameId of docs.keys()) {
    if (frameId === 0) {
      main = answering(tabId, [0], rawCall(tabId, 0, name, args));
    } else if (!stuck.get(tabId)?.has(frameId)) {
      const sub = { frameId, done: false, result: undefined as any, settled: Promise.resolve() };
      sub.settled = rawCall(tabId, frameId, name, args)
        .then((r) => { sub.result = r; }, () => { /* restricted, or gone */ })
        .then(() => { sub.done = true; });
      subs.push(sub);
    }
  }
  const top = await main; // a blocked or restricted page fails here, as it did before
  await Promise.race([Promise.all(subs.map((s) => s.settled)), sleep(FRAME_MS)]);
  for (const s of subs) {
    if (s.done) continue;
    setStuck(tabId, s.frameId, docs.get(s.frameId));
    void s.settled.then(() => { if (stuck.get(tabId)?.get(s.frameId) === docs.get(s.frameId)) setStuck(tabId, s.frameId); });
  }
  return [{ frameId: 0, result: top }, ...subs.filter((s) => s.done)]
    .filter((r) => r.result && !r.result.missing && !r.result.error)
    .map((r) => ({ frameId: r.frameId, value: r.result.value }));
}
