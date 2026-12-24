/**
 * The tab panel beside the camera view (PRD F-3): a strip of tab titles with close buttons,
 * and the active page below. With a TabHost (the Tauri app), pages are child webviews placed
 * over the content area; without one (a plain browser), they're sandboxed iframes.
 */
import { useEffect, useRef, useState, type Dispatch } from "react";
import type { Rect, TabHost } from "./host";
import type { TabsEvent, TabsState } from "./tabs";

export function TabPanel({
  state,
  dispatch,
  host,
  covered,
  placement,
}: {
  state: TabsState;
  dispatch: Dispatch<TabsEvent>;
  host: TabHost | null;
  /** True while something is drawn over the panel (history): native pages must hide. */
  covered: boolean;
  /** Where the panel's window sits; a change means it moved, so measure it again. */
  placement?: unknown;
}) {
  const content = useRef<HTMLDivElement>(null);
  const [rect, setRect] = useState<Rect | null>(null);
  const opened = useRef(new Set<string>());

  // Track where the content area is, in CSS (logical) pixels from the window's top left.
  useEffect(() => {
    const element = content.current;
    if (!element) return;
    const measure = () => {
      const box = element.getBoundingClientRect();
      setRect({ x: box.left, y: box.top, width: box.width, height: box.height });
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    window.addEventListener("resize", measure);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", measure);
    };
    // A moved window keeps its size, so the observer misses it: placement re-measures.
  }, [placement]);

  // Open new pages, close removed ones, then show only the active one.
  useEffect(() => {
    if (!host || !rect) return;
    const wanted = new Set(state.tabs.map((tab) => tab.id));
    const work: Promise<void>[] = [];
    for (const id of opened.current) {
      if (!wanted.has(id)) {
        opened.current.delete(id);
        work.push(host.close(id));
      }
    }
    for (const tab of state.tabs) {
      if (!opened.current.has(tab.id)) {
        opened.current.add(tab.id);
        work.push(host.open(tab.id, tab.url, rect));
      }
    }
    void Promise.allSettled(work).then(() => host.showOnly(covered ? null : state.activeId, rect));
  }, [host, rect, state.tabs, state.activeId, covered]);

  // Leaving the bench (setup screen) closes every page.
  useEffect(() => {
    const pages = opened.current;
    return () => {
      if (!host) return;
      for (const id of pages) void host.close(id);
      pages.clear();
    };
  }, [host]);

  return (
    <section className="tab-panel" aria-label="Pages Kit opened">
      <div className="tab-strip" role="tablist">
        {state.tabs.map((tab) => (
          <div key={tab.id} className={`tab mono ${tab.id === state.activeId ? "active" : ""}`}>
            <button
              type="button"
              role="tab"
              aria-selected={tab.id === state.activeId}
              title={tab.url}
              onClick={() => {
                dispatch({ type: "select", id: tab.id });
              }}
            >
              {tab.title}
            </button>
            <button
              type="button"
              className="tab-close"
              aria-label={`Close ${tab.title}`}
              onClick={() => {
                dispatch({ type: "close", id: tab.id });
              }}
            >
              ×
            </button>
          </div>
        ))}
      </div>
      <div ref={content} className="tab-content">
        {!host &&
          state.tabs.map((tab) => (
            <iframe
              key={tab.id}
              title={tab.title}
              src={tab.url}
              sandbox="allow-scripts allow-same-origin allow-popups"
              referrerPolicy="no-referrer"
              hidden={tab.id !== state.activeId}
            />
          ))}
      </div>
    </section>
  );
}
