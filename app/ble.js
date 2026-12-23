'use strict';
// A serial ELM link over one BLE service. No code runs until a manual connect.
const createLink = (core, onEnd, mode='vehicle') => {
  if (!['vehicle','ea888','inspect','faults'].includes(mode)) throw new Error('Unknown adapter operation');
  const allowedCommand=mode==='inspect' ? core.allowInfo : mode==='faults' ? core.allowFaults : core.allow;
  const ttOnly=mode==='faults' || mode==='ea888';
  const services=ttOnly ? [0xfff0] : [0xfff0,0x18f0,0xff12];
  let device, rx, tx, pending, buffer='', closed=false;
  let extrasEnabled=false;
  const decoder=new TextDecoder();
  function close(error=null) {
    if (closed) return;
    closed=true;
    if(pending) {
      clearTimeout(pending.timer);
      pending.reject(error || new Error('Stopped'));
      pending=null;
    }
    rx?.removeEventListener('characteristicvaluechanged',receive);
    device?.removeEventListener('gattserverdisconnected',lost);
    if (device?.gatt?.connected) device.gatt.disconnect();
    onEnd(error);
  }
  function lost() { close(new Error('Bluetooth disconnected. Saved samples remain available.')); }
  function receive(event) {
    if (!pending || closed) return;
    buffer+=decoder.decode(event.target.value);
    if (buffer.length>2048) return close(new Error('Unexpected adapter output.'));
    if(!buffer.includes('>')) return;
    const p=pending;
    pending=null;
    clearTimeout(p.timer);
    p.resolve(buffer.slice(0,buffer.indexOf('>')));
    buffer='';
  }
  function ask(command) {
    const line=mode==='ea888' && command==='ATI' ? core.allowInfo(command) : allowedCommand(command);
    if (line.startsWith('22') && !extrasEnabled) throw new Error('EA888 readings unavailable for this session');
    const data=new TextEncoder().encode(line);
    if (closed || pending || !tx) throw new Error('ELM link unavailable or busy');
    buffer='';
    return new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>close(new Error('Adapter timed out on '+command+'. Check pairing.')),4500);
      pending={resolve,reject,timer};
      const method=tx.properties.write?'writeValueWithResponse':'writeValueWithoutResponse';
      try {
        tx[method](data).catch(err=>close(err));
      } catch(err) { close(err); }
    });
  }
  const check=()=>{ if(closed) throw new Error('Stopped'); };
  async function connect(bluetooth) {
    if(!bluetooth) throw new Error('Web Bluetooth unavailable. Open this file in a supported Chrome context, or use the display separately.');
    device=await bluetooth.requestDevice(ttOnly
      ? {filters:[{name:'OBDII-TT8S'}],optionalServices:services}
      : {acceptAllDevices:true,optionalServices:services});
    check();
    device.addEventListener('gattserverdisconnected',lost);
    const gatt=await device.gatt.connect();
    if(closed) { gatt.disconnect(); return; }
    for (const id of services) {
      let service;
      try { service=await gatt.getPrimaryService(id); }
      catch(err) { if (err.name==='NotFoundError') continue; throw err; }
      check();
      const chars=await service.getCharacteristics();
      check();
      const writers=chars.filter(c=>c.properties.write || c.properties.writeWithoutResponse);
      const readers=chars.filter(c=>c.properties.notify || c.properties.indicate);
      const both=writers.filter(c=>readers.includes(c));
      // Require an unambiguous pair rather than writing to arbitrary characteristics.
      if(both.length===1) rx=tx=both[0];
      else if (writers.length===1 && readers.length===1) {tx=writers[0];rx=readers[0];}
      if (tx && rx) break;
    }
    if (!tx || !rx) throw new Error('No unambiguous ELM service on FFF0, 18F0 or FF12. Check the seller’s firmware.');
    rx.addEventListener('characteristicvaluechanged',receive);
    await rx.startNotifications();
    check();
    if (mode==='faults') return core.readFaults(ask);
    if (mode==='inspect') return core.inspectAdapter(ask);
    if (mode==='ea888') extrasEnabled=core.supportsExtras((await ask('ATI')).trim());
    const standard=await core.discover(ask);
    return extrasEnabled ? standard.concat(core.extra) : standard;
  }
  return {connect,ask,close};
};

// One request at a time. Drop unresponsive optional channels for this session.
async function pollTT(core, link, selected, isRunning, onSample, wait=ms=>new Promise(r=>setTimeout(r,ms)), clock=()=>performance.now()) {
  const queue=selected.map(c=>({c,due:0,fails:0}));
  let consecutiveMisses=0;
  while(isRunning()) {
    queue.sort((a,b)=>a.due-b.due);
    const item=queue.shift();
    if (!item) throw new Error('No responding channels.');
    const {c}=item;
    const delay=item.due-clock();
    if(delay>0) await wait(delay);
    if(!isRunning()) break;
    const reply=await link.ask(c.req);
    if(!isRunning()) break;
    const data=core.parse(reply,c.pid);
    // Optional EA888 replies never influence the standard engine connection check.
    const extra=core.extra.includes(c);
    if(data) {
      item.fails=0;
      if(!extra) consecutiveMisses=0;
      onSample(c,data);
    } else {
      item.fails++;
      if(!extra) consecutiveMisses++;
      if(consecutiveMisses>=4 || (item.fails>=3 && core.first.includes(c)))
        throw new Error('Engine data stopped. Check ignition and the 7E8 response format.');
    }
    item.due=clock()+c.ms;
    if(item.fails<3) queue.push(item);
    await wait(100);
  }
}
if (typeof module!=='undefined') module.exports={createLink,pollTT};
