// HD capture for hero sites: page animations slowed to RATE, screenshot per step, timestamps scaled back to real time.
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs');
const BASE = '/home/user/rahiseko-alt/codex-site-1126/sites/';
const OUT = '/home/user/Motion-Agent/jobs/vern-cm-jp/assets/captures/hd/';
const RATE = 0.3, SHOTS = 230, HOLD = 40, STEP = 9;
(async () => {
  const b = await chromium.launch(); let port = 4510;
  for (const s of process.argv.slice(2)) {
    port++;
    const dir = fs.existsSync(BASE + s + '/dist/index.html') ? BASE + s + '/dist' : BASE + s + '/site';
    const srv = spawn('python3', ['-m','http.server',String(port),'--bind','127.0.0.1','--directory',dir], {stdio:'ignore'});
    await new Promise(r => setTimeout(r, 800));
    const od = OUT + s + '/'; fs.rmSync(od, {recursive:true, force:true}); fs.mkdirSync(od, {recursive:true});
    const ctx = await b.newContext({ viewport:{width:390,height:693}, deviceScaleFactor:2.7692, isMobile:true, hasTouch:true });
    const p = await ctx.newPage(); const cdp = await ctx.newCDPSession(p);
    await cdp.send('Animation.enable'); await cdp.send('Animation.setPlaybackRate', {playbackRate: RATE});
    const t0 = Date.now();
    await p.goto(`http://127.0.0.1:${port}/`, {waitUntil:'domcontentloaded'});
    const meta = [];
    for (let i = 0; i < SHOTS; i++) {
      if (i >= HOLD) await p.evaluate(d => window.scrollBy(0, d), STEP);
      const name = String(i).padStart(4,'0') + '.jpg';
      await p.screenshot({path: od + name, type:'jpeg', quality:88});
      meta.push([name, (Date.now() - t0) / 1000 * RATE]);
    }
    fs.writeFileSync(od + 'meta.json', JSON.stringify({site:s, rate:RATE, step:STEP, hold:HOLD, frames:meta}));
    console.log(s, meta.length, meta[meta.length-1][1].toFixed(2), 's');
    await ctx.close(); srv.kill();
  }
  await b.close();
})();
