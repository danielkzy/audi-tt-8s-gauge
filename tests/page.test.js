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
