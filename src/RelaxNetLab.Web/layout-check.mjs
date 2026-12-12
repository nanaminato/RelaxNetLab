import {chromium} from 'playwright-core';
import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';

const browser = await chromium.launch({channel:'msedge', headless:true});
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(5000);
  const button = name => page.getByRole('button',{name,exact:true});
  await page.goto('http://127.0.0.1:5187');
  await page.locator('.hit').waitFor();
  mkdirSync('reports/layout',{recursive:true});
  for (const width of [1366,1024,768,375,320]) {
    await page.setViewportSize({width,height:850});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    const chart = await page.locator('.chart').boundingBox();
    const hit = await page.locator('.hit').boundingBox();
    assert.ok(Math.abs(hit.width/chart.width-3/35)<.002);
    if(width===1366 || width===375) await page.screenshot({path:'reports/layout/'+width+'.png',fullPage:true});
  }
  await button('切换深色模式').click();
  await page.reload();
  await button('切换浅色模式').waitFor();
  await page.setViewportSize({width:1280,height:800});
  await page.locator('.hit').waitFor();
  await page.screenshot({path:'reports/layout/dark.png'});
  await button('Linux 网关实测').click();
  await page.getByText('网关控制尚未启用').waitFor();
  await button('返回场景预演').click();
  await page.locator('.hit').waitFor();
  console.log('PASS theme persistence, navigation, chart proportions and 5 viewport widths');
} finally {await browser.close();}
