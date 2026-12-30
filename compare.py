import copy, json, sqlite3, subprocess
from pathlib import Path

def read(name):
    return Path(name).read_text(encoding="utf8")

db = sqlite3.connect(":memory:")
sql = read("report.sql")
sample = json.loads(read("sample.json"))
expected = []
for line in read("expected.txt").splitlines():
    i,s,p,q,o,l,a,h = line.split()
    expected.append([int(i),s,int(p),int(q),o,int(l),a,None if h=="-" else h])

def score(rows, truth):
    false = miss = holds = errors = 0
    assert len(rows)==len(truth)
    for r,t in zip(rows,truth):
        assert r[0]==t[0]
        false += r[1]=="closed" and t[1]!="closed"
        miss += r[1]!="closed" and t[1]=="closed"
        holds += r[1] in ("conflict","ambiguous","mismatch","sources","over") and r[1]!=t[1] and t[1] not in ("conflict","ambiguous","mismatch","sources","over")
        errors += r!=t
    return false,miss,holds,errors

def compare(d,truth,show=False):
    raw=json.dumps(d)
    app=json.loads(subprocess.check_output(["node","test.js","--stdin"],input=raw,text=True))
    report=[list(row) for row in db.execute(sql,{"doc":raw})]
    if show:
        print("Case  Expected    Desk        SQL         Confirmed/Pending cents | Owner | Due | Authority | Offer (Desk)")
        for t,x,y in zip(truth,app,report):
            print(f"{t[0]}  {t[1]:11} {x[1]:11} {y[1]:11}",*x[2:])
    for name,rows in [("Desk",app),("SQL",report)]:
        metrics=score(rows,truth)
        if show:
            print(name,"false closures / missed closures / avoidable holds / all row errors",metrics)
        assert rows==truth, (name,[(x,t) for x,t in zip(rows,truth) if x!=t])

if __name__=="__main__":
    def control(claim, status, paid=0, source="fresh"):
        doc={"version":1,"synthetic":True,"cases":[[1,555,4000,24,source,"active"]],"events":[]}
        if claim is not None:
            doc["events"]=[[1,"message",1],[2,"receipt",claim,555,"north",1234,"CAD",4000,1,"success"]]
        compare(doc,[[1,status,paid,0,"Lead",0,"active",None]])
    control(0,"ambiguous")
    control(1,"closed",4000)
    control(None,"open")
    control(1,"sources",4000,"stale")
    shared={"version":1,"synthetic":True,
            "cases":[[i,555,4000,24,"fresh","active"] for i in (1,2)],
            "events":[[i,"receipt",i,555,"north",1234,"CAD",4000,i,"success"] for i in (1,2)]}
    raw=json.dumps(shared)
    assert not db.execute(sql,{"doc":raw}).fetchall()
    rejected=subprocess.run(["node","test.js","--stdin"],input=raw,text=True,capture_output=True)
    assert rejected.returncode and "Invalid or conflicting synthetic record" in rejected.stderr
    print("Four single-case controls and cross-claim rejection passed")
    owners={"version":1,"synthetic":True,"cases":[[1,555,4000,24,"fresh","active"]],"events":[]}
    for kind,person,owner,offer in [
        ("offer","Sol","Lead","Sol"),("decline","Sol","Lead",None),
        ("offer","Mina","Lead","Mina"),("accept","Mina","Mina",None)]:
        owners["events"].append([len(owners["events"])+1,kind,1,person])
        compare(owners,[[1,"open",0,0,owner,0,"active",offer]])
    print("Four ownership snapshots passed")
    assert len(expected)==len(sample["cases"])==21
    compare(sample,expected,True)
    d=copy.deepcopy(sample)
    events=d["events"]
    def add(*args):
        events.append([len(events)+1,*args])
    add(*events[1][1:])
    events.append(events[1])
    events.reverse()
    d["cases"].reverse()
    compare(d,expected)
    d=copy.deepcopy(sample)
    events=d["events"]
    add("tick",24)
    add("accept",1842,"Mina")
    add("receipt",1842,1842,"north",18421,"CAD",3000,2,"success")
    add("receipt",1844,1844,"north",18440,"CAD",3000,2,"success")
    add("receipt",1849,1849,"north",18490,"CAD",3000,2,"failure")
    add("receipt",1847,1847,"north",18470,"CAD",3000,2,"failure")
    truth=copy.deepcopy(expected)
    for row in truth:
        row[5]=1
    truth[0]=[1842,"closed",8000,0,"Mina",1,"active",None]
    truth[2][1:3]=["closed",3000]
    truth[7][1:4]=["failed",0,0]
    truth[5][1:3]=["conflict",0]
    compare(d,truth)
    broken=copy.deepcopy(expected)
    broken[0][1]="closed"
    broken[5][1]="sources"
    assert score(broken,expected)==(1,1,1,2)
    print("Duplicate, reverse order, late receipt, handoff, reopening and scorer checks passed")
    trial=json.loads(read("trial.json"))
    frozen=json.loads(read("trial-key.json"))
    compare(trial,[row[:8] for row in frozen])
    print("Eight timed cases matched frozen rows in Desk and SQLite")
    # Generate a scoped comparison note only after both engines pass.
    path=Path("dist/index.html")
    html=read(path)
    note=f"""<details><summary>Desk vs SQLite · {len(expected)} original examples</summary>
    <p>Both matched every frozen answer. Each had zero false closures, missed closures or avoidable holds. Both kept #1842 open for the pending C$30. Both closed it after the simulated success arrived at the deadline.</p>
    <p>Separate checks covered order-only evidence, explicit linkage, missing execution, stale sources, conflicting claim links and four ownership snapshots. Offline build test only. Current edits and imports are outside this comparison. This tie provides no evidence of a speed or cost advantage.</p></details>"""
    if "<!--comparison-->" in html:
        path.write_text(html.replace("<!--comparison-->",note),encoding="utf8",newline="")
