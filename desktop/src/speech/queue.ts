/**
 * Speaks an answer sentence by sentence (PRD F-5): asks the server for the first sentence,
 * plays it, and fetches the next while it plays, so speech starts after one sentence, not the
 * whole answer. A new `say`, or `stop`, cuts off whatever is speaking.
 */

export interface Playback {
  /** Resolves when the clip finishes or is stopped. */
  done: Promise<void>;
  stop(): void;
}

/** Text to WAV bytes (the server's POST /speak). */
export type Synthesize = (text: string, signal: AbortSignal) => Promise<ArrayBuffer>;
/** Starts playing WAV bytes. */
export type Play = (wav: ArrayBuffer) => Promise<Playback>;

export interface SayOptions {
  /** Called once, when the first sound starts (for measuring the 1.5 s target). */
  onStart?: () => void;
  /** Called once if speech fails; the text is still on screen. */
  onError?: (problem: unknown) => void;
}

export class SpeechQueue {
  private generation = 0;
  private abort: AbortController | null = null;
  private playing: Playback | null = null;

  constructor(
    private readonly synthesize: Synthesize,
    private readonly play: Play,
  ) {}

  /** Speaks the lines in order, replacing anything already speaking. Resolves when done. */
  async say(lines: readonly string[], options: SayOptions = {}): Promise<void> {
    this.stop();
    const generation = ++this.generation;
    const abort = new AbortController();
    this.abort = abort;
    const fetchLine = (index: number) => {
      if (index >= lines.length) return null;
      const pending = this.synthesize(lines[index], abort.signal);
      pending.catch(() => undefined); // handled where it's awaited
      return pending;
    };

    let next = fetchLine(0);
    let started = false;
    try {
      for (let index = 0; next; index += 1) {
        const wav = await next;
        if (generation !== this.generation) return;
        next = fetchLine(index + 1); // make the next sentence while this one plays
        const playback = await this.play(wav);
        if (generation !== this.generation) {
          playback.stop();
          return;
        }
        this.playing = playback;
        if (!started) {
          started = true;
          options.onStart?.();
        }
        await playback.done;
        this.playing = null;
      }
    } catch (problem) {
      if (generation === this.generation && !abort.signal.aborted) options.onError?.(problem);
    } finally {
      if (generation === this.generation) this.abort = null;
    }
  }

  stop(): void {
    this.generation += 1;
    this.abort?.abort();
    this.abort = null;
    this.playing?.stop();
    this.playing = null;
  }
}

/** Plays WAV bytes through the default output (Sam's headset) with Web Audio. */
export function webAudioPlayer(): Play {
  let context: AudioContext | null = null;
  return async (wav) => {
    context ??= new AudioContext();
    // The hotkey isn't a click, so the page may not count as "interacted with" yet.
    if (context.state === "suspended") await context.resume();
    const buffer = await context.decodeAudioData(wav);
    const source = context.createBufferSource();
    source.buffer = buffer;
    source.connect(context.destination);
    const done = new Promise<void>((resolve) => {
      source.onended = () => {
        resolve();
      };
    });
    source.start();
    return {
      done,
      stop: () => {
        try {
          source.stop();
        } catch {
          // Already stopped.
        }
      },
    };
  };
}
