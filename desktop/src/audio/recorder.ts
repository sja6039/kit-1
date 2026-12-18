/**
 * Records the headset microphone while the hotkey is held. Audio stays in memory and goes
 * only to the Kit server; it's never written anywhere (CLAUDE.md rule 2).
 */
import workletUrl from "./recorder-worklet.js?worker&url";
import { KIT_SAMPLE_RATE, MAX_RECORDING_SECONDS, concat, downsample, encodeWav } from "./wav";

/** Keep listening this long after the key comes up, so the last word isn't clipped. */
const TAIL_MS = 250;

export interface Recording {
  /** Stops and returns the WAV. */
  stop(): Promise<Uint8Array>;
  /** Stops and throws the audio away. */
  cancel(): void;
}

export async function startRecording(): Promise<Recording> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: {
      channelCount: 1,
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
    },
  });
  // Ask for 16 kHz directly; the browser resamples the mic. If it won't, we downsample.
  const context = new AudioContext({ sampleRate: KIT_SAMPLE_RATE });
  try {
    await context.audioWorklet.addModule(workletUrl);
  } catch (error) {
    stream.getTracks().forEach((track) => {
      track.stop();
    });
    await context.close();
    throw error;
  }
  const source = context.createMediaStreamSource(stream);
  const recorder = new AudioWorkletNode(context, "kit-recorder");
  const chunks: Float32Array[] = [];
  recorder.port.onmessage = (event: MessageEvent<Float32Array>) => {
    chunks.push(event.data);
  };
  source.connect(recorder);
  // The node outputs silence; connecting it keeps the browser pulling audio through it.
  recorder.connect(context.destination);

  const release = async () => {
    source.disconnect();
    recorder.disconnect();
    recorder.port.onmessage = null;
    stream.getTracks().forEach((track) => {
      track.stop();
    });
    await context.close();
  };

  return {
    async stop() {
      await new Promise((resolve) => setTimeout(resolve, TAIL_MS));
      const rate = context.sampleRate;
      await release();
      const samples = downsample(concat(chunks), rate);
      return encodeWav(samples.subarray(0, MAX_RECORDING_SECONDS * KIT_SAMPLE_RATE));
    },
    cancel() {
      void release();
    },
  };
}
