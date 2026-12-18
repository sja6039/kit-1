import { describe, expect, it } from "vitest";
import { concat, downsample, encodeWav, KIT_SAMPLE_RATE } from "./wav";

function readAscii(bytes: Uint8Array, offset: number, length: number): string {
  return String.fromCharCode(...bytes.subarray(offset, offset + length));
}

describe("encodeWav", () => {
  it("writes a 16 kHz mono 16-bit header the server accepts", () => {
    const wav = encodeWav(new Float32Array(KIT_SAMPLE_RATE));
    const view = new DataView(wav.buffer);

    expect(readAscii(wav, 0, 4)).toBe("RIFF");
    expect(readAscii(wav, 8, 4)).toBe("WAVE");
    expect(view.getUint16(20, true)).toBe(1); // PCM
    expect(view.getUint16(22, true)).toBe(1); // mono
    expect(view.getUint32(24, true)).toBe(16_000);
    expect(view.getUint16(34, true)).toBe(16); // bits
    expect(view.getUint32(40, true)).toBe(KIT_SAMPLE_RATE * 2);
    expect(wav.length).toBe(44 + KIT_SAMPLE_RATE * 2);
  });

  it("scales samples to 16-bit and clips anything out of range", () => {
    const wav = encodeWav(Float32Array.from([0, 1, -1, 2, -2, 0.5]));
    const view = new DataView(wav.buffer);
    const sample = (i: number) => view.getInt16(44 + i * 2, true);

    expect([0, 1, 2, 3, 4].map(sample)).toEqual([0, 32767, -32768, 32767, -32768]);
    expect(sample(5)).toBe(16383);
  });
});

describe("downsample", () => {
  it("averages 48 kHz down to 16 kHz", () => {
    const input = Float32Array.from([0, 0.3, 0.6, 1, 1, 1]);

    expect(Array.from(downsample(input, 48_000))).toEqual([expect.closeTo(0.3, 5), 1]);
  });

  it("leaves 16 kHz alone", () => {
    const input = new Float32Array(10);

    expect(downsample(input, 16_000)).toBe(input);
  });

  it("refuses to upsample", () => {
    expect(() => downsample(new Float32Array(4), 8_000)).toThrow(/upsample/);
  });
});

describe("concat", () => {
  it("joins chunks in order", () => {
    const joined = concat([Float32Array.from([1, 2]), Float32Array.from([3])]);

    expect(Array.from(joined)).toEqual([1, 2, 3]);
  });
});
