const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict')
const read=f=>fs.readFileSync(f,'utf8')
const js=read('dist/index.html').split('<script>')[1].split('</script>')[0]
assert(js.includes(read('engine.js')))
const elements={},saved=new Map()
class Element{
 children=[]
 get childElementCount(){return this.children.length}
 value=''
 get valueAsNumber(){return Number(this.value)}
 append(x){this.children.push(x)}
 replaceChildren(){this.children=[]}
 setAttribute(){}
}
const makeContext=()=>vm.createContext({document:{getElementById:id=>elements[id]??=new Element(),createElement:()=>new Element()},localStorage:{getItem:k=>saved.get(k),setItem:(k,v)=>saved.set(k,v)},confirm:()=>true,innerWidth:900})
let context=makeContext()
const run=s=>vm.runInContext(s,context)
run(js)
const sample=JSON.parse(read('sample.json'))
assert.deepEqual(JSON.parse(run('JSON.stringify(seed)')),sample)
if(process.argv.includes('--stdin')){
 const d=run('decode')(fs.readFileSync(0,'utf8'))
 console.log(JSON.stringify(d.rows.map(c=>[c.id,c.status,c.paid,c.pending,c.owner,+c.late,c.authority,c.offer]).sort((a,b)=>a[0]-b[0])))
}else{
const click=t=>{
 function find(x){return x.textContent===t?x:x.children.map(find).find(Boolean)}
 find(elements.detail).onclick()
}
const first=()=>run('view.rows[0]')
assert.match(elements.roi.textContent,/14,100/)
elements.filter.value='Working';elements.search.value='1842';elements.search.oninput()
assert.equal(elements.list.children.length,1)
click('Accept as Mina');assert.equal(first().owner,'Mina')
elements.tick.onclick();assert(first().late);assert.equal(first().status,'pending')
click('Simulate success');assert.equal(first().paid,8000);assert.equal(first().status,'closed')
assert.equal(elements.list.children[0].textContent,'No matching cases')
assert.equal(run('decode')([...saved.values()][0]).rows[0].status,'closed')
elements.reset.onclick();click('Simulate failure');assert.equal(first().status,'failed')
run('selected=1844;render()');click('Simulate success');assert.equal(run('view.rows[2].status'),'closed')
const decode=run('decode')
for(const raw of ['{','null','{"version":1,'+JSON.stringify(sample).slice(1),JSON.stringify(sample).replace('8000','8000.0000000000001')])assert.throws(()=>decode(raw))
for(const edit of [
 d=>d.synthetic=false,d=>d.version=2,d=>d.cases.push(d.cases[0]),
 d=>d.cases[0][2]=-1,d=>d.cases[0][2]=1e15,d=>d.cases[0][2]=0.4,
 d=>d.events[1][9]='approved',d=>d.events[1][8]=2,d=>d.events[1][2]=1843,
 d=>d.events[3][1]='accept',d=>d.events[0][1]='<script>',
 d=>d.events.push([1,'message',1843]),
 d=>d.events.push([d.events.length+1,'receipt',1846,900,'north',18450,'CAD',3000,1,'success']),
 d=>d.events.push([d.events.length+1,...d.events[1].slice(1,9),'failure'])
]){
 const d=structuredClone(sample);edit(d);assert.throws(()=>decode(JSON.stringify(d)))
}
function find(x,name){
 return x.textContent===name?x:x.children.map(y=>find(y,name)).find(Boolean)
}
const field=(root,name)=>find(root,name).children[0]
const search=q=>{elements.search.value=q;elements.search.oninput()}
elements.reset.onclick()
for(const id of [1842,1844,1845,1847,1853]){
 search(String(id))
 if(id===1847){elements.filter.value='All';elements.filter.onchange()}
 assert.equal(run('selected'),id)
 assert(!find(elements.detail,'Add evidence'))
}
search('not found')
assert(!run('selected'))
assert(!find(elements.detail,'Simulate success'))
elements.new.onclick()
const form=elements.create,create=find(form,'Create case')
const order=field(form,'Order number'),cad=field(form,'Amount (CAD)'),hours=field(form,'Due in hours')
order.value='555';cad.value='40.00';hours.value='6'
for(const [input,values] of [[order,['','1.1','0','1e2','-2']],[cad,['','0','1.001','-1','1e2',' 5','3.','1000000.01']],[hours,['0','-1','1.5','100000000']]]){
 const old=input.value
 for(const value of values){input.value=value;create.onclick();assert.equal(run('data.cases.length'),21)}
 input.value=old
}
create.onclick();create.onclick()
const current=()=>run('view.rows.find(c=>c.id===selected)')
assert.equal(current().id,1863)
assert.equal(current().due,18)
assert.equal(current().messages,0)
assert.equal(current().status,'open')
assert.equal(elements.search.value,'')
const evidence=(v,s)=>{
 field(elements.detail,'Amount (CAD)').value=v
 field(elements.detail,'Simulated result').value=s
 click('Add evidence')
}
const stale=find(elements.detail,'Add evidence')
for(const v of ['40.01','1.001','-1','0','NaN'])evidence(v,'success')
assert.equal(current().tx.length,0)
evidence('12.34','success')
assert.equal(current().status,'partial')
assert.equal(field(elements.detail,'Amount (CAD)').value,'27.66')
stale.onclick()
assert.equal(current().paid,1234)
const partial=[...saved.values()][0]
assert.equal(decode(partial).rows.at(-1).paid,1234)
for(const id of Object.keys(elements))delete elements[id]
context=makeContext()
run(js)
search('1863')
assert.equal(current().paid,1234)
evidence('27.66','failure')
assert.equal(current().status,'failed')
evidence('27.66','pending')
assert.equal(current().pending,2766)
assert(!find(elements.detail,'Add evidence'))
const oldButton=find(elements.detail,'Simulate success')
search('1842');oldButton.onclick()
assert.equal(current().id,1842)
search('1863')
assert.equal(current().status,'pending')
click('Simulate success')
assert.equal(current().status,'closed')
assert.equal(current().paid,4000)
assert(!find(elements.detail,'Add evidence'))
assert.equal(new Set(current().tx.map(r=>r.key)).size,3)
assert.equal(elements.list.children[0].textContent,'No matching cases')
assert.equal(decode([...saved.values()][0]).rows.at(-1).paid,4000)
elements.filter.value='Closed';elements.filter.onchange()
assert.equal(current().id,1863)
elements.filter.value='Working';elements.filter.onchange()
assert(!current())
async function importJournal(raw){
 await elements.file.onchange({target:{files:[{size:raw.length,text:async()=>raw}]}})
}
async function checkImports(){
await importJournal(partial)
search('1863')
evidence('27.66','success')
assert.equal(current().status,'closed')
assert.equal(current().paid,4000)
await importJournal('{')
assert.equal(current().id,1863)
await importJournal(read('sample.json'))
assert.equal(current().id,1842)
assert.equal(current().status,'pending')
console.log('Bundled UI handlers, journal, ROI and rejection tests passed')
}
checkImports().catch(error=>{console.error(error);process.exitCode=1})
}