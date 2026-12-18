const { chromium } = require('playwright');
(async () => { const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1024, height: 600 } }); await p.goto('file:///w/preview.html'); await p.screenshot({ path: '/w/preview.png', fullPage: true }); await b.close(); })();
