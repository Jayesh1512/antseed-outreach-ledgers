#!/usr/bin/env node
/**
 * tools/shot-dashboard.js - render dashboard.html and capture it at two sizes.
 *   node tools/shot-dashboard.js [file.html]
 * Writes /tmp/dash-desktop.png (1440x950) and /tmp/dash-mobile.png (430x932).
 */
const path = require('path');
const fs = require('fs');
const os = require('os');
const { chromium } = require('playwright-core');

const FILE = process.argv[2] || path.join(__dirname, '..', 'dashboard.html');
const EXE = path.join(os.homedir(), 'Library/Caches/ms-playwright/chromium-1255/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing');

(async () => {
  const url = 'file://' + path.resolve(FILE);
  const browser = await chromium.launch({ executablePath: EXE });
  for (const [name, w, h] of [['desktop', 1440, 950], ['mobile', 430, 932]]) {
    const page = await browser.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 2 });
    await page.goto(url, { waitUntil: 'load' });
    await page.waitForTimeout(400);   // fonts settle, no motion to wait for
    await page.screenshot({ path: `/tmp/dash-${name}.png`, fullPage: name === 'desktop' });
    console.log(`${name} -> /tmp/dash-${name}.png`);
    await page.close();
  }
  await browser.close();
  process.exit(0);
})().catch(e => { console.error('FATAL', e.message); process.exit(1); });
