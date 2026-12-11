import assert from "node:assert/strict";
import { test } from "node:test";
import { SpeechEndDetector } from "../src/components/vell/assistant/speech-end.ts";

test("silence and brief microphone clicks do not submit a turn", () => {
  const detector = new SpeechEndDetector();
  for (let time = 0; time <= 5000; time += 50) {
    assert.equal(detector.update(time === 1000 ? 0.1 : 0.002, time), false);
  }
});

test("optional automatic send waits for five seconds of silence", () => {
  const detector = new SpeechEndDetector();
  for (let time = 0; time <= 500; time += 50) {
    assert.equal(detector.update(0.1, time), false);
  }
  for (let time = 550; time < 5500; time += 50) {
    assert.equal(detector.update(0.002, time), false);
  }
  assert.equal(detector.update(0.002, 5500), true);
});

test("a pause inside a sentence resets when the customer keeps talking", () => {
  const detector = new SpeechEndDetector();
  for (let time = 0; time <= 8000; time += 50) {
    const speaking = time <= 500 || (time >= 4500 && time <= 5000);
    assert.equal(detector.update(speaking ? 0.1 : 0, time), false);
  }
  assert.equal(detector.update(0, 10000), true);
});
