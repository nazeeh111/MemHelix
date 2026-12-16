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
  return {task, reader, intervention, neural, method, budget, current, rows, strategies,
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
    '<p class="foot">No surviving source &nbsp; <b>'+x.no_source+'</b> &nbsp; · &nbsp; Emitted a value when the target was empty &nbsp; <b>'+
      x.false_recall+' / '+x.empty_target+'</b> &nbsp; · &nbsp; Unadapted prior accuracy &nbsp; <b>'+pct(view.prior.correct,view.prior.n)+'</b></p></section>'+
    '<section class="panel"><h2>What more judgments buy</h2><p>The cap applies once per history and ordering. The service stops early when the policy is resolved.</p>'+
    '<div class="scroll"><table><thead><tr><th>Label cap</th><th>Mean spent</th><th>Identified</th><th>Accuracy</th><th>Replay errors</th></tr></thead><tbody>'+actionRows+'</tbody></table></div>'+
    '<p class="foot">Brackets give 95% paired bootstrap intervals in percent. Replay errors count identified outputs that disagree with complete retraining. '+subgroup+'</p></section>'+
    '<section class="panel"><h2>When a shortcut keeps the wrong policy</h2>'+
    '<p>Using full feedback, compare each repair with training from the surviving inputs. All methods use the current evidence at serving time.</p>'+
    '<div class="scroll"><table><thead><tr><th>Shortcut</th><th>Different policies</th><th>Policy rate</th><th>Different answers</th></tr></thead><tbody>'+policyRows+'</tbody></table></div>'+
    '<p class="foot">Policy counts cover all five seeds. '+view.nonempty[0]+' of '+view.nonempty[1]+
    ' interventions withdrew at least one source. With only logged outcomes, '+view.uncertain[0]+' cases left more than one possible policy. A dash denotes an unavailable comparison.</p></section>'+
    '<section class="panel"><h2>CPU cost of a repair</h2><p>Mean milliseconds per intervention across five seeds. The common ledger copy is excluded.</p>'+
    '<div class="clocks">'+view.cpu.map((v,i) => '<div><b>'+["Affected lists","Affected queries","Later suffix","Fresh training"][i]+'</b><span>'+v.toFixed(2)+' ms</span></div>').join("")+'</div></section>';
}
