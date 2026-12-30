const {execFileSync}=require('node:child_process')
for(const [program,...args] of [
 [process.execPath,'build.js'],
 [process.execPath,'test.js'],
 ['python','-B','compare.py'],
 [process.execPath,'test.js'],
 [process.execPath,'trial-test.js']
])execFileSync(program,args,{stdio:'inherit'})
