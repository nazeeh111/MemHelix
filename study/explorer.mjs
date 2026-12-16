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
