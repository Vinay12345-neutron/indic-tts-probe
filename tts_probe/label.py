"""Build a blind listening page: shuffled clips with the tag, model and scores hidden."""
import base64
import json
import random

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width"><title>Blind listening</title><style>
body{font:16px/1.5 system-ui;max-width:46rem;margin:2rem auto;padding:0 1rem;color-scheme:light dark}
fieldset{margin:1rem 0;border:1px solid #8888;border-radius:8px}label{margin-right:1rem;white-space:nowrap}
audio{width:100%}input[type=text]{width:100%;font:inherit;box-sizing:border-box}button{font:inherit;padding:.5rem 1rem}
</style><h1>Blind listening</h1>
<p>Judge only what you hear. Answers are kept in this browser until you save them.</p>
<form id="f"></form><p id="n" role="status"></p><button id="s">Save answers</button>
<script>const D=__DATA__,K="blind-"+D.batch,f=document.getElementById("f"),A=JSON.parse(localStorage[K]||"{}");
D.clips.forEach((c,i)=>{const b=document.createElement("fieldset"),l=document.createElement("legend");
l.textContent="Clip "+(i+1);b.append(l);if(c.text){const t=document.createElement("p");t.textContent=c.text;b.append(t)}const a=document.createElement("audio");a.controls=true;
a.src="data:audio/wav;base64,"+c.audio;b.append(a);
for(const[q,o]of Object.entries(D.questions)){const p=document.createElement("p");p.append(q+": ");
if(!o){const t=document.createElement("input");t.type="text";t.name=c.id+"|"+q;t.setAttribute("aria-label",q);
t.value=A[t.name]||"";p.append(t)}
else o.forEach(v=>{const w=document.createElement("label"),r=document.createElement("input");r.type="radio";
r.name=c.id+"|"+q;r.value=v;r.checked=A[r.name]===v;w.append(r," "+v);p.append(w)});b.append(p)}f.append(b)});
const need=D.clips.length*Object.values(D.questions).filter(Boolean).length;
function count(){const n=Object.keys(A).filter(k=>D.questions[k.split("|")[1]]&&A[k]).length;
document.getElementById("n").textContent=n+" of "+need+" answered"}
f.oninput=e=>{A[e.target.name]=e.target.value;localStorage[K]=JSON.stringify(A);count()};count();
f.onsubmit=e=>e.preventDefault();
document.getElementById("s").onclick=()=>{const u=URL.createObjectURL(new Blob([JSON.stringify({batch:D.batch,answers:A},null,2)]));
const a=document.createElement("a");a.href=u;a.download="answers-"+D.batch+".json";a.click()}</script></html>"""


def build(items, questions, folder, batch, seed=None):
    """items: (key, wav path, text to show or None). Writes the page, and a separate key file to unblind it later."""
    items = list(items)
    random.Random(seed).shuffle(items)
    ids = [f"c{i:03}" for i in range(1, len(items) + 1)]
    clips = [{"id": i, "text": text, "audio": base64.b64encode(wav.read_bytes()).decode()}
             for i, (_, wav, text) in zip(ids, items)]
    data = json.dumps({"batch": batch, "questions": questions, "clips": clips},
                      ensure_ascii=False).replace("<", "\\u003c")
    folder.mkdir(parents=True, exist_ok=True)
    page, key = folder / f"{batch}.html", folder / f"{batch}.key.json"
    if key.exists():
        raise FileExistsError(f"{key.name} exists; reshuffling would break saved answers")
    page.write_text(PAGE.replace("__DATA__", data), encoding="utf-8")
    key.write_text(json.dumps(dict(zip(ids, (k for k, _, _ in items))), indent=2), encoding="utf-8")
    return page
