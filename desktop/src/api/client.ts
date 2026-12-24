/**
 * The Kit server's HTTP API, as in docs/calling-kit.md. Every call except /health sends the
 * shared token. Errors become a KitError with a message written for Sam at the desk.
 */

export type Reason =
  | "no_speech"
  | "audio_unreadable"
  | "image_unreadable"
  | "budget_reached"
  | "claude_refused"
  | "claude_unavailable";

/** One thing the app does after an answer; see bench/actions.ts. Unknown types are ignored. */
export interface Action {
  type: string;
  [field: string]: unknown;
}

export interface Answered {
  answered: true;
  transcript: string;
  text: string;
  actions: Action[];
  /** Pages the answer drew on when Claude searched the web; shown with the answer. */
  sources?: Source[];
  cost_usd: number;
}

export interface Source {
  url: string;
  title: string;
}

export interface NotAnswered {
  answered: false;
  reason: Reason;
  message: string;
}

export type AskReply = Answered | NotAnswered;

export interface HistoryItem {
  id: number;
  asked_at: string;
  transcript: string;
  text: string;
}

export interface HistoryPage {
  items: HistoryItem[];
  next_before: number | null;
}

/** A note in Sam's project notebook (docs/calling-kit.md, Notes). */
export interface Note {
  id: number;
  project: string;
  text: string;
  noted_at: string;
}

export interface Projects {
  names: string[];
  current: string | null;
}

/** What goes with a question besides the recording. */
export interface AskExtras {
  /** The camera frame at hotkey release, as JPEG bytes; left out when the camera is off. */
  image?: Uint8Array | null;
  /** The running timers as JSON `[{id, label, fire_at}]`, so Kit can list or cancel them. */
  timers?: string;
  /** How hard Claude thinks, from Sam's settings; left out for the server's setting. */
  effort?: "low" | "medium" | "high";
}

export class KitError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code?: string,
  ) {
    super(message);
    this.name = "KitError";
  }
}

/** A question can take a while: speech recognition plus Claude, with one retry. */
const ASK_TIMEOUT_MS = 60_000;
const DEFAULT_TIMEOUT_MS = 10_000;
/** A sentence takes well under a second to make; this only catches a stuck server. */
const SPEAK_TIMEOUT_MS = 15_000;

export interface KitClient {
  health(): Promise<{ status: "ok"; version: string }>;
  ask(wav: Uint8Array, sessionId: string, extras?: AskExtras): Promise<AskReply>;
  history(options?: { q?: string; before?: number | null; limit?: number }): Promise<HistoryPage>;
  deleteHistory(): Promise<void>;
  projects(): Promise<Projects>;
  notes(options?: { project?: string | null; q?: string }): Promise<Note[]>;
  updateNote(id: number, text: string): Promise<Note>;
  deleteNote(id: number): Promise<void>;
  /** Kit saying `text`, as WAV bytes (POST /speak). One sentence at a time works best. */
  speak(text: string, signal?: AbortSignal): Promise<ArrayBuffer>;
}

export function createClient(options: {
  serverUrl: string;
  token: string;
  fetch?: typeof fetch;
}): KitClient {
  const { serverUrl, token } = options;
  const doFetch = options.fetch ?? globalThis.fetch.bind(globalThis);

  async function call(
    path: string,
    init: RequestInit & { timeoutMs?: number; cancel?: AbortSignal },
  ): Promise<Response> {
    let response: Response;
    const timeout = AbortSignal.timeout(init.timeoutMs ?? DEFAULT_TIMEOUT_MS);
    try {
      response = await doFetch(`${serverUrl}${path}`, {
        ...init,
        signal: init.cancel ? AbortSignal.any([timeout, init.cancel]) : timeout,
      });
    } catch (error) {
      if (init.cancel?.aborted) throw new KitError("Cancelled.", 0, "cancelled");
      if (error instanceof DOMException && error.name === "TimeoutError") {
        throw new KitError("The Kit server took too long to reply. Ask again.", 0, "timeout");
      }
      throw new KitError(
        `Can't reach the Kit server at ${serverUrl}. Check it's running and the address is right.`,
        0,
        "unreachable",
      );
    }
    if (!response.ok) throw await errorFrom(response);
    return response;
  }

  const authorized = { Authorization: `Bearer ${token}` };

  return {
    async health() {
      const response = await call("/health", { method: "GET" });
      return (await response.json()) as { status: "ok"; version: string };
    },

    async ask(wav, sessionId, extras = {}) {
      const form = new FormData();
      form.append("audio", new Blob([wav as BlobPart], { type: "audio/wav" }), "question.wav");
      form.append("session_id", sessionId);
      if (extras.image) {
        form.append(
          "image",
          new Blob([extras.image as BlobPart], { type: "image/jpeg" }),
          "snapshot.jpg",
        );
      }
      if (extras.timers !== undefined) form.append("timers", extras.timers);
      if (extras.effort !== undefined) form.append("effort", extras.effort);
      const response = await call("/ask", {
        method: "POST",
        headers: authorized,
        body: form,
        timeoutMs: ASK_TIMEOUT_MS,
      });
      const reply: unknown = await response.json();
      if (!isAskReply(reply))
        throw new KitError("The Kit server sent a reply this app doesn't understand.", 200);
      return reply;
    },

    async history({ q, before, limit } = {}) {
      const params = new URLSearchParams();
      if (q?.trim()) params.set("q", q.trim());
      if (before) params.set("before", String(before));
      if (limit) params.set("limit", String(limit));
      const query = params.size ? `?${params.toString()}` : "";
      const response = await call(`/history${query}`, { method: "GET", headers: authorized });
      return (await response.json()) as HistoryPage;
    },

    async deleteHistory() {
      await call("/history", { method: "DELETE", headers: authorized });
    },

    async projects() {
      const response = await call("/projects", { method: "GET", headers: authorized });
      return (await response.json()) as Projects;
    },

    async notes({ project, q } = {}) {
      const params = new URLSearchParams();
      if (project) params.set("project", project);
      if (q?.trim()) params.set("q", q.trim());
      const query = params.size ? `?${params.toString()}` : "";
      const response = await call(`/notes${query}`, { method: "GET", headers: authorized });
      return (await response.json()) as Note[];
    },

    async updateNote(id, text) {
      const response = await call(`/notes/${String(id)}`, {
        method: "PATCH",
        headers: { ...authorized, "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      return (await response.json()) as Note;
    },

    async deleteNote(id) {
      await call(`/notes/${String(id)}`, { method: "DELETE", headers: authorized });
    },

    async speak(text, signal) {
      const response = await call("/speak", {
        method: "POST",
        headers: { ...authorized, "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
        timeoutMs: SPEAK_TIMEOUT_MS,
        cancel: signal,
      });
      return response.arrayBuffer();
    },
  };
}

function isAskReply(value: unknown): value is AskReply {
  if (typeof value !== "object" || value === null || !("answered" in value)) return false;
  if (value.answered === true) {
    return "text" in value && typeof value.text === "string" && "transcript" in value;
  }
  return value.answered === false && "message" in value && typeof value.message === "string";
}

async function errorFrom(response: Response): Promise<KitError> {
  let body: { error?: string; message?: string } = {};
  try {
    body = (await response.json()) as typeof body;
  } catch {
    // Not JSON (a proxy page, say); fall through to the generic message.
  }
  if (response.status === 401) {
    return new KitError(
      "The Kit server didn't accept this app's token. Check it matches KIT_CLIENT_TOKEN in the server's .env.",
      401,
      "unauthorized",
    );
  }
  return new KitError(
    body.message ?? `The Kit server replied with an error (${String(response.status)}).`,
    response.status,
    body.error,
  );
}
