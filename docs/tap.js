// Runs in the browser's audio thread: hands the microphone's sound to try.js.
registerProcessor('tap', class extends AudioWorkletProcessor {
  process(i) { if (i[0][0]) this.port.postMessage(i[0][0].slice()); return true; }
});
