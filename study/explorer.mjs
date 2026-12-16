// All values come from the companion CSVs. No source data, model or browser storage.
export function percentage(n, d) {
  return d ? (100 * n / d).toFixed(1) + "%" : "—";
}

export function categories(x) {
  const keys = ["Right value", "Right decline", "Wrong value", "Missed value", "Unresolved"];
  const values = [x.useful, x.correct - x.useful, x.wrong_value,
                  x.declined - (x.correct - x.useful), x.ambiguous];
  if (!values.every(v => Number.isInteger(v) && v >= 0) ||
      values.reduce((a, b) => a + b, 0) !== x.n) {
    throw new Error("Outcomes do not partition the requests");
  }
  return keys.map((name, i) => ({name, count: values[i], rate: percentage(values[i], x.n)}));
}

export function select(data, requested) {
  const {task, reader} = requested;
  const neural = reader === "qwen";
  const intervention = neural ? "random" : requested.intervention;
  const method = neural && !["terminal", "uniform"].includes(requested.method) ?
                 "terminal" : requested.method;
  const budget = neural && requested.budget > 0 ? 4 : Number(requested.budget);
  const base = task + "/" + intervention + "/";
  const action = name => data.numbers[base + reader + "/" + name];
  const rows = (neural ? [0,4] : [0,1,2,4]).map(cap => {
    const row = action(cap ? method + "_" + cap : "consistent");
    const spent = cap === 0 ? 0 : neural ? null : data.acquisition[base + method + "/" + cap];
    if (!row || !row.n || (spent !== null && !(spent <= cap))) throw new Error("Missing cell");
    return {cap, spent, row};
  });
  const current = rows.find(v => v.cap === budget).row;
  const strategies = [
    ["Retain old policy", "retain_diff", "retain"],
    ["Drop invalid labels", "direct_diff", "direct"],
    ["Refresh citations", "cited_diff", "cited"],
    ["Refresh tested pairs", "tested_diff", "tested"]
  ].map(([name, key, policy]) => {
    const [wrong, n] = data.policies[base + key];
    const decisions = action(policy);
    return {name, wrong, n, decisions};
  });
  const alternatives = [
    ["Supervised prior","supervised"], ["Retain old rule","retain"],
    ["One global rule","fixed_harness"], ["Fixed proposer","fixed_proposer"],
    ["One-pass update","one_pass"], ["Ridge regression","ridge"], ["Raw-history BM25","bm25"]
  ].flatMap(([name,key])=>{
    const estimate=data.contrasts[base+reader+"/"+key];
    if (!estimate) return [];
    const row=action(key), ref=action("fresh");
    if (row.n!==ref.n || Math.abs((ref.correct-row.correct)/ref.n-estimate[0])>1e-7) {
      throw new Error("Invalid paired estimate");
    }
    return [{name,row,estimate}];
  });
  return {task, reader, intervention, neural, method, budget, current, rows, strategies, alternatives,
          full: action("fresh"), prior: action("supervised"), unique: action("unique_policy"),
          nonempty: data.policies[base+"nonempty"], uncertain: data.policies[base+"ambiguous"],
          cpu: ["lists","query","suffix","fresh"].map(k => data.clock[base+k])};
}

function interval(x, key) {
  return "[" + (100*x[key+"_lo"]).toFixed(1) + ", " + (100*x[key+"_hi"]).toFixed(1) + "]";
}

function bar(row) {
  return '<div class="bar" role="img" aria-label="' +
    categories(row).map(k => k.name + " " + k.rate).join(", ") + '">' +
    categories(row).map((k,i) => '<span class="c'+i+'" style="width:'+100*k.count/row.n+'%"></span>').join("") +
    '</div>';
}

function summary(label, value, sub) {
  return '<article><h3>'+label+'</h3><strong>'+value+'</strong><p>'+sub+'</p></article>';
}

function points(v) {
  return Math.abs(v)<.00005 ? "0.00" : (v>0 ? "+" : "−") + (100*Math.abs(v)).toFixed(2);
}

function subgroups(data) {
  return ["clinc", "bank", "sgd", "studio"].map(task => {
    const prior = data.numbers[task+"/random/first/supervised"];
    const after = data.numbers[task+"/random/first/fresh"];
    if (after.n !== prior.n || after.empty_target !== prior.empty_target)
      throw new Error("Unpaired target sets");
    const values = after.useful - prior.useful;
    const declines = after.correct - prior.correct - values;
    const recall = data.checks[task+"/useful_recall"];
    if (Math.abs(values/(after.n - after.empty_target) - recall[0]) > 1e-7)
      throw new Error("Incorrect recall contrast");
    return {task, name: data.names[task], n: after.n, values, declines, recall};
  });
}

export function weighted(data, fraction) {
  if (!Number.isFinite(fraction) || fraction < 0 || fraction > 1)
    throw new RangeError("Credit must lie between zero and one");
  return subgroups(data).map(item => ({
    ...item, rate: (item.values + fraction * item.declines) / item.n
  }));
}

export function chart(data, fraction) {
  const bound = 0.25;
  const bars = weighted(data, fraction).map(({name,rate})=>{
    const change = rate * 50 / bound;
    if (Math.abs(change)>50) throw new RangeError("Chart overflow");
    const side = rate < 0 ? "down" : "up";
    return '<div><span>'+name+'</span><div aria-hidden="true" class="track"><span class="'+side+
      '" style="left:'+(50+Math.min(0,change))+'%;width:'+Math.abs(change)+
      '%"></span></div><b>'+points(rate)+'</b></div>';
  }).join("");
  return '<div class="axis" aria-hidden="true"><i></i><span><em>−25</em><em>0</em><em>+25</em></span></div>'+bars;
}

export function checks(data) {
  const ci = ([x,lo,hi])=>points(x)+' <small>['+points(lo)+', '+points(hi)+']</small>';
  const count = n => (n<0 ? "−" : n>0 ? "+" : "") + Math.abs(n);
  const group = subgroups(data);
  const details = group.map(({name,n,values,declines,recall})=>
    '<tr><th scope="row">'+name+'</th><td>'+n.toLocaleString("en-US")+'</td><td>'+count(values)+
    '</td><td>'+count(declines)+'</td><td>'+ci(recall)+'</td></tr>').join("");
  const speakers = group.map(({task,name,n})=>{
    const get = key => data.checks[task+"/"+key];
    const top = get("top_full")[0], qwen = get("qwen_full")[0];
    if (Math.abs(qwen - top - get("reader_change")[0]) > 1e-7)
      throw new Error("Incorrect matched reader difference");
    return '<tr><th scope="row">'+name+'</th><td>'+data.numbers[task+"/random/qwen/fresh"].n+'</td>'+
      '<td>'+percentage(top,1)+'</td><td>'+percentage(qwen,1)+'</td><td>'+ci(get("reader_change"))+
      '</td><td>'+ci(get("gain_change"))+'</td></tr>';
  }).join("");
  const s = group.find(x=>x.task==="sgd");
  const flip = (-s.values / s.declines).toFixed(3);
  return '<section class="panel"><h2>Where did the extra correct decisions come from?</h2>'+
    '<p>On dialogue slots, more correct declines outweighed a drop in correct values. The ranking reverses below '+
    flip+' credit per correct decline. Print orders gained on both counts.</p>'+
    '<div class="scroll" tabindex="0" role="region" aria-label="Breakdown of correct decisions"><table><thead><tr>'+
    '<th scope="col">Task</th><th scope="col">Decisions</th><th scope="col">Correct values Δ</th>'+
    '<th scope="col">Correct declines Δ</th><th scope="col">Useful recall Δ, points [95%]</th>'+
    '</tr></thead><tbody>'+details+'</tbody></table></div>'+
    '<p class="foot">Δ means adapted minus prior. Counts include all five orderings. Useful recall counts correct nonempty values per 100 nonempty targets. The slider changes only the chart above.</p></section>'+
    '<section class="panel"><h2>Does the answer reader matter?</h2>'+
    '<p>Both readers received the same ranked lists on 588 matched requests. Top takes the first result. Qwen3-0.6B selects a value or declines. Both use the frozen policies.</p>'+
    '<div class="scroll" tabindex="0" role="region" aria-label="Matched reader scores"><table><thead><tr>'+
    '<th scope="col">Task</th><th scope="col">Requests</th><th scope="col">Top</th><th scope="col">Qwen</th>'+
    '<th scope="col">Qwen minus Top [95%]</th><th scope="col">Change in gain [95%]</th>'+
    '</tr></thead><tbody>'+speakers+'</tbody></table></div>'+
    '<p class="foot">Top and Qwen show accuracy with full feedback. Gain measures the difference from the starting policy with that same reader. Change in gain subtracts the Top gain from the Qwen gain. All differences use percentage points. Intervals resample history clusters at seed 11. Each history contributes four requests. The extra cases selected for disagreements are excluded.</p></section>';
}

function learning(view) {
  const bound = Math.max(.05,Math.ceil(20*Math.max(...view.alternatives.flatMap(
    v=>v.estimate.slice(0,3).map(Math.abs))))/20);
  const coordinate = value => 50+50*value/bound;
  const rows = view.alternatives.map(({name, row, estimate})=>{
    const [delta,lo,hi,seedLo,seedHi]=estimate;
    const band = '<div class="range" aria-hidden="true"><i style="left:'+coordinate(lo)+
      '%;width:'+Math.max(0,coordinate(hi)-coordinate(lo))+'%"></i>'+
      '<b style="left:'+coordinate(delta)+'%"></b></div>';
    return '<tr><th scope="row">'+name+'</th><td>'+percentage(row.correct,row.n)+
      '</td><td>'+band+'</td><td>'+points(delta)+' <small>['+points(lo)+', '+points(hi)+']</small></td>'+
      '<td>'+(view.neural?"—":points(seedLo)+" to "+points(seedHi))+'</td></tr>';
  }).join("");
  return '<section class="panel"><h2>Did local learning improve accuracy?</h2>'+
    '<p>The sequential policy with all validation labels scored <b>'+
    percentage(view.full.correct,view.full.n)+'</b>. Each difference subtracts the alternative’s accuracy from that score. Positive values favor the sequential policy.</p>'+
    '<div class="scroll" tabindex="0" role="region" aria-label="Paired accuracy differences"><table>'+
    '<thead><tr><th>Alternative</th><th>Accuracy</th><th class="scale"><span>−'+Math.round(100*bound)+
    '</span><span>0</span><span>+'+Math.round(100*bound)+'</span></th><th>Difference [95% interval]</th><th>Range across seeds</th></tr></thead>'+
    '<tbody>'+rows+'</tbody></table></div>'+
    '<p class="foot">Points and bars show paired accuracy gaps and 95% bootstrap intervals in percentage points. '+
    'The vertical line is zero. This comparison uses the full-feedback runs regardless of the selected audit budget. '+
    (view.neural?"Only available language-reader comparisons are shown. There is one seed.":"The range gives the smallest and largest paired differences over five seeds.")+
    '</p></section>';
}

export function render(data, view) {
  const x = view.current;
  const fmt = n => n.toLocaleString("en-US");
  const pct = percentage;
  const buckets = categories(x);
  const full = categories(view.full);
  const meta = view.neural ? "Seed 11 · four preselected queries per history · random withdrawal" :
      "Five orderings per history · forty queries shared across orderings";
  const subgroup = view.neural ?
      "The language reader uses a smaller sample. It supports uniform withdrawal and the zero and four-label caps shown here. Enriched requests are excluded." :
      "The same forty queries are reused for each order of a history. The paired intervals account for shared queries.";
  const actionRows = view.rows.map(({cap, spent, row}) =>
    '<tr class="'+(cap===view.budget?'active':'')+'"><th scope="row">'+cap+'</th><td>'+
    (spent===null?"—":spent.toFixed(2))+'</td><td>'+pct(row.definite,row.n)+
    ' <small>'+interval(row,"coverage")+'</small></td><td>'+pct(row.correct,row.n)+
    ' <small>'+interval(row,"accuracy")+'</small></td><td>'+fmt(row.wrong_replay)+'</td></tr>').join("");
  const policyRows = view.strategies.map(v =>
    '<tr><th scope="row">'+v.name+'</th><td>'+v.wrong+' / '+v.n+
    '</td><td>'+pct(v.wrong,v.n)+'</td><td>'+(v.decisions ?
    pct(v.decisions.wrong_replay,v.decisions.n) : "—")+'</td></tr>').join("");
  return '<div class="context"><b>'+data.names[view.task]+' · '+fmt(x.n)+' decisions</b><span>'+meta+'</span></div>'+
    '<section class="metrics">'+
    summary("Identified",pct(x.definite,x.n),fmt(x.definite)+" unanimous decisions, including declines")+
    summary("Task accuracy",pct(x.correct,x.n),fmt(x.correct)+" match the task label")+
    summary("Agreed but wrong",fmt(x.definite-x.correct),"Among the "+fmt(x.definite)+" identified decisions")+
    summary("Retention",pct(x.kept,x.kept_base),fmt(x.kept)+" of "+fmt(x.kept_base)+" eligible previous answers")+
    '</section><section class="panel"><h2>How the requests ended</h2>'+
    '<p>Every compatible policy must agree to identify an answer. An identified answer can still be wrong.</p>'+
    '<div class="barblock"><h3>Your budget</h3>'+bar(x)+'<h3>All development labels revealed</h3>'+bar(view.full)+'</div>'+
    '<div class="legend">'+buckets.map((v,i) => '<div><i class="c'+i+'"></i>'+v.name+
      '<b>'+v.rate+'</b><small>Full feedback &nbsp; '+full[i].rate+'</small></div>').join("")+'</div>'+
    '<p class="foot">Emitted without live evidence &nbsp; <b>'+x.no_source+'</b> &nbsp; · &nbsp; Emitted a value when the target was empty &nbsp; <b>'+
      x.false_recall+' / '+x.empty_target+'</b> &nbsp; · &nbsp; Unadapted prior accuracy &nbsp; <b>'+pct(view.prior.correct,view.prior.n)+'</b></p></section>'+
    '<section class="panel"><h2>What more judgments buy</h2><p>The cap applies once per history and ordering. The service stops early when the policy is resolved.</p>'+
    '<div class="scroll"><table><thead><tr><th>Label cap</th><th>Mean spent</th><th>Identified</th><th>Accuracy</th><th>Replay errors</th></tr></thead><tbody>'+actionRows+'</tbody></table></div>'+
    '<p class="foot">Brackets give 95% paired bootstrap intervals in percent. Replay errors count identified outputs that disagree with complete retraining. '+subgroup+'</p></section>'+
    learning(view)+
    '<section class="panel"><h2>When a shortcut keeps the wrong policy</h2>'+
    '<p>Using full feedback, compare each repair with training from the surviving inputs. All methods use the current evidence at serving time.</p>'+
    '<div class="scroll"><table><thead><tr><th>Shortcut</th><th>Different policies</th><th>Policy rate</th><th>Different answers</th></tr></thead><tbody>'+policyRows+'</tbody></table></div>'+
    '<p class="foot">Policy counts cover all five seeds. '+view.nonempty[0]+' of '+view.nonempty[1]+
    ' interventions withdrew at least one source. With only logged outcomes, '+view.uncertain[0]+' cases left more than one possible policy. A dash denotes an unavailable comparison.</p></section>'+
    '<section class="panel"><h2>CPU cost of a repair</h2><p>Mean milliseconds per intervention across five seeds. The common ledger copy is excluded.</p>'+
    '<div class="clocks">'+view.cpu.map((v,i) => '<div><b>'+["Affected lists","Affected queries","Later suffix","Fresh training"][i]+'</b><span>'+v.toFixed(2)+' ms</span></div>').join("")+'</div></section>';
}
