// Run the shipped controller without a network. Resolve overlapping requests out of order.
import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { webcrypto } from "node:crypto";
import { setImmediate as nextTurn } from "node:timers/promises";
import test from "node:test";
import { runInNewContext } from "node:vm";

const html = readFileSync(new URL("../memhelix/inspector.html", import.meta.url), "utf8");
const script = html.split("<script>")[1].split("</script>")[0];

class Element {
  children = [];
  dataset = {};
  style = {};
  setAttribute(k, v) { this[k] = v; }
  append(...content) { this.children.push(...content); }
  replaceChildren(...content) { this.children = content; }
  set textContent(s) { this.replaceChildren(String(s)); }
  get textContent() { return this.children.map(c => c.textContent ?? c).join(""); }
}

function record(id, title) {
  return {
    id, kind: "chat", title, media: "text/plain", at: 1, available: 1,
    text: "Invoice = " + title, keys: [title], plan: "detail", parents: [],
    materialized_at_revision: 1, revision: 1, sha256: id, locator: {method: "utf8"}
  };
}

async function inspector() {
  const retained = record("1", "Indigo");
  const withdrawn = record("2", "Lakeview");
  const ui = Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(
    ([, id]) => [id, new Element()]
  ));
  const data = {
    list: [retained, withdrawn],
    revisions: [{space: "unit", mode: "initial", model: "123", rev: 1, recipe: {}}],
    storage: {postings: 2},
    ask: {answer: "Lakeview", hits: [{id: "2", score: 1}], source: "2", revision: 1},
  };
  let delay;
  function pause(name) {
    let resume;
    const gate = new Promise(resolve => { resume = resolve; });
    delay = {name, gate};
    return resume;
  }
  async function fetch(path, options) {
    const op = path.split("/").pop();
    const {uid} = JSON.parse(options.body);
    const result = op === "inspect" ? data.list.find(row => row.id === uid) : data[op];
    if (delay?.name === op) {
      const {gate} = delay;
      delay = undefined;
      if (await gate === "reject") throw new Error("Superseded request");
    }
    return {ok: !!result, json: async () => result ? {result} : {error: "missing"}};
  }
  const document = {getElementById: id => ui[id], createElement: () => new Element()};
  runInNewContext(script, {document, fetch});
  await nextTurn();
  assert.match(ui.records.textContent, /Lakeview/);
  assert.match(ui.detail.textContent, /Indigo/);
  return {
    ui, pause,
    withdraw() { data.list = [retained]; },
    refresh() { ui.refresh.onclick(); },
    ask() { ui.search.onsubmit({preventDefault() {}}); }
  };
}

for (const op of ["list", "ask", "inspect"]) {
  for (const outcome of ["resolve", "reject"]) {
    test("refresh wins over a late " + op + " " + outcome, async () => {
      const c = await inspector();
      const resume = c.pause(op);
      if (op === "list") c.refresh();
      if (op === "ask") c.ask();
      if (op === "inspect") c.ui.records.children[1].onclick();
      await nextTurn();
      c.withdraw();
      c.refresh();
      await nextTurn();
      assert.doesNotMatch(c.ui.records.textContent, /Lakeview/);
      assert.match(c.ui.detail.textContent, /Indigo/);
      resume(outcome);
      await nextTurn();
      assert.equal(c.ui.error.textContent, "");
      assert.doesNotMatch(c.ui.records.textContent + c.ui.response.textContent, /Lakeview/);
      assert.match(c.ui.detail.textContent, /Invoice = Indigo/);
    });
  }
}

test("a normal search still renders the citation and its keys", async () => {
  const c = await inspector();
  assert.equal(c.ui.trials.hidden, true);
  c.ask();
  await nextTurn();
  assert.match(c.ui.response.textContent, /Lakeview/);
  assert.match(c.ui.detail.textContent, /Invoice = Lakeview/);
  assert.equal(c.ui.records.children.length, 1);
});

test("offline walkthrough traces image, document, chat, task and receipt without fetch", async () => {
  const generator = [
    "from pathlib import Path",
    "from tempfile import TemporaryDirectory",
    "from memhelix.preview import walkthrough",
    "with TemporaryDirectory() as tmp:",
    "    output = Path(tmp) / 'example.html'",
    "    walkthrough(output)",
    "    print(output.read_text())",
  ].join("\n");
  const page = execFileSync("python3", ["-c", generator], {encoding: "utf8"});
  const ui = Object.fromEntries([...page.matchAll(/\bid="([^"]+)"/g)].map(
    ([, id]) => [id, new Element()]
  ));
  ui.query.replaceWith = el => { ui.query = el; };
  ui.reader.value = "linear";
  const document = {getElementById: id => ui[id], createElement: () => new Element()};
  const context = {document, crypto: webcrypto};
  runInNewContext(page.split("<script>")[1].split("</script>")[0], context);
  await nextTurn();
  assert.equal(ui.error.textContent, "");
  assert.match(ui.summary.textContent, /6 sources.*active r5/);
  assert.match(ui.detail.textContent, /RGB/);
  assert.equal(ui.trail.children.length, 5);
  assert.equal(ui.trials.hidden, false);
  assert.match(ui["trial-label"].textContent, /Selected manager.*seed 11/);
  assert.equal(ui["trial-rows"].children.length, 4);
  assert.match(ui["trial-rows"].textContent, /72.28% → 95.65%Promoted/);
  assert.match(ui["trial-rows"].textContent, /Rejected on tie/);
  assert.match(ui["trial-rows"].textContent, /Rejected on lower utility/);
  assert.doesNotMatch(ui["trial-rows"].textContent, /undefined|NaN/);
  const png = Object.values(runInNewContext("recorded.inspect", context))
    .find(r => r.media === "image/png");
  const original = Buffer.from(png.body_b64, "base64");
  const box = context.compareFile(png.sha256);
  const [input, status] = box.children;
  input.files = [{size: original.length, arrayBuffer: async () => original}];
  await input.onchange();
  assert.match(status.textContent, /^Matches/);
  input.files = [{size: original.length - 1, arrayBuffer: async () => original.subarray(1)}];
  await input.onchange();
  assert.match(status.textContent, /^Different/);
  input.files = [{size: 8388609}];
  await input.onchange();
  assert.match(status.textContent, /^Larger/);
  ui.trail.children[3].onclick();
  assert.match(ui.revinfo.textContent, /Restored policy r1/);
  assert.match(ui["trial-label"].textContent, /Starter manager/);
  for (const [q, answer, proof] of [
    ["Orchid meeting room?", "Indigo", "chat-json"],
    ["Orchid image color?", "teal", "palette-v1"],
    ["Orchid invoice code?", "Cobalt-73", "pdf-text"],
    ["Orchid courier request?", "Wren", "received"],
    ["Orchid courier outcome?", "North-19", "Derived from"],
    ["Harbor reimbursement?", "No supported answer", "No source matched"],
  ]) {
    assert.ok(ui.query.children.some(item => item.value === q));
    ui.query.value = q;
    await ui.search.onsubmit({preventDefault() {}});
    assert.equal(ui.error.textContent, "");
    assert.ok(ui.response.textContent.includes(answer), ui.response.textContent);
    assert.ok(ui.detail.textContent.includes(proof), ui.detail.textContent);
  }
  await ui.reset.onclick();
  assert.equal(ui.records.children.length, 6);
  assert.equal(ui.response.textContent, "");
});
