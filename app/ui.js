'use strict';
(() => {
  const $=id=>document.getElementById(id);
  const hero=[['oil','Engine oil','°C'],['coolant','Coolant','°C'],['intake','Intake air','°C'],['boost','Manifold rel.','bar']];
  const detail=[['map','Manifold absolute','kPa'],['baro','Atmospheric pressure','kPa'],
    ['timing','Timing advance','°'],['load','Calculated load','%'],['throttle','Throttle position','%'],
    ['stft','Short fuel trim · B1','%'],['ltft','Long fuel trim · B1','%'],['voltage','ECU voltage','V']];
  for (const [container,group] of [['hero',hero],['list',detail]]) {
    for (const [key,label,unit] of group) {
      const div=document.createElement('div');
      div.className=container==='hero'?'tile':'row';
      div.innerHTML='<span class="'+(container==='hero'?'label':'')+'">'+label+
        '</span><strong><span id="'+key+'">—</span><span class="unit">'+unit+'</span></strong>';
      $(container).append(div);
    }
  }
  function pos(value,r=143) {
    const a=(135+value*33.75)*Math.PI/180;
    return [180+r*Math.cos(a),174+r*Math.sin(a)];
  }
  const arc=v=>v>0?'M '+pos(0)+' A143 143 0 '+(v*33.75>180?1:0)+' 1 '+pos(v):'';
  $('scale').setAttribute('d',arc(8));
  for(let i=0;i<=40;i++) {
    const major=i%5===0;
    const tick=document.createElementNS('http://www.w3.org/2000/svg','path');
    tick.setAttribute('d','M '+pos(i/5,134)+' L '+pos(i/5,major?123:129));
    tick.setAttribute('stroke',major?'#b5bdc7':'#535a66');
    tick.setAttribute('stroke-width',major?'2':'1');
    $('ticks').append(tick);
    if(major) {
      const text=document.createElementNS('http://www.w3.org/2000/svg','text');
      const [x,y]=pos(i/5,109);
      text.setAttribute('x',x);text.setAttribute('y',y+4);
      text.setAttribute('class','tick');text.textContent=i/5;
      $('ticks').append(text);
    }
  }
  let samples={}, counts={}, rows=[], state='preview', source='demo';
  let start=0, duration=0, link=null, inspection=null, demoTimer=null, unsaved=false;
  const now=()=>performance.now();
  const running=()=>['live','pairing','demo'].includes(state);
  const ready=()=>TT.channels.filter(c=>(counts[c.pid]||0)>=2);
  function show(message,kind='') {
    $('notice').textContent=message;
    $('notice').className='hint '+kind;
  }
  function setState(s,notice,kind='') {
    state=s;
    const labels={preview:'Demo data',demo:'Demo running',pairing:'Connecting',live:'Live · OBD',stopped:'Stopped'};
    $('mode').className='status '+(kind || (s==='live'?'live':s==='stopped'?'idle':''));
    $('mode').textContent=labels[s];
    $('connect').textContent=(s==='pairing'||s==='live')?'Disconnect':'Connect to car';
    $('inspect').disabled=running();
    $('demo').disabled=(s==='pairing'||s==='live');
    $('demo').textContent=s==='demo'?'Stop demo':'Run demo';
    show(notice,kind);
    render();
  }
  function render() {
    const time=now();
    if (running()) duration=time-start;
    const read=key=>TT.fresh(samples,key,time);
    function display(key,value,dp=0) {
      $(key).textContent=value===null?'—':value.toFixed(dp);
    }
    const rpm=read('rpm');
    display('rpm',rpm);display('speed',read('speed'));
    $('progress').setAttribute('d',arc(Math.min(8,(rpm??0)/1000)));
    $('dialDesc').textContent=$('mode').textContent+' · '+$('rpm').textContent+' rpm · '+$('speed').textContent+' km/h';
    for(const [key] of [...hero,...detail]) {
      if(key==='boost') display(key,TT.pressure(samples,time),2);
      else if(key==='voltage') display(key,read(key)===null?null:read(key)/1000,2);
      else display(key,read(key),['timing','load','throttle','stft','ltft'].includes(key)?1:0);
    }
    $('available').textContent=state==='preview'?'Sample':Object.keys(counts).length+' / '+TT.channels.length+' seen';
    $('session').textContent=state==='preview'?'Session log':source==='demo'?'Demo log':'Adapter log';
    $('info').textContent=rows.length?Math.floor(duration/60000)+'m '+Math.floor(duration/1000%60)+'s  ·  '+rows.length+' samples':'No samples recorded';
    $('csv').disabled=!rows.length;
    $('matched').disabled=source!=='live' || !TT.first.every(c=>ready().includes(c));
  }
  function record(c,data,preview=false) {
    const value=TT.decode(c,data), time=now();
    samples[c.key]={value,time,ttl:preview?Infinity:Math.max(3800,c.ms*3)};
    if(preview) return;
    counts[c.pid]=(counts[c.pid]||0)+1;
    const hex=data.map(n=>n.toString(16).padStart(2,'0').toUpperCase()).join('');
    rows.push([source,new Date().toISOString(),Math.round(time-start),'0x01'+c.pid,c.key,+value.toFixed(4),c.unit,'0x'+hex]);
    unsaved=true;
    if(rows.length>=60000) stop('Log full. Save CSV to keep these readings.');
  }
  function demo(preview=false) {
    const t=preview?0:(now()-start)/1000;
    const wave=Math.sin(t*.6), rpm=2380+Math.round(1260*wave);
    const values=[rpm*4,131,137,77,60+Math.round(24*wave),84+Math.round(52*wave),
      118+Math.round(72*wave),13900+Math.round(50*wave),140+Math.round(80*wave),101,
      146+Math.round(16*wave),125+Math.round(5*wave),130];
    TT.channels.forEach((c,i)=>{
      if (!preview && state!=='demo') return;
      const n=values[i];
      record(c,c.len===2?[n>>8,n&255]:[n],preview);
    });
  }
  function reset(next) {
    if (rows.length && source==='live' && unsaved && !confirm('Discard unsaved live samples and start a new session?')) return false;
    if (demoTimer!==null) clearInterval(demoTimer);
    $('report').hidden=true;
    demoTimer=null;
    start=now();duration=0;source=next;rows=[];counts={};samples={};unsaved=false;
    return true;
  }
  function stop(message,kind='') {
    const old=link;link=null;
    if (demoTimer!==null) clearInterval(demoTimer);
    demoTimer=null;
    duration=now()-start;
    samples={};
    old?.close();
    setState('stopped',message,kind);
  }
  // This path never switches into live mode or clears a previous log.
  function endInspection(message,error=false) {
    const old=inspection;
    inspection=null;
    old?.close();
    $('report').hidden=false;
    $('report').className=error?'error':'';
    $('report').textContent=message;
    $('inspect').textContent='Check adapter only';
    $('connect').disabled=false;
    $('demo').disabled=false;
  }
  $('inspect').onclick=async()=>{
    if (running()) return;
    if (inspection) return endInspection('Adapter check cancelled.');
    if (!navigator.bluetooth || !window.isSecureContext)
      return endInspection('Bluetooth unavailable here. Open the saved page in a supported Chrome context.',true);
    $('connect').disabled=true;
    $('demo').disabled=true;
    $('inspect').textContent='Cancel check';
    $('report').hidden=false;
    $('report').className='';
    $('report').textContent='Select your BLE OBD adapter. Checking its ID and protocol only.';
    const active=createLink(TT,err=>{
      if (inspection===active) endInspection(err?.message||'Adapter disconnected.',true);
    },'inspect');
    inspection=active;
    try {
      const result=await active.connect(navigator.bluetooth);
      if (inspection!==active) return;
      const {identity,protocol,detail}=result;
      endInspection('ID · '+identity+'  /  Protocol · '+(protocol??'unknown')+'. '+detail+' Disconnected.');
    } catch(err) {
      if (inspection===active)
        endInspection(err.name==='NotFoundError'?'No adapter selected.':err.message,true);
    }
  };
  $('demo').onclick=()=>{
    if(state==='demo') return stop('Demo stopped. You can save the simulated CSV below.');
    if(!reset('demo')) return;
    setState('demo','Simulated data only. No Bluetooth connection or vehicle requests.');
    demo();render();
    demoTimer=setInterval(demo,400);
  };
  $('connect').onclick=async()=>{
    if(link) return stop('Disconnected. Save your readings below before closing.');
    if (!navigator.bluetooth || !window.isSecureContext)
      return show('Bluetooth unavailable here. Use a supported Chrome browser in a secure context, or try the demo.','error');
    if(!reset('live')) return;
    setState('pairing','Choose your BLE ELM327 adapter only. Keep the car parked.');
    const active=createLink(TT,error=>{
      if(link===active) stop(error?.message||'Disconnected.',error?'error':'');
    });
    link=active;
    try {
      const selected=await active.connect(navigator.bluetooth);
      if(link!==active) return;
      setState('live',selected.length+' channels advertised. Wait for actual readings before saving the profile.');
      await pollTT(TT,active,selected,()=>link===active,record);
    } catch(err) {
      if(link===active) stop(err.name==='NotFoundError'?'Adapter selection cancelled or no compatible device found.':err.message,'error');
    }
  };
  function download(name,data,mime) {
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([data],{type:mime}));
    a.download=name;
    document.body.append(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  }
  $('csv').onclick=()=>{
    if(!rows.length) return;
    const stamp=rows[0][1].replace(/[:.]/g,'-');
    download('tt8s-'+source+'-'+stamp+'.csv',TT.toCSV(rows),'text/csv;charset=utf-8');
    unsaved=false;
  };
  $('matched').onclick=()=>{
    if(source!=='live' || $('matched').disabled) return;
    const subset=ready();
    download('tt8s-matched.vehicle.json',JSON.stringify(TT.profile(subset,'matched'),null,2)+'\n','application/json');
    show('Profile generated with '+subset.length+' channels. Verify the readings before importing.');
  };
  window.addEventListener('beforeunload',event=>{
    if(source==='live' && unsaved) { event.preventDefault(); event.returnValue=true; }
  });
  window.addEventListener('pagehide',()=>{
    if(inspection) endInspection('Adapter check stopped.');
    if(running()) stop('Paused. Reconnect to start again.');
  });
  demo(true);render();
  setInterval(()=>{if(running()) render();},250);
})();
