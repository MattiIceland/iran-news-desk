// usage: node subpng.js cues.json outdir fontsdir
const {chromium}=require('playwright');const fs=require('fs');
const [cuesF,outDir,fontsDir]=process.argv.slice(2);
const cues=JSON.parse(fs.readFileSync(cuesF,'utf8'));
const f=(w,file)=>`@font-face{font-family:V;font-weight:${w};src:url(data:font/ttf;base64,${fs.readFileSync(fontsDir+'/'+file).toString('base64')}) format('truetype')}`;
const css=`${f(800,'Vazirmatn-800.ttf')}${f(500,'Vazirmatn-500.ttf')}
html,body{margin:0;background:transparent}
#box{width:1080px;box-sizing:border-box;padding:70px 80px 64px;text-align:center;
 background:radial-gradient(ellipse closest-side,rgba(6,14,38,.6) 0%,rgba(6,14,38,.32) 60%,rgba(6,14,38,0) 100%)}
.big{position:relative;font:800 58px/1.18 V;white-space:nowrap}
.big .sh{color:transparent;text-shadow:0 2px 2px rgba(0,0,0,.75),0 0 14px rgba(0,0,0,.45)}
.big .fg{position:absolute;inset:0;background:linear-gradient(180deg,#FFF4CF 0%,#F2CF74 45%,#C9932E 100%);
 -webkit-background-clip:text;background-clip:text;color:transparent}
.small{margin-top:6px;font:500 42px/1.5 V;color:#F6F0E2;white-space:nowrap;
 text-shadow:0 2px 3px rgba(0,0,0,.8),0 0 12px rgba(0,0,0,.5)}
[dir=rtl]{direction:rtl;unicode-bidi:isolate}`;
const esc=s=>s.replace(/&/g,'&amp;').replace(/</g,'&lt;');
(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:1080,height:600},deviceScaleFactor:1});
 for(const [i,c] of cues.entries()){
  const bigDir=c.big_rtl?'rtl':'ltr', smDir=c.small_rtl?'rtl':'ltr';
  await p.setContent(`<style>${css}</style><div id=box><div class=big dir=${bigDir}><span class=sh>${esc(c.big)}</span><span class=fg>${esc(c.big)}</span></div><div class=small dir=${smDir}><span>${esc(c.small)}</span></div></div>`);
  await p.evaluate(()=>document.fonts.ready);
  const ov=await p.evaluate(()=>[...document.querySelectorAll('.big .sh,.small span')].map(e=>e.getBoundingClientRect().width));
  if(Math.max(...ov)>920) console.log('OVERFLOW',i,Math.round(ov[0]),Math.round(ov[1]),c.big,'|',c.small);
  const el=await p.$('#box');
  await el.screenshot({path:`${outDir}/${String(i).padStart(4,'0')}.png`,omitBackground:true});
 }
 await b.close();})();
