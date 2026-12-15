"""Record a portable inspector walkthrough using only the built-in generated example."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from .receipts import receipt
from .store import Memory
from .trials import decisions


def walkthrough(path):
    from .demo import demo

    output = Path(path)
    if output.exists():
        raise ValueError("preview needs a new path")
    with tempfile.TemporaryDirectory() as folder:
        database = Path(folder) / "demo.sqlite"
        results = demo(database)
        with Memory(database) as store:
            items = store.list()
            questions = [r["question"] for r in results["answers"]] + ["Harbor reimbursement?"]
            data = {
                "list": items,
                "revisions": store.revisions(),
                "storage": store.storage(),
                "trials": decisions(),
                "receipt": {
                    s["id"]: receipt(store, s["id"]) for s in items if s["kind"] == "task"
                },
                "inspect": {s["id"]: store.inspect(s["id"], raw=True) for s in items},
                "ask": {
                    r: {q: store.ask(q, reader=r) for q in questions}
                    for r in ("linear", "quadratic")
                },
            }
    html = Path(__file__).with_name("inspector.html").read_text()
    start = html.index("// Begin live transport")
    end = html.index("// End live transport", start) + len("// End live transport")
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":")).replace("<", r"\u003c")
    script = (
        "const recorded = "
        + payload
        + ";\n"
        + """
const chooser=node('select');chooser.id='query';chooser.setAttribute('aria-label','Recorded question');
for(const q of Object.keys(recorded.ask.linear)){
  const option=node('option',q);option.value=q;chooser.append(option);
}
$('query').replaceWith(chooser);chooser.style.flex='1';chooser.style.minWidth='0';
$('refresh').textContent='Reset view';
async function api(name,args={}){
  if(name==='inspect'||name==='receipt')return recorded[name][args.uid];
  if(name==='ask')return recorded.ask[args.reader][args.question];
  return recorded[name];
}
"""
    )
    html = (html[:start] + script + html[end:]).replace(
        "Local memory", "Recorded demo · generated evidence"
    )
    html = html.replace("$('query').value='';", "$('query').selectedIndex=0;")
    html = html.replace("<h1>Revision inspector</h1>", "<h1>Recorded migration</h1>")
    html = html.replace(
        "grid-template-columns:1fr auto}input{grid-column:",
        "grid-template-columns:1fr auto}#query,input{grid-column:",
    )
    with output.open("x", encoding="utf-8") as dest:
        dest.write(html)
    return str(output)
