'use strict';
const fs=require('node:fs'), path=require('node:path'), tt=require('../app/core.js');
const root=path.join(__dirname,'..');
function emit(name,content) {
  const target=path.join(root,name);
  if (process.argv.includes('--check')) {
    if (fs.readFileSync(target,'utf8')!==content) throw new Error('Run node tools/generate.js to update '+name);
  } else fs.writeFileSync(target,content);
}
for(const [type,signals] of [['first',tt.first],['extended',tt.channels],['ea888',[...tt.channels,...tt.extra]]]) {
  const profile=tt.profile(signals,type);
  const json=JSON.stringify(profile,null,2)+'\n';
  emit('profiles/tt8s-'+type+'.vehicle.json',json);
  // The display's Files page stores the phone's filename verbatim.
  if(type==='extended') emit('profiles/'+profile.id+'.json',json);
}
const read=f=>fs.readFileSync(path.join(root,'app',f),'utf8');
if(fs.existsSync(path.join(root,'app','index.template.html'))) {
  let page=read('index.template.html');
  for(const file of ['style.css','core.js','ble.js','ui.js'])
    page=page.replace('/*'+file+'*/',()=>read(file));
  emit('TT8S.html',page);
}
