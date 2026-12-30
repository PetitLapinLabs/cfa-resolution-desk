function check(ok){if(!ok)throw Error('Invalid or conflicting synthetic record')}
function num(x,min=1,max=100000000){return Number.isSafeInteger(x)&&x>=min&&x<=max}
function decode(raw){
 check(typeof raw==='string'&&raw.length<=1000000)
 const d=JSON.parse(raw)
 check(JSON.stringify(d)===raw.replace(/[ \t\r\n]/g,''))
 return review(d)
}
function review(d){
 check(d&&Object.keys(d).sort().join()==='cases,events,synthetic,version'&&d.synthetic===true&&d.version===1)
 check(Array.isArray(d.cases)&&d.cases.length&&d.cases.length<=500&&Array.isArray(d.events)&&d.events.length<=5000)
 const cases=new Map, receipts=new Map, events=new Map
 for(const row of d.cases){
 check(Array.isArray(row)&&row.length===6)
 const [id,order,amount,due,source,authority]=row
 check([id,order,amount,due].every(x=>num(x))&&!cases.has(id)&&['fresh','stale','incomplete'].includes(source)&&['active','missing','revoked'].includes(authority))
 cases.set(id,{id,order,amount,due,source,authority,owner:'Lead',offer:null,messages:0,history:[],tx:[],paid:0,pending:0})
 }
 for(const e of d.events){
 check(Array.isArray(e)&&num(e[0],1,5000))
 check(!events.has(e[0])||JSON.stringify(events.get(e[0]))===JSON.stringify(e))
 events.set(e[0],e)
 }
 let hour=0,links=0
 for(let i=1;i<=events.size;i++){
 const e=events.get(i);check(e)
 const [,kind,id,who]=e,c=cases.get(id)
 if(kind==='tick'){check(e.length===3&&num(id, hour+1,1000000000));hour=id;continue}
 if(kind==='receipt'){
 const [,,,order,scope,tx,currency,cents,rev,state]=e
 check(e.length===10&&[order,tx,cents,rev].every(x=>num(x))&&['north','south'].includes(scope)&&['CAD','USD'].includes(currency)&&['unknown','pending','success','failure'].includes(state))
 const targets=id===0?[...cases.values()].filter(x=>x.order===order):[c]
 check(targets.length&&targets.every(x=>x&&x.order===order))
 links+=targets.length;check(links<=20000)
 const key=scope+'/'+tx,signature=JSON.stringify(e.slice(2,8))
 let r=receipts.get(key)
 if(!r){
 r={key,signature,targets,scope,currency,cents,versions:new Map,ambiguous:id===0}
 receipts.set(key,r);targets.forEach(x=>x.tx.push(r))
 }
 check(r.signature===signature&&(!r.versions.has(rev)||r.versions.get(rev)===state))
 r.versions.set(rev,state)
 targets.forEach(x=>x.history.push(e))
 continue
 }
 check(c)
 if(kind==='message'){check(e.length===3);c.messages++}
 else{
 check(e.length===4&&['Lead','Mina','Sol'].includes(who))
 if(kind==='offer'){check(!c.offer&&who!==c.owner);c.offer=who}
 else{check(['accept','decline'].includes(kind)&&c.offer===who);if(kind==='accept')c.owner=who;c.offer=null}
 }
 c.history.push(e)
 }
 for(const r of receipts.values()){
 for(let j=1;j<=r.versions.size;j++){
 const s=r.versions.get(j);check(s)
 if((['success','failure'].includes(r.state)&&s!==r.state)||(r.state==='pending'&&s==='unknown'))r.conflict=true
 r.state=s
 }
 delete r.targets
 }
 const rows=[...cases.values()]
 for(const c of rows){
 c.late=hour>=c.due
 const flags=new Set
 for(const r of c.tx){
 if(r.conflict)flags.add('conflict')
 if(r.ambiguous)flags.add('ambiguous')
 if(r.scope!=='north'||r.currency!=='CAD')flags.add('mismatch')
 if(r.conflict||r.ambiguous||r.scope!=='north'||r.currency!=='CAD')continue
 if(r.state==='success')c.paid+=r.cents
 if(r.state==='pending')c.pending+=r.cents
 flags.add(r.state)
 }
 c.status=['conflict','ambiguous','mismatch'].find(x=>flags.has(x))||
 (c.paid>c.amount?'over':c.source!=='fresh'?'sources':flags.has('unknown')?'trace':c.pending?'pending':c.paid===c.amount?'closed':flags.has('failure')?'failed':c.paid?'partial':'open')
 }
 return {rows,hour,events:[...events.values()].sort((a,b)=>a[0]-b[0])}
}
if(typeof module!=='undefined')module.exports={review,decode}