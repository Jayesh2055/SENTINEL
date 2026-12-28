"use strict";
const assert = require("node:assert/strict");
const { suggestion, taskHint } = require("../frontend/src/intent.cjs");
async function test() {
  const deck = [{ name: "index.pptx", meta: "100 sections · Hybrid" }];
  const photo = [{ name: "picture.jpg", visual: 1 }];
  for (const [question, hint] of [
    ["Translate this to Hindi: Hello", "Translation"],
    ["Summary of this paragraph, please", "Summary"],
    ["def square(n):\n  return n*n", "Coding"],
    ["Why am I getting TypeError: undefined?", "Debugging"],
    ["Make this more professional", "Editing"],
    ["Solve 5x+8=42", "Math"],
    ["Plan a trip to Jaipur", "Planning"],
    ["What's on your mind?", ""],
  ]) assert.equal(taskHint(question), hint);
  assert.equal(suggestion("Explain this picture"), "photo");
  assert.equal(suggestion("Analyze a photo"), "photo");
  assert.equal(suggestion("What is in this photo?"), "photo");
  assert.equal(suggestion("Summarize a file"), "doc");
  assert.equal(suggestion("Summarize my PPT"), "doc");
  assert.equal(suggestion("Explain the diagrams on slide 5", deck), "scan");
  assert.equal(suggestion("Explain the diagrams on slide 5", [{...deck[0], meta:"100 sections · 100 visually scanned"}]), "");
  assert.equal(suggestion("Explain the diagrams", photo), "");
  assert.equal(suggestion("How can I create a PDF?"), "");

  console.log("Instant browser suggestions passed.");
}
test();
