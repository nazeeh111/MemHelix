import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {categories, percentage, render, select} from "../study/explorer.mjs";

const tasks = ["bank", "clinc", "sgd", "studio"];
const readers = ["first", "plurality", "qwen"];
const controls = ["terminal", "uniform", "new", "margin", "recent", "essential", "disagreement", "one_step"];
const cases = ["random", "uncited", "influence"];

test("exclusive categories and empty denominators", () => {
  const data={n:10,correct:6,useful:5,declined:2,wrong_value:1,ambiguous:2};
  assert.deepEqual(categories(data).map(x=>x.count), [5,1,1,1,2]);
  assert.equal(percentage(6,10),"60.0%");
  assert.equal(percentage(0,0),"—");
  assert.throws(()=>categories({...data,declined:0}));
});

test("published portable report renders every control combination from the numeric records", () => {
  const html=readFileSync(new URL("../downloads/evaluation.html",import.meta.url),"utf8");
  assert.doesNotMatch(html, /https?:\/\/|fetch\(|FILE:HERE|DATA:HERE|FUNCTIONS:HERE/);
  assert.ok(html.includes(readFileSync(new URL("../study/explorer.mjs",import.meta.url),"utf8")));
  const data=JSON.parse(html.match(/<script id="record" type="application\/json">([^<]+)<\/script>/)[1]);
  const verification=JSON.parse(readFileSync(new URL("../evidence/verification.json",import.meta.url),"utf8"));
  assert.equal(data.digest,verification.artifacts.adapt.logical);
  let tests = 0;
  for(const task of tasks) for(const reader of readers) for(const intervention of cases)
    for(const budget of [0,1,2,4]) for(const method of controls) {
      const model=select(data,{task,reader,intervention,budget,method});
      if(reader==="qwen") {
        assert.equal(model.intervention,"random");
        assert.ok(["terminal","uniform"].includes(model.method));
        assert.ok([0,4].includes(model.budget));
      }
      const text=render(data,model);
      assert.match(text,/Agreed but wrong/);
      assert.doesNotMatch(text,/Infinity|NaN|undefined|null/);
      assert.equal(model.current.wrong_replay,0);
      assert.ok(model.rows.every((v,i,a)=>!i||v.row.definite>=a[i-1].row.definite));
      assert.ok(model.rows.every(v=>v.row.n===model.full.n));
      assert.equal(model.full.ambiguous,0);
      tests++;
    }
  assert.equal(tests,1152);
});
