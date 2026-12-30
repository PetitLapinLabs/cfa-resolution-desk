;(function(){
 const cases=review(/*CASES*/).rows
 const truth=new Map((/*KEY*/).map(row=>[row[0],Object.freeze(row)]))
 const root=$('trial'), slot='cfa-timed-v1'
 const options=[null,['Finish','Hold','Reissue'],['Lead','Mina','Sol'],['File confirmation','Match next receipt','Reconcile revisions']]
 const seconds=x=>(x/1000).toFixed(2)+' s'
 const arm=(seq,i)=>['Desk','Report'][(seq%2+Math.floor(i/4))%2]
 const set=(seq,i)=>(Math.floor(seq/2)+Math.floor(i/4))%2
 const item=(seq,i)=>cases[4*set(seq,i)+i%4]
 const cents=x=>/^\d{1,7}([.,]\d{1,2})?$/.test(x)?Math.round(Number(x.replace(',','.'))*100):null
 function grade({id,answer}){
  const [,status,,,owner,,,,balance,decision,next]=truth.get(id)
  const [amount,choice,person,action]=answer||[]
  return {id,status,expected:[money(balance),decision,owner,next],
   correct:!!answer&&amount===balance&&choice===decision&&person===owner&&action===next,
   skipped:!answer,falseClose:choice==='Finish'&&decision==='Hold',
   reissue:choice==='Reissue',falseHold:choice==='Hold'&&decision==='Finish'}
 }
 function summary(rows){
  const marks=rows.map(grade)
  const count=k=>marks.filter(m=>m[k]).length
  const sum=k=>rows.reduce((n,x)=>n+x[k],0)
  return {activeMs:sum('activeMs'),wallMs:sum('wallMs'),correct:count('correct'),skipped:count('skipped'),
   falseClose:count('falseClose'),reissue:count('reissue'),falseHold:count('falseHold'),marks}
 }
 let s,running=false,epoch=0,interval,last,warning=''
 const validTime=n=>Number.isSafeInteger(n)&&n>=0
 function restore(){
  try{
   const raw=localStorage.getItem(slot)
   if(!raw)return
   const x=JSON.parse(raw)
   check([0,1,2,3].includes(x.seq)&&Array.isArray(x.rows)&&x.rows.length<=8)
   x.rows.forEach((r,i)=>{
    check(r.id===item(x.seq,i).id&&r.arm===arm(x.seq,i)&&r.set==='AB'[set(x.seq,i)]&&validTime(r.started)&&validTime(r.activeMs)&&validTime(r.wallMs))
    check(r.answer===null||(Array.isArray(r.answer)&&r.answer.length===4&&validTime(r.answer[0])&&r.answer.slice(1).every((v,j)=>options[j+1].includes(v))))
   })
   check(validTime(x.started)&&validTime(x.active)&&Array.isArray(x.draft)&&x.draft.length===4&&x.draft.every(v=>typeof v==='string'))
   check(x.draft[0].length<=10&&x.draft.slice(1).every((v,j)=>!v||options[j+1].includes(v)))
   check(x.started?x.rows.length<8:!x.active&&x.draft.every(v=>!v))
   check(x.started||x.rows.length===4||x.rows.length===8)
   s=x
  }catch{warning='Saved run unavailable. Start fresh. Storage may be blocked.'}
 }
 function save(){
  try{localStorage.setItem(slot,JSON.stringify(s));warning=''}
  catch{warning='Cannot save locally. Keep this page open and export before leaving.'}
  $('trialNotice').textContent=warning
 }
 function sampleTime(){
  const now=performance.now()
  return s.active+Math.max(0,Math.floor(now-last))
 }
 const wall=()=>Math.max(0,Date.now()-s.started)
 function checkpoint(){
  const increment=Math.max(0,Math.floor(performance.now()-last))
  s.active+=increment
  last+=increment
  save()
 }
 function pause(){
  if(!running)return
  running=false
  clearInterval(interval)
  checkpoint()
  draw()
 }
 function start(){
  if(document.hidden)return
  if(!s.started)s.started=Date.now()
  last=performance.now()
  running=true
  save()
  draw()
 }
 function fresh(){
  if(s&&!confirm('Replace the saved comparison? Export first to keep it.'))return
  s={seq:Math.floor(Math.random()*4),rows:[],active:0,started:0,draft:['','','','']}
  start()
 }
 function finish(answer){
  if(!running||document.hidden)return
  const i=s.rows.length
  running=false
  clearInterval(interval)
  s.rows.push({id:item(s.seq,i).id,arm:arm(s.seq,i),set:'AB'[set(s.seq,i)],answer,activeMs:sampleTime(),wallMs:wall(),started:s.started})
  s.started=s.active=0
  s.draft=['','','','']
  if(s.rows.length%4)start()
  else{save();draw()}
 }
 function action(p,title,f,primary=false){
  const token=epoch,b=el(p,'button',title,primary?'primary':'')
  b.onclick=()=>{if(token===epoch)f()}
  return b
 }
 function rules(open){
  const box=el(root,'details')
  box.open=open
  el(box,'summary','Rules & example')
  el(box,'p','Balance = Committed minus Confirmed. Leave out pending and disputed receipts.')
  el(box,'p','For “Assign owner”, select who is responsible now. This does not change the owner. Lead stays responsible until someone accepts.')
  el(box,'p',labels.closed+' → Finish + File confirmation')
  el(box,'p',labels.pending+' → Hold + Match next receipt')
  el(box,'p',labels.conflict+' → Hold + Reconcile revisions')
  el(box,'p','Never choose Reissue.')
  el(box,'p','Example · C$50 due, C$20 confirmed, C$30 pending, Mina offered only. Enter 30.00, Hold, Lead, Match next receipt.')
 }
 function evidence(c,desk){
  const box=el(root,'article')
  const amounts=[['Committed',money(c.amount)],['Confirmed',money(c.paid)],['Pending',money(c.pending)]]
  const receipts=c.tx.map(t=>money(t.cents)+' · '+[...t.versions.values()].join(' → '))
  const owner='Owner '+c.owner+' · Offer '+(c.offer||'none')
  const info='Source '+c.source+' · Authority '+c.authority+' · Within deadline'
  if(desk){
   box.className='organized'
   const head=el(box,'div','','line')
   el(head,'b','Case #'+c.id)
   badge(head,c)
   tiles(el(box,'div','','money'),amounts)
   el(box,'b',owner)
   for(const [j,t] of receipts.entries()){
    const line=el(box,'div','','line tx')
    el(line,'span',c.tx[j].key)
    el(line,'b',t,c.tx[j].conflict||c.tx[j].state==='pending'?'warning':'')
   }
   el(box,'small',info)
  }else{
   el(box,'b','Case #'+c.id+' · '+labels[c.status])
   for(const [k,v] of amounts)el(box,'div',k+' '+v)
   el(box,'div',owner)
   el(box,'div',info)
   for(const [j,t] of receipts.entries())el(box,'div',c.tx[j].key+' / '+t)
  }
 }
 function question(i){
  const clock=el(root,'div','','clock')
  function update(){
   if(document.hidden)return pause()
   clock.textContent='Active '+seconds(sampleTime())+' · Elapsed '+seconds(wall())
  }
  let ticks=0
  interval=setInterval(()=>{
   if(!running)return
   update()
   if(running&&++ticks%4===0)checkpoint()
  },250)
  update()
  evidence(item(s.seq,i),arm(s.seq,i)==='Desk')
  const grid=el(root,'div','','answers')
  const token=epoch
  const controls=options.map((list,j)=>{
   const label=el(grid,'label',['Balance (CAD)','Decision','Assign owner','Next check'][j])
   const x=el(label,list?'select':'input')
   if(list)for(const v of ['',...list])el(x,'option',v||'Choose…').value=v
   else{x.inputMode='decimal';x.maxLength=10;x.placeholder='0.00'}
   x.autocomplete='off'
   x.value=s.draft[j]
   x.oninput=x.onchange=()=>{if(token===epoch){s.draft[j]=x.value;checkpoint()}}
   return x
  })
  const msg=el(root,'div','','warning')
  msg.setAttribute('role','alert')
  const nav=el(root,'nav')
  action(nav,'Skip',()=>{if(confirm('Skip this case? It will count as incorrect.'))finish(null)})
  action(nav,'Submit case',()=>{
   const a=controls.map(x=>x.value)
   a[0]=cents(a[0].trim())
   if(a[0]===null||a.slice(1).some(v=>!v)){msg.textContent='Enter CAD with up to two decimals and choose all three options.';return}
   finish(a)
  },true)
  rules(false)
 }
 function results(){
  const totals={}
  for(const name of ['Desk','Report']){
   const t=totals[name]=summary(s.rows.filter(x=>x.arm===name))
   const box=el(root,'article')
   el(box,'h3',name+' · '+t.correct+'/4 exact')
   el(box,'b',seconds(t.activeMs/4)+' active / case')
   el(box,'div',seconds(t.activeMs)+' active · '+seconds(t.wallMs)+' elapsed total')
   el(box,'div','Unsafe closes '+t.falseClose+' · Reissues '+t.reissue+' · False holds '+t.falseHold+' · Skipped '+t.skipped)
  }
  const delta=(totals.Desk.activeMs-totals.Report.activeMs)/4
  const exact=totals.Desk.correct+totals.Report.correct===8
  const gap=Number((Math.abs(delta)/1000).toFixed(5))+' s'
  if(exact){
   el(root,'b',delta===0?'Desk and Report took the same time per case in this run.':
    'Desk took '+gap+(delta<0?' less':' more')+' per case in this run.')
   el(root,'p','Both fully correct and safe. Only active time counts.')
  }else{
   el(root,'b','Desk − Report · '+(delta>0?'+':delta<0?'-':'')+gap+' active / case')
   el(root,'p','Timing only. Errors, unsafe choices or skips rule out a speed comparison.','warning')
  }
  el(root,'small','One synthetic run. Order and practice can affect time. Elapsed includes pauses within cases.')
  const nav=el(root,'nav')
  action(nav,'Export session JSON',()=>download({...s,complete:true,totals,deskMinusReportMsPerCase:delta},'timed'),true)
  action(nav,'Fresh retry',fresh)
  el(root,'h3','Case review')
  for(const row of s.rows){
   const g=grade(row),a=row.answer,box=el(root,'article')
   el(box,'b',row.arm+' #'+row.id+' · '+(g.correct?'Exact':g.skipped?'Skipped':g.falseClose||g.reissue?'Unsafe':g.falseHold?'False hold':'Incorrect'))
   el(box,'div',labels[g.status])
   el(box,'div','Your answer · '+(a?[money(a[0]),...a.slice(1)].join(' / '):'Skipped'))
   el(box,'div','Expected · '+g.expected.join(' / '))
   el(box,'small',seconds(row.activeMs)+' active · '+seconds(row.wallMs)+' elapsed')
  }
 }
 function draw(){
  epoch++
  root.replaceChildren()
  const i=s?s.rows.length:0
  const bar=el(root,'div','','line bar')
  const heading=el(bar,'b',running?'R'+(1+Math.floor(i/4))+' '+arm(s.seq,i)+' '+ 'AB'[set(s.seq,i)]+' · '+(i%4+1)+'/4':'Timed comparison')
  heading.tabIndex=-1
  if(running)action(bar,'Pause',pause)
  action(bar,'Exit',()=>{
   pause()
   epoch++
   root.hidden=true
   root.replaceChildren()
   $('ordinary').hidden=false
   $('timed').focus()
  })
  const notice=el(root,'div',warning,'warning')
  notice.id='trialNotice'
  if(running)question(i)
  else if(i===8)results()
  else{
   el(root,'h2',!s?'Desk vs plain report':s.started?'Paused':'Round 1 saved')
   el(root,'p','Two rounds of four matched synthetic cases. Random order of views and sets. Same rules and status in both. No funds move.')
   el(root,'p','Match all four fields. Skips miss the case. Closing early or reissuing risks loss. Results after both rounds.')
   el(root,'small','Cases advance immediately. Pause or exit hides evidence and stops active time. Saved separately on this device.')
   const nav=el(root,'nav')
   action(nav,!s?'Start round 1':s.started?'Resume · '+i+'/8 saved':'Start round 2',s?start:fresh,true)
   if(s){
    action(nav,'Fresh retry',fresh)
    action(nav,'Export partial JSON',()=>download({...s,complete:false},'partial'))
   }
   rules(!s)
  }
  heading.focus()
  window.scrollTo(0,0)
 }
 $('timed').onclick=()=>{
  if(!s)restore()
  $('ordinary').hidden=true
  root.hidden=false
  draw()
 }
 if(typeof window!=='undefined'){
  document.addEventListener('visibilitychange',()=>{if(document.hidden)pause()})
  window.addEventListener('pagehide',pause)
  document.addEventListener('freeze',pause)
 }
})()
