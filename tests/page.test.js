'use strict';
const test=require('node:test');
const fs=require('node:fs');
const vm=require('node:vm');
const assert=require('node:assert/strict');
const html=fs.readFileSync(require.resolve('../TT8S.html'),'utf8');

// Lightweight component harness for the actual scripts in the standalone export.
// It deliberately has no network or BLE access. Clock and device notifications
// are fixtures, so this is not a browser compatibility or hardware test.
function start(bluetooth) {
  let time=0, count=0;
  const timers=new Map(), fields={}, downloads=[];
  const add=id=>fields[id]=new Element();
  class Element {
    set innerHTML(s){for(const m of s.matchAll(/ id="(.+?)"/g)) add(m[1]);}
    append(){} remove(){} setAttribute(k,v){this[k]=v;}
    click(){downloads.push({name:this.download,data:this.href});}
  }
  for(const m of html.matchAll(/ id="(.+?)"/g)) add(m[1]);
  const context=vm.createContext({
    performance:{now:()=>time},document:{
      getElementById:id=>fields[id],createElement:()=>new Element(),createElementNS:()=>new Element(),body:new Element()
    },
    navigator:{bluetooth},window:{isSecureContext:true,addEventListener(){}},
    URL:{createObjectURL:b=>b,revokeObjectURL(){}},Blob,TextEncoder,TextDecoder,confirm:()=>true,
    setInterval(fn){timers.set(++count,fn);return count;},clearInterval(k){timers.delete(k);},
    setTimeout(fn,ms){if(ms<=4000) {time+=ms;return setImmediate(fn);} return 0;},clearTimeout(){}
  });
  const scripts=[...html.matchAll(/<script>([\s\S]+?)<\/script>/g)];
  assert.equal(scripts.length,3);
  for(const s of scripts) vm.runInContext(s[1],context,{timeout:1000});
  return {fields,downloads,tick(){time+=400;for(const fn of timers.values())fn();}};
}

test('standalone demo, unavailable Bluetooth, CSV and a clean stop',async()=>{
  const {fields:f,downloads,tick}=start();
  assert.equal(f.rpm.textContent,'2380');
  assert.equal(f.oil.textContent,'97');
  assert.equal(f.voltage.textContent,'13.90');
  assert.equal(f.boost.textContent,'0.39');
  assert.equal(f.csv.disabled,true);
  await f.connect.onclick();
  assert.match(f.notice.textContent,/Bluetooth unavailable/);
  f.demo.onclick();tick();tick();
  assert.equal(f.matched.disabled,true);
  assert.equal(f.csv.disabled,false);
  f.demo.onclick();
  assert.equal(f.rpm.textContent,'—');
  f.csv.onclick();
  assert.match(downloads[0].name,/demo/);
  const csv=await downloads[0].data.text();
  assert.equal(csv.trim().split('\r\n').length,1+3*13);
  assert.ok(!csv.includes('live,'));
  assert.doesNotMatch(csv,/,0x22[0-9A-F]{4},/);
});
test('opt-in demo exercises the three EA888 decoders and logs all 16 channels',async()=>{
  const {fields:f,downloads,tick}=start();
  f.extras.checked=true;
  f.demo.onclick();tick();
  assert.equal(f.extras.disabled,true);
  assert.equal(f.available.textContent,'16 / 16 seen');
  for(const key of ['charge','egt','turbo']) assert.match(f[key].textContent,/^\d+$/);
  assert.equal(f.matched.disabled,true);
  f.demo.onclick();
  assert.equal(f.extras.disabled,false);
  assert.equal(f.charge.textContent,'—');
  f.csv.onclick();
  const csv=await downloads[0].data.text();
  assert.equal(csv.trim().split('\r\n').length,1+2*16);
  assert.match(csv,/,0x221040,turbo,[0-9.]+,rpm,0x3E80/);
  assert.match(csv,/,0x221041,charge,47\.9996,C,0xC000/);
  assert.match(csv,/,0x2210BC,egt,508\.1,C,0x30D4/);
});
test('two live responses per channel unlock only a matching subset',async()=>{
  let support=0, polls=0;
  const attr=new EventTarget();
  attr.properties={notify:true,writeWithoutResponse:true};
  attr.startNotifications=async()=>{};
  attr.writeValueWithoutResponse=async data=>{
    const cmd=new TextDecoder().decode(data).trim();
    let response='OK';
    if(cmd==='0100'){support++;response='7E8 06 41 00 08 10 00 00';}
    if(cmd==='010C'){polls++;response='7E8 04 41 0C 0F A0';}
    if(cmd==='0105'){polls++;response='7E8 03 41 05 82';}
    attr.value=new DataView(new TextEncoder().encode(response+'\r>').buffer);
    attr.dispatchEvent(new Event('characteristicvaluechanged'));
  };
  const device=new EventTarget();
  device.gatt={connected:true,connect:async()=>({getPrimaryService:async()=>({getCharacteristics:async()=>[attr]})}),disconnect(){this.connected=false;}};
  const {fields:f,downloads,tick}=start({requestDevice:async()=>device});
  const flow=f.connect.onclick();
  for(let i=0;i<50 && f.matched.disabled;i++) {
    await new Promise(resolve=>setImmediate(resolve));tick();
    if(polls<4) assert.equal(f.matched.disabled,true);
  }
  assert.equal(support,1);
  assert.equal(f.matched.disabled,false);
  assert.equal(f.rpm.textContent,'1000');
  assert.equal(f.coolant.textContent,'90');
  assert.equal(f.oil.textContent,'—');
  await f.connect.onclick();await flow;
  assert.equal(device.gatt.connected,false);
  f.matched.onclick();f.csv.onclick();
  assert.equal(downloads[0].name,'tt8s-matched.vehicle.json');
  const p=JSON.parse(await downloads[0].data.text());
  assert.deepEqual(p.signals.map(c=>c.src[0].req),['010C','0105']);
  assert.equal(p.defaults,'none');
  const csv=await downloads[1].data.text();
  assert.ok(csv.includes('live,')&&!csv.includes('demo,'));
});

// Exercise the real transport and poller with fragmented replies and a synthetic clock.
async function liveSession(overrides={},optIn=true) {
  const attr=new EventTarget(), tx=[];
  const answers={ATI:'TT8S BLE 2.1','0100':'7E8 06 41 00 08 10 00 00',
    '010C':'7E8 04 41 0C 0F A0','0105':'7E8 03 41 05 82',
    '221040':'7E8 05 62 10 40 40 00','221041':'7E8 05 62 10 41 C0 00',
    '2210BC':'7E8 05 62 10 BC 30 00',...overrides};
  attr.properties={notify:true,write:true};
  attr.startNotifications=async()=>{};
  attr.writeValueWithResponse=async data=>{
    const cmd=new TextDecoder().decode(data).trim();
    tx.push(cmd);
    const value=answers[cmd]??'OK';
    const response=typeof value==='function'?value():value;
    for(const packet of (response+'\r>').match(/[\s\S]{1,8}/g)) {
      attr.value=new DataView(new TextEncoder().encode(packet).buffer);
      attr.dispatchEvent(new Event('characteristicvaluechanged'));
    }
  };
  const device=new EventTarget();
  device.gatt={connected:true,connect:async()=>({getPrimaryService:async()=>({getCharacteristics:async()=>[attr]})}),disconnect(){this.connected=false;}};
  const {fields:f,downloads,tick}=start({requestDevice:async options=>{
    if(optIn) assert.equal(options.filters[0].name,'OBDII-TT8S');
    return device;
  }});
  f.extras.checked=optIn;
  const flow=f.connect.onclick();
  assert.equal(f.extras.disabled,true);
  for(let i=0;i<32;i++) {
    await new Promise(resolve=>setImmediate(resolve));
    tick();
  }
  assert.equal(f.mode.textContent,'Live · OBD',f.notice.textContent);
  assert.equal(f.matched.disabled,false);
  const snapshot={};
  for(const key of ['turbo','charge','egt','available','notice']) snapshot[key]=f[key].textContent;
  await f.connect.onclick();await flow;
  assert.equal(f.extras.disabled,false);
  f.matched.onclick();f.csv.onclick();
  const requests=JSON.parse(await downloads[0].data.text()).signals.map(s=>s.src[0].req);
  return {tx,snapshot,requests,csv:await downloads[1].data.text()};
}
test('only enabled sessions with a compatible adapter send EA888 requests',async()=>{
  const standard=await liveSession({},false);
  assert.ok(!standard.tx.includes('ATI'));
  assert.ok(!standard.tx.some(cmd=>cmd.startsWith('22')));
  const older=await liveSession({ATI:'TT8S BLE 2.0'});
  assert.equal(older.tx[0],'ATI');
  assert.ok(!older.tx.some(cmd=>cmd.startsWith('22')));
  assert.match(older.snapshot.notice,/Standard readings only/);
  assert.deepEqual(older.requests,['010C','0105']);
  const {tx,snapshot,requests,csv}=await liveSession();
  assert.equal(tx[0],'ATI');
  assert.deepEqual(requests,['010C','0105','221040','221041','2210BC']);
  assert.equal(snapshot.available,'5 / 16 seen');
  assert.equal(snapshot.turbo,'100000');
  assert.equal(snapshot.charge,'48');
  assert.equal(snapshot.egt,'495');
  assert.match(csv,/live,.*0x221041,charge,47\.9996,C,0xC000/);
});
test('optional misses are isolated from engine loss and one reply cannot unlock a profile channel',async()=>{
  let count=0;
  const {tx,requests,csv}=await liveSession({
    '0100':'7E8 06 41 00 08 18 00 00','010D':'NO DATA',
    '221040':'NO DATA','221041':'7E8 05 62 10 40 C0 00',
    '2210BC':()=>count++===0?'?':count===2?'7E8 05 62 10 BC 30 00':'NO DATA'
  });
  for(const cmd of ['010D','221040','221041']) assert.equal(tx.filter(x=>x===cmd).length,3);
  assert.equal(count,5);
  assert.ok(tx.filter(cmd=>cmd==='010C').length>5);
  assert.deepEqual(requests,['010C','0105']);
  assert.equal(csv.split(',0x2210BC,').length,2);
  assert.doesNotMatch(csv,/,0x22104[01],/);
});

test('bench button sends only two BLE identity queries, disconnects and keeps the session intact',async()=>{
  const attr=new EventTarget(), tx=[];
  attr.properties={notify:true,write:true};
  attr.startNotifications=async()=>{};
  attr.writeValueWithResponse=async data=>{
    const cmd=new TextDecoder().decode(data);
    tx.push(cmd);
    for (const packet of (cmd==='ATI\r'?['ATI\rELM','327 v2.1\r>']:['ATDPN\r','A6\r>'])) {
      attr.value=new DataView(new TextEncoder().encode(packet).buffer);
      attr.dispatchEvent(new Event('characteristicvaluechanged'));
    }
  };
  const device=new EventTarget();
  device.gatt={connected:true,connect:async()=>({getPrimaryService:async()=>({getCharacteristics:async()=>[attr]})}),disconnect(){this.connected=false;}};
  const {fields:f,tick,downloads}=start({requestDevice:async()=>device});
  f.demo.onclick();tick();
  assert.equal(f.inspect.disabled,true);
  f.demo.onclick();
  const old=f.info.textContent, pending=f.inspect.onclick();
  assert.equal(f.connect.disabled,true);
  await pending;
  assert.equal(f.connect.disabled,false);
  assert.equal(f.info.textContent,old);
  assert.equal(f.matched.disabled,true);
  assert.equal(f.csv.disabled,false);
  assert.equal(device.gatt.connected,false);
  assert.deepEqual(tx,['ATI\r','ATDPN\r']);
  assert.match(f.report.textContent,/ELM327 v2.1.*A6.*500 kbps/);
  f.csv.onclick();
  const csv=await downloads[0].data.text();
  assert.ok(!csv.includes('ELM')&&!csv.includes('live,'));
});

test('one-shot engine check preserves the log, decodes split packets and distinguishes unavailable data',async()=>{
  const attr=new EventTarget(), tx=[];
  const answers={ATI:'TT8S BLE 2.0','03':'7E8 10 08 43 03 01 33 04 20\r7E8 21 03 00','07':'7E8 02 47 00','0A':'NO DATA'};
  attr.properties={notify:true,write:true};
  attr.startNotifications=async()=>{};
  attr.writeValueWithResponse=async data=>{
    const cmd=new TextDecoder().decode(data).trim();
    tx.push(cmd);
    for(const packet of ((answers[cmd]||'OK')+'\r>').match(/[\s\S]{1,7}/g)) {
      attr.value=new DataView(new TextEncoder().encode(packet).buffer);
      attr.dispatchEvent(new Event('characteristicvaluechanged'));
    }
  };
  const device=new EventTarget();
  device.gatt={connected:true,connect:async()=>({getPrimaryService:async id=>{
    assert.equal(id,0xfff0);return {getCharacteristics:async()=>[attr]};
  }}),disconnect(){this.connected=false;}};
  const {fields:f,downloads,tick}=start({requestDevice:async options=>{
    assert.equal(options.filters[0].name,'OBDII-TT8S');
    return device;
  }});
  f.demo.onclick();tick();
  assert.equal(f.faultCheck.disabled,true);
  f.demo.onclick();
  const previous=f.info.textContent;
  const flow=f.faultCheck.onclick();
  assert.ok(f.demo.disabled && f.connect.disabled && f.inspect.disabled);
  await flow;
  assert.equal(device.gatt.connected,false);
  assert.deepEqual(tx,['ATI','ATE0','ATL0','ATS1','ATH1','ATSP6','ATCAF1','ATSH7E0','03','07','0A']);
  assert.equal(f.faultList.hidden,false);
  assert.equal(f.stored.textContent,'P0133 P0420 P0300');
  assert.equal(f.pending.textContent,'None reported');
  assert.equal(f.permanent.textContent,'Unavailable');
  assert.equal(f.info.textContent,previous);
  assert.ok(!f.demo.disabled && !f.connect.disabled && !f.inspect.disabled);
  f.csv.onclick();
  assert.ok(!(await downloads[0].data.text()).includes('P0133'));
  for(const k of ['03','07','0A']) answers[k]='NO DATA';
  await f.faultCheck.onclick();
  assert.equal(f.stored.textContent,'Unavailable');
  assert.match(f.faultReport.textContent,/No valid replies/);
  answers.ATI='TT8S BLE 1.1';
  await f.faultCheck.onclick();
  assert.equal(f.faultList.hidden,true);
  assert.match(f.faultReport.textContent,/2\.x/);
  assert.equal(tx.at(-1),'ATI');
});

test('cancel while selecting a dongle prevents a late connection',async()=>{
  let resolve,connected=false;
  const {fields:f}=start({requestDevice:()=>new Promise(done=>resolve=done)});
  const pending=f.faultCheck.onclick();
  await f.faultCheck.onclick();
  resolve({gatt:{connect(){connected=true;}}});
  await pending;
  assert.equal(connected,false);
  assert.equal(f.connect.disabled,false);
  assert.match(f.faultReport.textContent,/cancelled/);
});
