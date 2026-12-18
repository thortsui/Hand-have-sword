(async () => { const { chromium } = require('playwright'); const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1024, height: 960 } });
  await p.goto('file:///w/preview.html'); await p.screenshot({ path: '/w/preview.png' }); await b.close(); console.log('shot'); })();
