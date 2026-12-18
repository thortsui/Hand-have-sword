const { chromium } = require('playwright');
(async () => { const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1024, height: 724 } });
  await p.goto('file:///w/preview.html'); await p.screenshot({ path: '/w/preview.png' }); await b.close(); console.log('shot'); })();
