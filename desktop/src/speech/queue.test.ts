import { describe, expect, it, vi } from "vitest";
import { SpeechQueue, type Play, type Playback, type Synthesize } from "./queue";

/** A fake voice: each "WAV" is the sentence's text, and playback ends when the test says so. */
function setup() {
  const asked: string[] = [];
  const played: string[] = [];
  const stopped: string[] = [];
  const finish: (() => void)[] = [];
  const synthesize: Synthesize = (text) => {
    asked.push(text);
    return Promise.resolve(new TextEncoder().encode(text).buffer);
  };
  const play: Play = (wav) => {
    const text = new TextDecoder().decode(wav);
    played.push(text);
    let end: () => void = () => undefined;
    const done = new Promise<void>((resolve) => {
      end = resolve;
    });
    finish.push(end);
    const playback: Playback = {
      done,
      stop: () => {
        stopped.push(text);
        end();
      },
    };
    return Promise.resolve(playback);
  };
  return { queue: new SpeechQueue(synthesize, play), asked, played, stopped, finish };
}

const flush = () => new Promise((resolve) => setTimeout(resolve, 0));

describe("SpeechQueue", () => {
  it("plays sentences in order, making the next while one plays", async () => {
    const { queue, asked, played, finish } = setup();
    const onStart = vi.fn();
    const saying = queue.say(["One.", "Two.", "Three."], { onStart });

    await flush();
    expect(played).toEqual(["One."]);
    expect(asked).toEqual(["One.", "Two."]); // the second is ready before the first ends
    expect(onStart).toHaveBeenCalledOnce();

    finish[0]();
    await flush();
    expect(played).toEqual(["One.", "Two."]);
    finish[1]();
    await flush();
    finish[2]();
    await saying;
    expect(played).toEqual(["One.", "Two.", "Three."]);
    expect(onStart).toHaveBeenCalledOnce();
  });

  it("a new answer cuts off the old one", async () => {
    const { queue, played, stopped, finish } = setup();
    void queue.say(["Old one.", "Old two."]);
    await flush();

    const saying = queue.say(["New."]);
    await flush();
    expect(stopped).toEqual(["Old one."]);
    expect(played).toEqual(["Old one.", "New."]);
    finish[1]();
    await saying;
    expect(played).not.toContain("Old two.");
  });

  it("stop() silences it and aborts the next request", async () => {
    const signals: AbortSignal[] = [];
    const queue = new SpeechQueue(
      (_text, signal) => {
        signals.push(signal);
        return new Promise(() => undefined); // never arrives
      },
      () => Promise.reject(new Error("not reached")),
    );
    const onError = vi.fn();
    void queue.say(["One."], { onError });
    queue.stop();
    expect(signals[0].aborted).toBe(true);
    await flush();
    expect(onError).not.toHaveBeenCalled();
  });

  it("reports a failure once and stops", async () => {
    const queue = new SpeechQueue(
      () => Promise.reject(new Error("server down")),
      () => Promise.reject(new Error("not reached")),
    );
    const onError = vi.fn();
    await queue.say(["One.", "Two."], { onError });
    expect(onError).toHaveBeenCalledOnce();
  });
});
