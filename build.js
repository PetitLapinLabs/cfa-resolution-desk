const fs=require('node:fs')
const data={version:1,synthetic:true,cases:[],events:[]}
let n=0
function event(...args){data.events.push([++n,...args])}
function add(id,amount=3000,states=[],source='fresh',authority='active',order=id){
 data.cases.push([id,order,amount,24,source,authority])
 event('message',id)
 states.forEach((s,i)=>{
 let [state,cents=amount,scope='north',currency='CAD',claim=id,tx=id*10+i]=s
 event('receipt',claim,order,scope,tx,currency,cents,1,state)
 })
}
add(1842,8000,[['success',5000],['pending',3000]])
event('offer',1842,'Mina')
add(1843)
add(1844,3000,[['unknown']])
add(1845,3000,[['success',3000,'north','CAD',0]],'fresh','active',900)
add(1846,3000,[],'fresh','active',900)
add(1847,3000,[['success']]);event('message',1847)
add(1848,8000,[['success',5000],['success',3000]])
add(1849,3000,[['pending']])
add(1850,3000,[['success',4000]])
add(1851,3000,[['success']]);event('receipt',1851,1851,'north',18510,'CAD',3000,2,'failure')
add(1852,3000,[['pending']]);event('receipt',1852,1852,'north',18520,'CAD',3000,2,'failure')
add(1853,3000,[['success']],'stale')
add(1854,3000,[],'incomplete')
add(1855,3000,[['success',3000,'north','USD']])
add(1856,3000,[['success',3000,'south']])
add(1857,3000,[['success']],'fresh','revoked')
add(1858,3000,[],'fresh','missing')
add(1859);event('offer',1859,'Sol');event('decline',1859,'Sol')
add(1860,3000,[['success']]);event('offer',1860,'Mina');event('accept',1860,'Mina')
add(1861,3000,[['success',1000]])
add(1862,3000,[['pending']],'fresh','revoked')
event('tick',12)
fs.writeFileSync('sample.json',JSON.stringify(data,null,2))
const read=f=>fs.readFileSync(f,'utf8')
fs.mkdirSync('dist',{recursive:true})
fs.writeFileSync('dist/index.html',read('desk.html').replace('/*TRIAL_STYLE*/',()=>read('trial.css')).replace('/*TRIAL*/',()=>read('trial.js').replace('/*CASES*/',()=>read('trial.json')).replace('/*KEY*/',()=>read('trial-key.json'))).replace('/*ENGINE*/',()=>read('engine.js')).replace('/*DATA*/',()=>JSON.stringify(data)))