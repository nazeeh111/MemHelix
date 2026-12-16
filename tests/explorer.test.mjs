import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {categories, chart, checks, percentage, render, select, weighted} from "../study/explorer.mjs";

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
  assert.doesNotMatch(html, /https?:\/\/|fetch\(|FILE:HERE|DATA:HERE|FUNCTIONS:HERE|CHRONOLOGY:HERE|COMPARISONS:HERE/);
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
      assert.match(text,/Did local learning improve accuracy/);
      assert.equal(model.alternatives.length,model.neural?4:7);
      for (const {row,estimate} of model.alternatives) {
        assert.ok(estimate.every(Number.isFinite));
        assert.ok(estimate[1]<=estimate[2]);
        assert.ok(estimate[3]<=estimate[4]);
        assert.equal(row.n,model.full.n);
      }
      assert.doesNotMatch(text,/Infinity|NaN|undefined|null/);
      assert.equal(model.current.wrong_replay,0);
      assert.ok(model.rows.every((v,i,a)=>!i||v.row.definite>=a[i-1].row.definite));
      assert.ok(model.rows.every(v=>v.row.n===model.full.n));
      assert.equal(model.full.ambiguous,0);
      tests++;
    }
  assert.equal(tests,1152);
});

test("shipped HTML connects the actual selects, budget restrictions and receipt", async () => {
  const html=readFileSync(new URL("../downloads/evaluation.html",import.meta.url),"utf8");
  const code=html.match(/<script type="module">([\s\S]+?)<\/script>/)[1];
  const elements = {
    record: {textContent: html.match(/<script id="record" type="application\/json">([^<]+)<\/script>/)[1]},
    study: {innerHTML:""},
    digest: {textContent:""},
    weight: {value:"100", addEventListener(kind,fn) {assert.equal(kind,"input"); this.input=fn}},
    credit: {textContent:""},
    tally: {innerHTML:""},
    breakdown: {innerHTML:""}
  };
  const selectors=Array.from(html.matchAll(/<select id="([^"]+)">([\s\S]+?)<\/select>/g), ([,id,list]) => {
    const options = Array.from(list.matchAll(/<option value="([^"]+)"/g), match=>({value:match[1]}));
    const field = {id, options, value:options[0].value, addEventListener(type,fn) {
      assert.equal(type,"change");
      this.change=fn;
    }};
    elements[id]=field;
    return field;
  });
  assert.deepEqual(selectors.map(x=>x.id),["task","intervention","reader","budget","method"]);
  const original=globalThis.document;
  try {
    globalThis.document={
      getElementById: key => elements[key],
      querySelectorAll: selector => {
        assert.equal(selector,"select");
        return selectors;
      }
    };
    await import("data:text/javascript;base64," + Buffer.from(code).toString("base64"));
    const choose=(key,value)=>{
      const f=elements[key];
      assert.equal(Boolean(f.disabled),false);
      assert.ok(f.options.some(x=>x.value===value&&!x.disabled));
      f.value=value;
      f.change();
    };
    assert.equal(elements.digest.textContent, JSON.parse(elements.record.textContent).digest);
    assert.equal(elements.credit.textContent,"1.00");
    assert.match(elements.tally.innerHTML,/\+6\.45/);
    assert.match(elements.breakdown.innerHTML,/0\.371/);
    assert.match(elements.breakdown.innerHTML,/588 matched/);
    elements.weight.value = "0";
    elements.weight.input();
    assert.equal(elements.credit.textContent,"0.00");
    assert.match(elements.tally.innerHTML,/−3\.80/);
    assert.match(elements.tally.innerHTML,/\+14\.81/);
    assert.equal(elements.method.disabled,true);
    assert.match(elements.study.innerHTML,/Schema|SGD/);
    choose("task","studio");
    choose("intervention","uncited");
    choose("budget","2");
    choose("method","margin");
    choose("reader","qwen");
    assert.equal(elements.intervention.value,"random");
    assert.equal(elements.intervention.disabled,true);
    assert.equal(elements.budget.value,"4");
    assert.equal(elements.method.value,"terminal");
    assert.match(elements.study.innerHTML,/128 decisions/);
    choose("reader","first");
    choose("method","one_step");
    assert.match(elements.study.innerHTML,/6,400 decisions/);
    assert.match(elements.study.innerHTML,/91\.2%/);
    assert.match(elements.study.innerHTML,/Ridge regression/);
    assert.match(elements.study.innerHTML,/−1\.55/);
    choose("budget","0");
    assert.equal(elements.method.disabled,true);
    assert.match(elements.study.innerHTML,/57\.3%/);
  } finally {
    if(original===undefined) delete globalThis.document;
    else globalThis.document=original;
  }
});

test("all 101 weights use recorded correct counts and preserve paired comparisons", () => {
  const html=readFileSync(new URL("../downloads/evaluation.html",import.meta.url),"utf8");
  const data=JSON.parse(html.match(/<script id="record" type="application\/json">([^<]+)<\/script>/)[1]);
  assert.match(html,/id="check-switch".*aria-controls="checks"/);
  assert.match(html,/id="weight" type="range" min="0" max="100" step="1"/);
  assert.match(html,/#check-switch:checked~#primary,#check-switch:checked~#chronology\{display:none\}/);
  for(const bad of [-1,Infinity,NaN,1.01,"1"])assert.throws(()=>weighted(data,bad),RangeError);
  for(let n=0;n<=100;n++) {
    const value=weighted(data,n/100);
    assert.equal(value.length,tasks.length);
    for(const item of value) {
      const count=key=>data.numbers[item.task+"/random/first/"+key];
      const score=x=>(x.useful*(100-n)+n*x.correct)/(100*x.n);
      assert.ok(Math.abs(item.rate-(score(count("fresh"))-score(count("supervised"))))<1e-9);
      if(item.task==="sgd")assert.equal(item.rate>0,n>=38);
    }
    assert.doesNotMatch(chart(data,n/100),/NaN|undefined|Infinity/);
  }
  const result=checks(data);
  assert.match(result,/−304/);
  assert.match(result,/\+820/);
  assert.match(result,/−20\.71/);
  assert.match(result,/−26\.88/);
  assert.doesNotMatch(result,/NaN|undefined|Infinity/);
});

test("dated orders use their own denominator, fixed result digest and selection", () => {
  const read = name => readFileSync(new URL("../"+name, import.meta.url),"utf8");
  const html=read("downloads/evaluation.html");
  const data=JSON.parse(read("evidence/retail.json"));
  const block=html.split('id="chronology"')[1].split("</main>")[0];
  assert.ok(block.includes(data.training.result));
  assert.ok(block.includes(data.counts.later_items.toLocaleString("en-US")+" later product requests"));
  assert.match(block,/same item and quantity still present/);
  assert.doesNotMatch(block,/null|undefined|NaN|<script/);
  assert.ok(html.includes('#date-switch:checked~#primary{display:none}'));
  assert.ok(html.includes('name="study" checked aria-controls="primary"'));
  assert.ok(html.includes('name="study" aria-controls="chronology"'));
  const rows=read("evidence/retail.csv").split(/\r?\n/);
  for(const metric of ["gain","known","accuracy_product_mode","accuracy_consistent"]) {
    const fields=rows.find(row=>row.startsWith(metric+",")).split(",");
    const expected=(Number(fields[2])*100).toFixed(2);
    assert.ok(block.includes(expected));
  }
});


test("the paired study tab distinguishes approval effects from shared evidence costs", () => {
  const html=readFileSync(new URL("../downloads/evaluation.html",import.meta.url),"utf8");
  const checks=html.split('id="checks"')[1].split('id="chronology"')[0];
  assert.match(checks,/What did validation change/);
  assert.match(checks,/How many judgments could be shared/);
  assert.match(checks,/Returning customers/);
  assert.match(checks,/−0\.03/);
  assert.match(checks,/4,262<\/td><td>712<\/td><td>684<\/td><td>8/);
  assert.doesNotMatch(checks,/NaN|undefined|Infinity/);
});
