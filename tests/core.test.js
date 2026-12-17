'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const tt=require('../app/core.js');
const {createLink,pollTT}=require('../app/ble.js');

function frame(pid,bytes) {
  return '7E8 '+[bytes.length+2,0x41,parseInt(pid,16),...bytes]
    .map(b=>b.toString(16).padStart(2,'0')).join(' ');
}
const support={
  '0100':frame('00',[255,255,255,255]),
  '0120':frame('20',[255,255,255,255]),
  '0140':frame('40',[255,255,255,255])
};
test('the transport cannot send arbitrary service codes, custom requests or extra lines',()=>{
  for (const s of ['04','0902','010C\r04','010D\n','220001','ATSH7E1','ATMA','ATZ','010C ','03','0110','',null])
    assert.throws(()=>tt.allow(s));
  for (const c of tt.channels) assert.equal(tt.allow('01'+c.pid),'01'+c.pid+'\r');
});
test('header, echo, padding, decimal offsets and no answer',()=>{
  assert.deepEqual(tt.parse('010C\rSEARCHING...\r7E9 04 41 0C 01 23\r7e8 04 41 0c 31 20 00 00 00\r>','0C'),[49,32]);
  assert.deepEqual(tt.parse('7E803410582','05'),[130]);
  for (const msg of ['NO DATA','?','7E8 03 41 0C 12','7E8 04 41 0D 12 32','41 0C 12 32',
    '7E8 04 41 0C 11 22\r7E8 04 41 0C 99 33','7E8 03 7F 01 11','7E8 04 41 0C 31'])
    assert.equal(tt.parse(msg,'0C'),null);
});
test('all 13 decoders have known input/output pairs',()=>{
  const cases={'0C':[[49,32],3144],'05':[[130],90],'5C':[[141],101],'0F':[[72],32],
    '0D':[[100],100],'11':[[51],20],'04':[[204],80],'42':[[54,176],14000],
    '0B':[[160],160],'33':[[101],101],'0E':[[121],-3.5],'06':[[136],6.25],'07':[[124],-3.125]};
  assert.equal(tt.channels.length,Object.keys(cases).length);
  for (const c of tt.channels) {
    const [input,answer]=cases[c.pid];
    assert.equal(tt.decode(c,tt.parse(frame(c.pid,input),c.pid)),answer);
    assert.throws(()=>tt.decode(c,[]));
    assert.throws(()=>tt.decode(c,[256]));
  }
});
test('use only current absolute manifold and barometric readings',()=>{
  const s={map:{value:160,time:5,ttl:500},baro:{value:101,time:5,ttl:1000}};
  assert.equal(tt.pressure(s,100),.59);
  assert.equal(tt.pressure(s,550),null);
  assert.equal(tt.pressure({map:s.map},20),null);
  s.map.value=42;
  assert.equal(tt.pressure(s,150),-.59);
  s.map.value=255;
  assert.equal(tt.pressure(s,150),null);
});
test('two-signal profile has exactly two requests with all automatic defaults off',()=>{
  const p=tt.profile(tt.first,'first');
  assert.deepEqual(p.signals.map(s=>s.src[0].req),['010C','0105']);
  assert.equal(p.defaults,'none');
  assert.equal(p.bus.check_connection,'0100');
  assert.equal(p.bus.hdr,'7E0');
  assert.throws(()=>tt.profile(tt.channels.slice(1),'matched'));
  assert.throws(()=>tt.profile([...tt.first,tt.first[0]],'matched'));
  assert.throws(()=>tt.profile([...tt.first,{pid:'22'}],'matched'));
  for (const s of tt.profile(tt.channels,'extended').signals) assert.equal(s.src.length,1);
});
test('discovery obeys continuation bits and includes no unsupported sensors',async()=>{
  const seen=[];
  const selected=await tt.discover(async cmd=>{
    tt.allow(cmd);seen.push(cmd);
    return cmd==='0100'?frame('00',[8,16,0,0]):'OK\r>';
  });
  assert.deepEqual(selected,tt.first);
  assert.equal(seen.at(-1),'0100');
  assert.deepEqual([...tt.bitmap('40',[64,0,0,16])],['42','5C']);
  assert.deepEqual(await tt.discover(async s=>support[s]||'OK'),tt.channels);
  await assert.rejects(tt.discover(async cmd=>cmd==='0100'?'NO DATA':'OK'),/7E8/);
  await assert.rejects(tt.discover(async cmd=>cmd==='0100'?frame('00',[0,0,0,0]):'OK'),/missing/);
  await assert.rejects(tt.discover(async ()=>'?'),/rejected/);
});
test('poller serializes reads and suppresses a failing optional channel',async()=>{
  const seen=[], values=[];
  let clock=0, inFlight=0;
  const link={ask:async cmd=>{
    assert.equal(++inFlight,1);seen.push(cmd);tt.allow(cmd);await Promise.resolve();inFlight--;
    return cmd==='015C'?'NO DATA':cmd==='010C'?frame('0C',[15,160]):frame('05',[125]);
  }};
  await pollTT(tt,link,tt.channels.slice(0,3),()=>clock<10000,(c,b)=>values.push(tt.decode(c,b)),async ms=>{clock+=ms;},()=>clock);
  assert.equal(seen.filter(s=>s==='015C').length,3);
  assert.ok(values.includes(1000)&&values.includes(85));
  assert.ok(values.every(Number.isFinite));
});
test('loss of ECU responses stops polling',async()=>{
  let time=0;
  await assert.rejects(pollTT(tt,{ask:async()=>'NO DATA'},tt.first,()=>true,()=>assert.fail(),async ms=>{time+=ms;},()=>time),/stopped/);
});
test('fragmented BLE packets, setup, rejection, disconnect and cleanup',async()=>{
  const values=[];
  class Char extends EventTarget {
    properties={notify:true,write:true};
    async startNotifications() {}
    async writeValueWithResponse(data) {
      const cmd=new TextDecoder().decode(data).trim();
      values.push(cmd);
      if (cmd==='010C') return;
      const msg=(support[cmd]||'OK')+'\r>';
      for(const piece of [msg.slice(0,2),msg.slice(2)]) {
        this.value=new DataView(new TextEncoder().encode(piece).buffer);
        this.dispatchEvent(new Event('characteristicvaluechanged'));
      }
    }
  }
  const attr=new Char(), device=new EventTarget();
  device.gatt={connected:true,connect:async()=>({getPrimaryService:async()=>({getCharacteristics:async()=>[attr]})}),disconnect(){this.connected=false;}};
  const stops=[];
  const l=createLink(tt,err=>stops.push(err));
  const got=await l.connect({requestDevice:async()=>device});
  assert.deepEqual(got,tt.channels);
  assert.throws(()=>l.ask('04'));
  const waiting=l.ask('010C');
  assert.throws(()=>l.ask('0105'),/busy/);
  device.dispatchEvent(new Event('gattserverdisconnected'));
  await assert.rejects(waiting,/disconnected/);
  assert.equal(stops.length,1);
  assert.equal(device.gatt.connected,false);
  assert.doesNotThrow(()=>values.forEach(tt.allow));
});
test('CSV labels synthetic values and preserves raw bytes',()=>{
  const csv=tt.toCSV([['demo','2026-12-17T00:00:00Z',120,'0x010C','rpm',3144,'rpm','0x3120']]);
  assert.equal(csv.trim().split('\r\n').length,2);
  assert.ok(csv.includes('demo,')&&csv.includes(',0x3120'));
});

test('bench transport cannot send vehicle, reset, protocol change or multi-line commands',()=>{
  for (const c of ['ATI','ATDPN']) {
    assert.equal(tt.allowInfo(c),c+'\r');
    assert.throws(()=>tt.allow(c));
  }
  for (const c of ['ATSP6','ATZ','ATSH7E0','ATD','0100','ATI\r0100','ATDPN\n','',null,...tt.channels.map(c=>'01'+c.pid)])
    assert.throws(()=>tt.allowInfo(c));
  assert.throws(()=>createLink(tt,()=>{},'other'));
});
test('inspection distinguishes auto, reported protocol 6, unsupported and conflicting settings',async()=>{
  for(const [raw,expected,label] of [['A0','A0',/Automatic/],['0','0',/Automatic/],
    ['6','6',/500 kbps/],['a6','A6',/500 kbps/],['A7','A7',/Different/],
    ['? ',null,/unavailable/],['OK',null,/unavailable/],['6\r7',null,/unavailable/]]) {
    const sent=[];
    const data=await tt.inspectAdapter(async cmd=>{
      sent.push(cmd); return cmd==='ATI' ? 'ATI\rELM327 v1.5\r>' : 'AT DPN\r'+raw+'\r>';
    });
    assert.equal(data.identity,'ELM327 v1.5');
    assert.equal(data.protocol,expected);
    assert.match(data.detail,label);
    assert.deepEqual(sent,['ATI','ATDPN']);
  }
});
test('ambiguous adapter identification stops after one request',async()=>{
  for (const identity of ['ATI\r?\r>','\r','OK','NO DATA','ELM\rBOOT','x'.repeat(65)]) {
    const sent=[];
    await assert.rejects(tt.inspectAdapter(async cmd=>{sent.push(cmd);return identity;}),/adapter ID/);
    assert.deepEqual(sent,['ATI']);
  }
});
test('seller GPIO mapping belongs to the C3 only and cannot override TT protocol 6',()=>{
  const hw=require('../hardware/obd-c3.json');
  assert.equal(hw.target,'esp32c3');
  assert.equal(require('../firmware/upstream.json').target,'esp32s3');
  assert.deepEqual([hw.can.rx_gpio,hw.can.tx_gpio,hw.supply_sense.gpio,hw.button.gpio,hw.led.gpio],[6,7,3,9,8]);
  assert.equal(hw.can.seller_spec_bps,1000000);
  assert.equal(hw.can.as_shipped_bps,null);
  assert.equal(hw.supply_sense.vin_divided_by,10);
  assert.equal(hw.supply_sense.tvs_default_fitted,true);
  for(const name of ['first','extended','matched']) assert.equal(tt.profile(tt.first,name).bus.proto,6);
});
