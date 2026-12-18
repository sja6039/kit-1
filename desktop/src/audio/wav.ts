/**
 * Turning microphone samples into the WAV the server expects: 16 kHz, mono, 16-bit
 * (docs/calling-kit.md). Pure functions, so they're easy to test.
 */

export const KIT_SAMPLE_RATE = 16_000;

/** The server accepts up to 60 seconds; stop a second short so a stuck key never trips it. */
export const MAX_RECORDING_SECONDS = 59;

/** Downsample by averaging, for microphones that won't record at 16 kHz directly. */
export function downsample(
  input: Float32Array,
  fromRate: number,
  toRate: number = KIT_SAMPLE_RATE,
): Float32Array {
  if (fromRate === toRate) return input;
  if (fromRate < toRate) throw new Error(`can't upsample from ${String(fromRate)} Hz`);
  const ratio = fromRate / toRate;
  const output = new Float32Array(Math.floor(input.length / ratio));
  for (let i = 0; i < output.length; i++) {
    const start = Math.floor(i * ratio);
    const end = Math.min(Math.floor((i + 1) * ratio), input.length);
    let sum = 0;
    for (let j = start; j < end; j++) sum += input[j] ?? 0;
    output[i] = sum / Math.max(end - start, 1);
  }
  return output;
}

/** Joins recorded chunks into one buffer. */
export function concat(chunks: readonly Float32Array[]): Float32Array {
  const total = chunks.reduce((n, chunk) => n + chunk.length, 0);
  const out = new Float32Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    out.set(chunk, offset);
    offset += chunk.length;
  }
  return out;
}

/** A complete 16-bit PCM mono WAV file. Samples outside -1..1 are clipped. */
export function encodeWav(samples: Float32Array, sampleRate: number = KIT_SAMPLE_RATE): Uint8Array {
  const bytesPerSample = 2;
  const dataSize = samples.length * bytesPerSample;
  const buffer = new ArrayBuffer(44 + dataSize);
  const view = new DataView(buffer);
  const ascii = (offset: number, text: string) => {
    for (let i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i));
  };
  ascii(0, "RIFF");
  view.setUint32(4, 36 + dataSize, true);
  ascii(8, "WAVE");
  ascii(12, "fmt ");
  view.setUint32(16, 16, true); // fmt chunk size
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * bytesPerSample, true); // bytes per second
  view.setUint16(32, bytesPerSample, true); // block align
  view.setUint16(34, 16, true); // bits per sample
  ascii(36, "data");
  view.setUint32(40, dataSize, true);
  for (let i = 0; i < samples.length; i++) {
    const clipped = Math.max(-1, Math.min(1, samples[i] ?? 0));
    view.setInt16(44 + i * 2, clipped < 0 ? clipped * 0x8000 : clipped * 0x7fff, true);
  }
  return new Uint8Array(buffer);
}
