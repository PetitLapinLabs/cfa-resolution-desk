const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict')
const read=p=>fs.readFileSync(p,'utf8')
const html=read('dist/index.html'),js=html.split('<script>')[1].split('</script>')[0]
assert(html.includes('id="timed">Timed comparison'))
const key=new Map(JSON.parse(read('trial-key.json')).map(r=>[r[0],r]))
const sample=JSON.parse(read('sample.json'))
for(const [id,,paid,,,,,,balance] of key.values()){
 assert(!sample.cases.some(r=>r[0]===id))
 assert.equal(JSON.parse(read('trial.json')).cases.find(r=>r[0]===id)[2]-paid,balance)
}
class Element{
 constructor(tag){this.tag=tag;this.children=[];this.value=''}
 append(x){this.children.push(x)}
 replaceChildren(){this.children=[]}
 focus(){}
 setAttribute(){}
 click(){this.onclick?.()}
 get valueAsNumber(){return +this.value}
 all(){return [this,...this.children.flatMap(c=>c.all())]}
}
function simulate(seq,errors=false,tie=false){
 let now=100000,nodes,events,doc,exported,tick
 const saved=new Map([['cfa-desk-v1',JSON.stringify(sample)]])
 const all=()=>nodes.trial.all()
 const content=()=>all().map(x=>x.textContent).join(' ')
 const button=t=>all().find(x=>x.textContent===t&&x.tag==='button')
 const click=t=>{assert(button(t),t);button(t).click()}
 const controls=()=>all().filter(x=>['input','select'].includes(x.tag))
 function load(){
  nodes={}
  events={}
  const addEventListener=(k,f)=>events[k]=f
  doc={addEventListener,getElementById:k=>nodes[k]??=new Element(),createElement:t=>new Element(t)}
  vm.runInNewContext(js,{document:doc,window:{addEventListener,scrollTo(){}},
   innerWidth:360,confirm:()=>true,Math:Object.assign(Object.create(Math),{random:()=>seq/4}),
   localStorage:{getItem:k=>saved.get(k),setItem:(k,v)=>saved.set(k,v)},
   Date:{now:()=>now},performance:{now:()=>now},setInterval:f=>tick=f,clearInterval:()=>tick=null,
   Blob:class{constructor(parts){exported=JSON.parse(parts[0])}},URL:{createObjectURL:()=>''},setTimeout(){}})
  nodes.timed.click()
 }
 load()
 assert.match(content(),/Awaiting result → Hold \+ Match next receipt/)
 assert.match(content(),/Conflicting results → Hold \+ Reconcile revisions/)
 click('Start round 1')
 const first=['Desk A','Report A','Desk B','Report B'][seq]
 assert(content().includes(first))
 for(let i=0;i<8;i++){
  if(i===4){
   assert(!button('Export session JSON'))
   load()
   click('Start round 2')
   assert(!content().includes(first))
  }
  assert(!content().includes('Case review'))
  const id=Number(content().match(/Case #(\d+)/)[1])
  const [,status,,,owner,,,,amount,choice,next]=key.get(id)
  assert(controls().every(x=>x.value===''))
  if(!i){
   click('Submit case')
   assert.match(content(),/Enter CAD/)
   controls()[0].value='7.10'
   controls()[0].oninput()
   for(const how of ['Pause','visibilitychange','pagehide','Exit','reload']){
    now+=1000
    for(let j=0;j<4;j++)tick()
    if(how==='Pause')click(how)
    else if(how==='Exit'){click(how);nodes.timed.click()}
    else if(how==='reload')load()
    else{doc.hidden=true;events[how]();doc.hidden=false}
    assert(!content().includes('Case #'))
    now+=3000
    click('Resume · 0/8 saved')
    assert.equal(controls()[0].value,'7.10')
   }
   assert.match(content(),/Active 5.00 s · Elapsed 20.00 s/)
  }
  now+=1000
  if(tie&&i===4)now+=5000
  if(errors&&i===3){click('Skip');continue}
  const a=[(amount/100).toFixed(2).replace('.',','),choice,owner,next]
  if(errors){
   if(i===0)a[1]='Finish'
   if(i===1)a[1]='Hold'
   if(i===2)a[1]='Reissue'
   if(i===4)a[0]='0.01'
   if(i===5)a[2]='Lead'
   if(i===6)a[3]='File confirmation'
  }
  controls().forEach((x,j)=>{x.value=a[j];x.oninput()})
  const submit=button('Submit case')
  submit.click();submit.click()
 }
 load()
 assert(content().includes(errors?'Timing only':'Both fully correct'))
 assert.equal(all().filter(x=>x.textContent?.startsWith('Your answer · ')).length,8)
 assert.equal(all().filter(x=>x.textContent?.startsWith('Expected · ')).length,8)
 if(errors){
  assert.match(content(),/Desk − Report · \+1\.25 s active/)
  assert.doesNotMatch(content(),/took|Both fully correct/)
 }else if(tie)assert.match(content(),/Desk and Report took the same time per case in this run/)
 else assert(content().includes('Desk took 1.25 s '+(seq%2?'less':'more')+' per case in this run'))
 click('Export session JSON')
 assert.equal(new Set(exported.rows.map(x=>x.id)).size,8)
 assert.equal(exported.rows[0].activeMs,6000)
 assert.equal(exported.rows[0].wallMs,21000)
 assert.equal(exported.deskMinusReportMsPerCase,tie?0:seq%2?-1250:1250)
 const {Desk,Report}=exported.totals
 if(errors){
  for(const k of ['skipped','falseClose','falseHold','reissue'])assert.equal(Desk[k],1)
  assert.equal(Desk.correct,0)
  assert.equal(Report.correct,1)
 }else assert.equal(Desk.correct+Report.correct,8)
 click('Fresh retry')
 click('Pause')
 click('Export partial JSON')
 assert.equal(exported.rows.length,0)
 assert.equal(saved.get('cfa-desk-v1'),JSON.stringify(sample))
}
for(let seq=0;seq<4;seq++)simulate(seq)
simulate(0,true)
simulate(0,false,true)
console.log('Timed bundle passed all four sequences, scoring, skips, duplicate submits, interruptions, reload, export and retry')
