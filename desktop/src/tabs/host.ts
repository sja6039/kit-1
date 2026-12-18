/**
 * Where tab pages are drawn. In the Tauri app each tab is a child webview: a real browser pane
 * laid over the tab panel's content area, so sites that refuse to be framed still open. The
 * pages are remote, so Tauri gives them no access to the app's commands (capabilities apply
 * to the app's own pages only). In a plain browser (`npm run dev`), TabPanel uses iframes.
 */
import { getCurrentWindow } from "@tauri-apps/api/window";
import { LogicalPosition, LogicalSize } from "@tauri-apps/api/dpi";
import { Webview } from "@tauri-apps/api/webview";

export interface Rect {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface TabHost {
  open(id: string, url: string, rect: Rect): Promise<void>;
  /** Shows one tab at the rect and hides the others; null hides all (panel covered). */
  showOnly(id: string | null, rect: Rect): Promise<void>;
  close(id: string): Promise<void>;
}

export function tauriTabHost(): TabHost {
  const views = new Map<string, Webview>();

  return {
    async open(id, url, rect) {
      if (views.has(id)) return;
      const view = new Webview(getCurrentWindow(), id, { url, ...rounded(rect) });
      views.set(id, view);
      await new Promise<void>((resolve, reject) => {
        void view.once("tauri://created", () => {
          resolve();
        });
        void view.once<string>("tauri://error", (event) => {
          views.delete(id);
          reject(new Error(event.payload));
        });
      });
    },

    async showOnly(id, rect) {
      const { x, y, width, height } = rounded(rect);
      await Promise.all(
        [...views].map(async ([viewId, view]) => {
          if (viewId === id && width > 0 && height > 0) {
            await view.setPosition(new LogicalPosition(x, y));
            await view.setSize(new LogicalSize(width, height));
            await view.show();
          } else {
            await view.hide();
          }
        }),
      );
    },

    async close(id) {
      const view = views.get(id);
      views.delete(id);
      await view?.close();
    },
  };
}

function rounded(rect: Rect): Rect {
  return {
    x: Math.round(rect.x),
    y: Math.round(rect.y),
    width: Math.max(0, Math.round(rect.width)),
    height: Math.max(0, Math.round(rect.height)),
  };
}
