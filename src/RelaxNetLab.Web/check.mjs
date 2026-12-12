import {chromium} from 'playwright-core';
import assert from 'node:assert/strict';

const browser = await chromium.launch({channel:'msedge', headless:true});
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(6500);
  const errors = [];
  page.on('pageerror', error => {console.error(error); errors.push(error);});
  await page.goto('http://127.0.0.1:5187');
  const click = name => page.getByRole('button',{name}).click();
  await click('配置预演');
  await click('开始预演');
  await click('取消预演');
  await page.locator('.entry').getByText('已取消').waitFor();
  await click(/N11/);
  await click('开始预演');
  await page.getByText('取消预演').waitFor();
  await page.reload();
  await page.locator('.entry').getByText('已完成').waitFor();
  assert.equal(await page.locator('.event').count(),5);
  assert.equal(await page.locator('.entry').count(),2);
  await page.setViewportSize({width:375,height:780});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await click(/N01/);
  await page.locator('.hit').waitFor({state:'detached'});
  await click('报告中心');
  const search=page.getByLabel('筛选预演记录');
  await search.fill('N11');
  await page.locator('.entry').getByText('已完成').waitFor();
  assert.equal(await page.locator('.entry').count(),1);
  await page.locator('.entry button').click();
  await page.locator('.hit').waitFor();
  assert.equal(await page.locator('.event').count(),5);
  assert.deepEqual(errors,[]);
  console.log('PASS Edge: cancel, reload, completion, history, mobile width and baseline');
} finally { await browser.close(); }
