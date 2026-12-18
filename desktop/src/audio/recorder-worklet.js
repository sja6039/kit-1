// Runs on the browser's audio thread: hands each block of microphone samples to the page.
// Plain JavaScript because TypeScript has no types for the audio-worklet scope.
class KitRecorder extends AudioWorkletProcessor {
  process(inputs) {
    const channel = inputs[0]?.[0];
    if (channel) this.port.postMessage(channel.slice(0));
    return true;
  }
}

registerProcessor("kit-recorder", KitRecorder);
