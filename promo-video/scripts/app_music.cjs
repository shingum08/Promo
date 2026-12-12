// EzImprovJazz 앱 반주를 원하는 템포로 소리 파일로 뽑기 (재즈 저장소 index.html + Playwright + OfflineAudioContext)
// 쓰는 법: JAZZ=<재즈 저장소> SONG=it-had-to-be-you BPM=88 SEC=92 OUT=music.raw NODE_PATH=$(npm root -g) node app_music.cjs
// 결과는 48kHz 스테레오 s16le. 앞쪽 무음 길이가 매번 달라서, 첫 소리 시각을 찾아 그 직전부터 자른다 (SKILL.md 참고)
const {chromium}=require(process.env.PLAYWRIGHT||'playwright');
const path=require('path'),fs=require('fs'),{execFileSync}=require('child_process');
const root=process.env.JAZZ||'/home/claude/jazz-solo-clu',SEC=+(process.env.SEC||70),SONG=process.env.SONG||'',BPM=+(process.env.BPM||150),SEED=+(process.env.SEED||7);
(async()=>{const b=await chromium.launch(),p=await b.newPage();p.on('pageerror',e=>console.log('ERR',e.message));
  await p.route(/gleitz\.github\.io/,async r=>{const u=r.request().url(),f=(process.env.SND||'/tmp/vid/snd')+'/'+u.split('/').slice(-2).join('_');
    if(!fs.existsSync(f))execFileSync('curl',['-sS','--max-time','30','-o',f,u]);
    await r.fulfill({status:200,headers:{'content-type':'audio/mpeg','access-control-allow-origin':'*'},body:fs.readFileSync(f)})});
  await p.goto('file://'+path.join(root,'index.html'));await p.waitForFunction(()=>typeof playAllInner==='function'&&typeof gen==='function',null,{timeout:60000});await p.waitForTimeout(1200);
  const info=await p.evaluate(async([SONG,BPM,SEED])=>{const opts=[...songSel.options].map(o=>o.value+'|'+o.textContent);
    if(SONG){songSel.value=SONG;songSel.onchange&&songSel.onchange();}
    cur.tone='tenor';if('countBars' in cur)cur.countBars=0;
    const bp=document.getElementById('bpm')||document.querySelector('#bpmIn,input[type=range][id*=bpm]');if(bp){bp.value=BPM;bp.dispatchEvent(new Event('input'));bp.dispatchEvent(new Event('change'))}
    if(typeof cur.bpm!=='undefined')cur.bpm=BPM;
    await new Promise(r=>setTimeout(r,500));await gen(true);
    return {song:songSel.value,opts:opts.filter(o=>/Had|Blues|블루스|Autumn|Satin/i.test(o)).slice(0,12),bpm:cur.bpm,feel:cur.feel,keys:Object.keys(cur).filter(k=>/count|bpm|feel|chor/i.test(k))}},[SONG,BPM,SEED]);
  console.log(JSON.stringify(info));
  const wav=await p.evaluate(async([SEC])=>{const FEEL=(!cur.feel||cur.feel==='auto')?'swing':cur.feel;
    const oac=new OfflineAudioContext(2,48000*SEC,48000),snd=FEEL_SOUND[FEEL],banks={};
    for(const n of [snd.comp,snd.bass,LEAD_SOUND[cur.tone||'tenor']])banks[n]=await decodeSet(oac,n);
    cur.playRange=null;playAllInner(oac,banks,FEEL);const buf=await oac.startRendering();
    const L=buf.getChannelData(0),R=buf.getChannelData(1),n=L.length,out=new Int16Array(n*2);
    for(let i=0;i<n;i++){out[2*i]=Math.max(-1,Math.min(1,L[i]))*32767;out[2*i+1]=Math.max(-1,Math.min(1,R[i]))*32767}
    let s='';const u8=new Uint8Array(out.buffer);for(let i=0;i<u8.length;i+=32768)s+=String.fromCharCode.apply(null,u8.subarray(i,i+32768));
    return {b64:btoa(s),banks:Object.keys(banks).map(k=>k+':'+Object.keys(banks[k]||{}).length)}},[SEC]);
  console.log('banks',wav.banks);fs.writeFileSync((process.env.OUT||'app_music.raw'),Buffer.from(wav.b64,'base64'));await b.close();
})().catch(e=>{console.error(e);process.exit(1)});
