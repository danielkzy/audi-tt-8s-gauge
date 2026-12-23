/* TT 8S | single source of truth for SkyGauge profiles and the offline logger. */
'use strict';
const TT = (() => {
  // id, PID, bytes, interval ms, heading, profile unit, display key, decoder
  const defs = [
    ['obd.rpm',             '0C', 2, 250,  'Engine speed',    'rpm', 'rpm',      'rpm'],
    ['obd.coolant_temp',    '05', 1, 1300, 'Coolant',         'C',   'coolant',  'temp'],
    ['obd.oil_temp',        '5C', 1, 1600, 'Engine oil',      'C',   'oil',      'temp'],
    ['obd.intake_temp',     '0F', 1, 1300, 'Intake air',      'C',   'intake',   'temp'],
    ['obd.speed',           '0D', 1, 500,  'Speed',           'km/h','speed',    'byte'],
    ['obd.throttle',        '11', 1, 650,  'Throttle',        '%',   'throttle', 'percent'],
    ['obd.load',            '04', 1, 700,  'Engine load',     '%',   'load',     'percent'],
    ['obd.battery_voltage', '42', 2, 2000, 'ECU voltage',     'mV',  'voltage',  'word'],
    ['veh.map_kpa',         '0B', 1, 400,  'Manifold abs.',   'kPa', 'map',      'byte'],
    ['veh.baro_kpa',        '33', 1, 5000, 'Barometric',      'kPa', 'baro',     'byte'],
    ['veh.spark_deg',       '0E', 1, 500,  'Timing advance',  'deg', 'timing',   'advance'],
    ['veh.stft_b1',         '06', 1, 1200, 'Short trim B1',   '%',   'stft',     'trim'],
    ['veh.ltft_b1',         '07', 1, 2400, 'Long trim B1',    '%',   'ltft',     'trim']
  ];
  const A = ['A',0], AB = ['R',0,16,'be'];
  const k = n => ['k',n];
  const formulas = {
    rpm:     ['(A*256+B)/4',[AB,k(4),'/']],
    temp:    ['A-40',[A,k(40),'-']],
    byte:    ['A',[A]],
    word:    ['A*256+B',[AB]],
    percent: ['A*100/255',[A,k(100),'*',k(255),'/']],
    advance: ['A/2-64',[A,k(2),'/',k(64),'-']],
    trim:    ['(A-128)*100/128',[A,k(128),'-',k(100),'*',k(128),'/']]
  };
  const channels = defs.map(([id,pid,len,ms,label,unit,key,rule]) => {
    const [expr,rpn] = formulas[rule];
    return {id, pid, req:'01'+pid, len, ms, label, unit, key, expr, rpn};
  });
  // audi.cs742 rev 1. Keep the supplied scale constants and operation order.
  // These DIDs are independent of Mode 01 discovery and unverified on this TT.
  const extra = [
    {id:'veh.turbo_rpm', pid:'1040', key:'turbo', label:'Turbo speed', unit:'rpm',
      rpn:[AB,k(399994),'*',k(65535),'/']},
    {id:'veh.charge_air_c', pid:'1041', key:'charge', label:'Charge air', unit:'C',
      rpn:[['R',0,16,'be','s'],k(58.594),'*',k(10000),'/',k(144),'+']},
    {id:'veh.egt_c', pid:'10BC', key:'egt', label:'Exhaust gas', unit:'C',
      rpn:[AB,k(0.625),'*',k(10),'/',k(-273.15),'+']}
  ].map(c=>({...c,req:'22'+c.pid,len:2,ms:1000}));
  const all = [...channels,...extra];
  const first = channels.slice(0,2);
  const byPid = Object.fromEntries(all.map(c => [c.pid,c]));
  function supportsExtras(identity) {
    return typeof identity==='string' && /^TT8S BLE 2\.[1-9]\d*$/.test(identity.trim());
  }
  function profile(set, type) {
    const titles = {first:'TT 8S First Check', extended:'TT 8S CHHC', matched:'TT 8S Detected',
      ea888:'TT 8S EA888 test'};
    const permitted = type==='ea888' || type==='matched' ? all : channels;
    if (!Object.hasOwn(titles,type) || !first.every(c => set.includes(c)) ||
        set.some(c=>!permitted.includes(c)) || new Set(set).size !== set.length)
      throw new Error('A profile needs verified RPM and coolant channels.');
    return {
      schema:'skygauge.vehicle/1', id:'custom.tt8s.'+type, rev:1, name:titles[type],
      defaults:'none',
      bus:{proto:6,hdr:'7E0',gap_ms:60,check_connection:'0100'},
      signals:set.map(c => ({
        id:c.id, ...(c.id.startsWith('veh.') ? {name:c.label} : {}), unit:c.unit,
        rate:'round', period_ms:type==='first' ? (c.pid==='0C' ? 500 : 1500) : c.ms,
        src:[{req:c.req,len:c.len,...(c.expr ? {expr:c.expr} : {}),rpn:c.rpn}]
      }))
    };
  }
  function decode(c,data) {
    if (!c || data?.length !== c.len || !Array.from(data).every(
      n=>Number.isInteger(n) && n>=0 && n<=255)) throw new Error('Unexpected PID data');
    const stack=[];
    for (const op of c.rpn) {
      if (Array.isArray(op)) {
        if (op[0]==='A') stack.push(data[op[1]]);
        else if (op[0]==='R') {
          // Only 16-bit big-endian reads occur in our fixed definitions.
          const raw=data[0]*256+data[1];
          stack.push(op[4]==='s' && raw>=0x8000 ? raw-0x10000 : raw);
        }
        else if (op[0]==='k') stack.push(op[1]);
        else throw new Error('Unknown operand');
      } else {
        const b=stack.pop(), a=stack.pop();
        switch(op) {
          case '+': stack.push(a+b); break;
          case '-': stack.push(a-b); break;
          case '*': stack.push(a*b); break;
          case '/': stack.push(a/b); break;
          default: throw new Error('Unknown operator');
        }
      }
    }
    if (stack.length!==1 || !Number.isFinite(stack[0])) throw new Error('Invalid result');
    return stack[0];
  }
  // Restrict the transport to adapter setup, three support bitmaps and the fixed sensors.
  const init = ['ATE0','ATL0','ATS1','ATH1','ATSP6','ATCAF1','ATSH7E0'];
  const blocks=['00','20','40'];
  const commands=new Set([...init,...blocks.map(pid=>'01'+pid),...all.map(c=>c.req)]);
  const infoCommands=new Set(['ATI','ATDPN']);
  const faultModes=['03','07','0A'];
  const faultCommands=new Set(['ATI',...init,...faultModes]);
  function allow(cmd) {
    if (!commands.has(cmd)) throw new Error('Command outside the fixed read list');
    return cmd+'\r';
  }
  function allowInfo(cmd) {
    if (!infoCommands.has(cmd)) throw new Error('Adapter inspection permits only ATI and ATDPN');
    return cmd+'\r';
  }
  function allowFaults(cmd) {
    if (!faultCommands.has(cmd)) throw new Error('Command outside the engine fault check');
    return cmd+'\r';
  }
  // Inspect only the adapter. Do not issue a reset, a protocol selection or an OBD query.
  async function inspectAdapter(ask) {
    const answer=async cmd=>{
      const reply=await ask(cmd);
      const lines=reply.split(/[\r\n>]+/).map(s=>s.trim())
        .filter(s=>s && s.toUpperCase().replace(/\s/g,'')!==cmd);
      return lines.length===1 && /^[\x20-\x7e]{1,64}$/.test(lines[0]) ? lines[0] : '';
    };
    const identity=await answer('ATI');
    if (!identity || /^(?:\?|OK|ERROR|NO DATA|STOPPED)$/i.test(identity))
      throw new Error('No clear adapter ID from ATI. Check the BLE firmware and power supply.');
    const value=(await answer('ATDPN')).toUpperCase();
    const protocol=/^A?[0-9ABC]$/.test(value) ? value : null;
    let detail='Protocol unavailable. Ask the seller about protocol 6.';
    if (protocol==='6' || protocol==='A6')
      detail='Reports 11-bit CAN at 500 kbps. Vehicle connection untested.';
    else if (protocol==='0' || protocol==='A0')
      detail='Automatic selection. No CAN speed confirmed.';
    else if (protocol)
      detail='Different protocol selected. Check protocol 6 support before connecting to the TT.';
    return {identity,protocol,detail};
  }
  // TT8S BLE 2.1 returns one unpadded 7E8 single frame for these DIDs.
  // Reject extra lines, negatives, other identifiers and partial responses.
  function parseDid(text,pid) {
    if (typeof text!=='string') return null;
    const s=text.trim().replace(/>$/,'').trim().replace(/[ \t]/g,'').toUpperCase();
    if (!/^7E80562[0-9A-F]{8}$/.test(s) || s.slice(7,11)!==pid) return null;
    return [parseInt(s.slice(11,13),16),parseInt(s.slice(13),16)];
  }
  // ATH1 with automatic CAN formatting: 7E8, single-frame length, 41, PID, payload.
  // Ignore echoes, other ECUs and truncated replies. Never use an arbitrary first match.
  function parse(text,pid) {
    if (extra.includes(byPid[pid])) return parseDid(text,pid);
    const n=blocks.includes(pid) ? 4 : byPid[pid]?.len;
    if (!n) return null;
    const matches=[];
    for (const line of text.toUpperCase().split(/[\r\n>]+/)) {
      const s=line.replace(/[ \t]/g,'').replace(/^SEARCHING\.+/,'');
      if (!/^7E8[0-9A-F]+$/.test(s) || s.length%2!==1 || s.length>19) continue;
      const b=s.slice(3).match(/../g)?.map(x=>parseInt(x,16));
      if (b?.[0]!==n+2 || b[1]!==0x41 || b[2]!==parseInt(pid,16) || b.length<n+3) continue;
      matches.push(b.slice(3,3+n));
    }
    return matches.length===1 ? matches[0] : null;
  }
  function bitmap(base,bytes) {
    if (!blocks.includes(base) || bytes?.length!==4) throw new Error('Invalid PID support mask');
    const set=new Set();
    for(let i=0;i<32;i++) if(bytes[i>>3] & (128>>(i%8)))
      set.add((parseInt(base,16)+i+1).toString(16).padStart(2,'0').toUpperCase());
    return set;
  }
  async function setupEngine(ask) {
    for (const cmd of init) {
      const reply=await ask(cmd);
      if(!reply.toUpperCase().split(/[\r\n>]+/).some(s=>s.trim()==='OK'))
        throw new Error('Adapter rejected '+cmd+'. Check ELM327 BLE firmware.');
    }
  }
  // TT8S BLE 2.x sends unpadded, header-on ISO-TP frames. An empty list requires
  // a complete positive response with count zero. Missing or corrupt data is null.
  function parseFaults(text,mode) {
    if (!faultModes.includes(mode) || typeof text!=='string' || text.length>1024) return null;
    const lines=text.trim().replace(/>$/,'').trim().toUpperCase().split(/[\r\n]+/);
    if (lines.length>19) return null;
    const payload=[];
    let length;
    for (const [i,line] of lines.entries()) {
      if (!/^7E8(?: [A-F0-9]{2}){2,8}$/.test(line)) return null;
      const frame=line.slice(4).split(' ').map(x=>parseInt(x,16));
      const pci=frame.shift();
      if (!i) {
        if (pci===0x10) {
          length=frame.shift();
          if (length<8 || length>130 || frame.length!==6) return null;
        } else {
          length=pci;
          if (length>7 || frame.length!==length) return null;
        }
      } else if (pci!==(0x20 | (i & 15)) || frame.length!==Math.min(7,length-payload.length)) {
        return null;
      }
      payload.push(...frame);
    }
    if (payload.length!==length || payload[0]!==0x40+parseInt(mode,16) ||
        length!==2+2*payload[1]) return null;
    const codes=[];
    for (let i=2;i<length;i+=2) {
      const word=payload[i]*256+payload[i+1];
      if (!word) return null;
      codes.push('PCBU'[word>>14]+(word&0x3fff).toString(16).toUpperCase().padStart(4,'0'));
    }
    return codes;
  }
  async function readFaults(ask) {
    if (!/^TT8S BLE 2\.\d+$/.test((await ask('ATI')).trim()))
      throw new Error('Select OBDII-TT8S with TT8S BLE 2.x firmware to read engine codes.');
    await setupEngine(ask);
    const results=[];
    for (const mode of faultModes)
      results.push(parseFaults(await ask(mode),mode));
    return results;
  }
  async function discover(ask) {
    await setupEngine(ask);
    const supported=new Set();
    for(const base of blocks) {
      if (base!=='00' && !supported.has(base)) break;
      const bytes=parse(await ask('01'+base),base);
      if (!bytes) {
        if(base!=='00') break;
        throw new Error('No valid 7E8 reply. Check ignition, adapter format and protocol.');
      }
      for(const pid of bitmap(base,bytes)) supported.add(pid);
    }
    const selected=channels.filter(c=>supported.has(c.pid));
    if (!first.every(c=>selected.includes(c)))
      throw new Error('RPM or coolant missing from engine support mask. Check the adapter.');
    return selected;
  }
  function fresh(samples,key,now) {
    const s=samples[key];
    if (!s || now<s.time || now-s.time>s.ttl) return null;
    return s.value;
  }
  function pressure(samples,now) {
    const map=fresh(samples,'map',now), baro=fresh(samples,'baro',now);
    if (map===null || baro===null || map<=0 || baro<=0 || map>=255 || baro>=255) return null;
    return (map-baro)/100;
  }
  function toCSV(rows) {
    const head='source,utc,elapsed_ms,pid_hex,channel,value,unit,data_hex';
    return [head,...rows.map(r=>r.join(','))].join('\r\n')+'\r\n';
  }
  return {channels,extra,supportsExtras,first,byPid,profile,decode,allow,allowInfo,inspectAdapter,allowFaults,parseFaults,readFaults,
    parse,bitmap,discover,fresh,pressure,toCSV};
})();
if (typeof module!=='undefined') module.exports=TT;
