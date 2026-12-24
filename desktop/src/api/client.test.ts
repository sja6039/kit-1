import { describe, expect, it } from "vitest";
import { createClient, KitError } from "./client";

const TOKEN = "made-up-token";

function fakeFetch(respond: (url: string, init: RequestInit) => Response | Promise<Response>) {
  const calls: { url: string; init: RequestInit }[] = [];
  const fetch: typeof globalThis.fetch = (input, init) => {
    const url = input instanceof Request ? input.url : String(input);
    calls.push({ url, init: init ?? {} });
    return Promise.resolve(respond(url, init ?? {}));
  };
  return { fetch, calls };
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

describe("ask", () => {
  it("sends the WAV and session as a form with the token", async () => {
    const reply = { answered: true, transcript: "q", text: "a", actions: [], cost_usd: 0.01 };
    const { fetch, calls } = fakeFetch(() => json(reply));
    const client = createClient({ serverUrl: "http://kit:8700", token: TOKEN, fetch });

    const result = await client.ask(new Uint8Array([1, 2, 3]), "session-1");

    expect(result).toEqual(reply);
    expect(calls).toHaveLength(1);
    const [call] = calls;
    expect(call.url).toBe("http://kit:8700/ask");
    expect(call.init.method).toBe("POST");
    expect(new Headers(call.init.headers).get("authorization")).toBe(`Bearer ${TOKEN}`);
    const form = call.init.body as FormData;
    expect(form.get("session_id")).toBe("session-1");
    const audio = form.get("audio") as File;
    expect(audio.type).toBe("audio/wav");
    expect(new Uint8Array(await audio.arrayBuffer())).toEqual(new Uint8Array([1, 2, 3]));
  });

  it("sends the camera frame as a JPEG when there is one, and no image field otherwise", async () => {
    const reply = { answered: true, transcript: "q", text: "a", actions: [], cost_usd: 0.01 };
    const { fetch, calls } = fakeFetch(() => json(reply));
    const client = createClient({ serverUrl: "http://kit:8700", token: TOKEN, fetch });

    await client.ask(new Uint8Array([1]), "s", { image: new Uint8Array([0xff, 0xd8, 0xff]) });
    await client.ask(new Uint8Array([1]), "s", { image: null });

    expect(calls).toHaveLength(2);
    const [withFrame, withoutFrame] = calls;
    const image = (withFrame.init.body as FormData).get("image") as File;
    expect(image.type).toBe("image/jpeg");
    expect(new Uint8Array(await image.arrayBuffer())).toEqual(new Uint8Array([0xff, 0xd8, 0xff]));
    expect((withoutFrame.init.body as FormData).has("image")).toBe(false);
  });

  it("sends the chosen effort, and no effort field when the server decides", async () => {
    const reply = { answered: true, transcript: "q", text: "a", actions: [], cost_usd: 0.01 };
    const { fetch, calls } = fakeFetch(() => json(reply));
    const client = createClient({ serverUrl: "http://kit:8700", token: TOKEN, fetch });

    await client.ask(new Uint8Array([1]), "s", { effort: "high" });
    await client.ask(new Uint8Array([1]), "s");

    expect((calls[0].init.body as FormData).get("effort")).toBe("high");
    expect((calls[1].init.body as FormData).has("effort")).toBe(false);
  });

  it("passes a not-answered reply through", async () => {
    const reply = { answered: false, reason: "no_speech", message: "I didn't hear anything." };
    const { fetch } = fakeFetch(() => json(reply));

    const result = await createClient({ serverUrl: "http://kit", token: TOKEN, fetch }).ask(
      new Uint8Array(),
      "s",
    );

    expect(result).toEqual(reply);
  });

  it("turns a 401 into a message about the token", async () => {
    const { fetch } = fakeFetch(() => json({ error: "unauthorized", message: "x" }, 401));

    const asking = createClient({ serverUrl: "http://kit", token: TOKEN, fetch }).ask(
      new Uint8Array(),
      "s",
    );

    await expect(asking).rejects.toThrow(/KIT_CLIENT_TOKEN/);
  });

  it("uses the server's message for other errors", async () => {
    const { fetch } = fakeFetch(() =>
      json({ error: "bad_request", field: "audio", message: "audio must be 16 kHz" }, 400),
    );

    const asking = createClient({ serverUrl: "http://kit", token: TOKEN, fetch }).ask(
      new Uint8Array(),
      "s",
    );

    await expect(asking).rejects.toMatchObject({
      status: 400,
      code: "bad_request",
      message: "audio must be 16 kHz",
    });
  });

  it("says when the server can't be reached", async () => {
    const fetch = (() =>
      Promise.reject(new TypeError("Failed to fetch"))) as typeof globalThis.fetch;

    const asking = createClient({ serverUrl: "http://kit:8700", token: TOKEN, fetch }).ask(
      new Uint8Array(),
      "s",
    );

    await expect(asking).rejects.toThrow(/Can't reach the Kit server at http:\/\/kit:8700/);
    await expect(asking).rejects.toBeInstanceOf(KitError);
  });

  it("rejects a reply it doesn't understand", async () => {
    const { fetch } = fakeFetch(() => json({ hello: "world" }));

    const asking = createClient({ serverUrl: "http://kit", token: TOKEN, fetch }).ask(
      new Uint8Array(),
      "s",
    );

    await expect(asking).rejects.toThrow(/doesn't understand/);
  });
});

describe("history", () => {
  it("passes search and paging and the token", async () => {
    const { fetch, calls } = fakeFetch(() => json({ items: [], next_before: null }));
    const client = createClient({ serverUrl: "http://kit", token: TOKEN, fetch });

    await client.history({ q: " resistor ", before: 42, limit: 10 });

    expect(calls[0]?.url).toBe("http://kit/history?q=resistor&before=42&limit=10");
    expect(new Headers(calls[0]?.init.headers).get("authorization")).toBe(`Bearer ${TOKEN}`);
  });

  it("sends no query string when there's nothing to filter", async () => {
    const { fetch, calls } = fakeFetch(() => json({ items: [], next_before: null }));

    await createClient({ serverUrl: "http://kit", token: TOKEN, fetch }).history({ q: "  " });

    expect(calls[0]?.url).toBe("http://kit/history");
  });

  it("deletes with DELETE", async () => {
    const { fetch, calls } = fakeFetch(() => new Response(null, { status: 204 }));

    await createClient({ serverUrl: "http://kit", token: TOKEN, fetch }).deleteHistory();

    expect(calls[0]?.init.method).toBe("DELETE");
  });
});

describe("health", () => {
  it("needs no token", async () => {
    const { fetch, calls } = fakeFetch(() => json({ status: "ok", version: "0.1.0" }));

    await createClient({ serverUrl: "http://kit", token: TOKEN, fetch }).health();

    expect(new Headers(calls[0]?.init.headers).has("authorization")).toBe(false);
  });
});

describe("speak", () => {
  it("posts the text as JSON with the token and returns the WAV bytes", async () => {
    const { fetch, calls } = fakeFetch(
      () =>
        new Response(new Uint8Array([82, 73, 70, 70]), {
          headers: { "content-type": "audio/wav" },
        }),
    );
    const wav = await createClient({ serverUrl: "http://kit", token: TOKEN, fetch }).speak(
      "Hello.",
    );

    expect(new Uint8Array(wav)).toEqual(new Uint8Array([82, 73, 70, 70]));
    expect(calls[0].url).toBe("http://kit/speak");
    expect(calls[0].init.method).toBe("POST");
    expect(calls[0].init.body).toBe(JSON.stringify({ text: "Hello." }));
    expect(new Headers(calls[0].init.headers).get("Authorization")).toBe(`Bearer ${TOKEN}`);
    expect(new Headers(calls[0].init.headers).get("Content-Type")).toBe("application/json");
  });

  it("stops when cancelled", async () => {
    const fetch: typeof globalThis.fetch = (_input, init) =>
      new Promise((_resolve, reject) => {
        init?.signal?.addEventListener("abort", () => {
          reject(new DOMException("aborted", "AbortError"));
        });
      });
    const cancel = new AbortController();
    const speaking = createClient({ serverUrl: "http://kit", token: TOKEN, fetch }).speak(
      "Hi.",
      cancel.signal,
    );
    cancel.abort();
    await expect(speaking).rejects.toMatchObject({ code: "cancelled" });
  });
});

describe("notes", () => {
  it("lists with filters, edits with JSON and deletes, all with the token", async () => {
    const { fetch, calls } = fakeFetch((url, init) =>
      init.method === "DELETE"
        ? new Response(null, { status: 204 })
        : json(url.includes("/projects") ? { names: [], current: null } : []),
    );
    const client = createClient({ serverUrl: "http://kit", token: TOKEN, fetch });

    await client.projects();
    await client.notes({ project: "LED cube", q: " pin " });
    await client.notes();
    await client.updateNote(7, "pin 4 is TX");
    await client.deleteNote(7);

    expect(calls.map((call) => `${call.init.method ?? ""} ${call.url}`)).toEqual([
      "GET http://kit/projects",
      "GET http://kit/notes?project=LED+cube&q=pin",
      "GET http://kit/notes",
      "PATCH http://kit/notes/7",
      "DELETE http://kit/notes/7",
    ]);
    expect(calls[3].init.body).toBe(JSON.stringify({ text: "pin 4 is TX" }));
    for (const call of calls) {
      expect(new Headers(call.init.headers).get("Authorization")).toBe(`Bearer ${TOKEN}`);
    }
  });
});
