import {chromium} from 'playwright-core';
import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';

const browser = await chromium.launch({channel:'msedge', headless:true});
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(5000);
  const button = name => page.getByRole('button',{name,exact:true});
  await page.goto('http://127.0.0.1:5187');
  await page.getByText('测试概览').waitFor();
  await page.getByText('配置示意 · 未探测').waitFor();
  await page.setViewportSize({width:1366,height:900});
  mkdirSync('reports/layout',{recursive:true});
  await page.screenshot({path:'reports/layout/home.png'});
  await button('网络拓扑').click();
  await button('MSTSC').click();
  await page.locator('.ports b').filter({hasText:'3389'}).first().waitFor();
  assert.equal(await page.locator('.ports b').first().innerText(),'3389');
  await button('局域网回显').click();
  await page.getByText('127.0.0.1',{exact:true}).waitFor();
  for(const width of [320,375,768,1024,1366]){
    await page.setViewportSize({width,height:850});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  }
  await button('报告中心').click();
  await page.getByLabel('筛选预演记录').waitFor();
  await page.goBack();
  await page.locator('.map').waitFor();
  await button('场景预演').click();
  await page.locator('.hit').waitFor();
  mkdirSync('reports/layout',{recursive:true});
  for (const width of [1366,1024,768,375,320]) {
    await page.setViewportSize({width,height:850});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    const ticks = await page.locator('.chart .segment span,.chart .end').evaluateAll(nodes=>
      nodes.map(e=>({left:e.getBoundingClientRect().left,right:e.getBoundingClientRect().right})));
    assert.equal(ticks.length,4);
    assert.ok(ticks.slice(1).every((t,i)=>t.left>=ticks[i].right));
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
