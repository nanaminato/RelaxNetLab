import {chromium} from 'playwright-core';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';

const browser=await chromium.launch({channel:'msedge',headless:true});
try {
  const page=await browser.newPage();
  page.setDefaultTimeout(14000);
  const failures=[];
  page.on('pageerror',error=>failures.push(error.message));
  page.on('response',r=>{if(r.status()>=400)console.log(r.status(),new URL(r.url()).pathname);});
  await page.goto('http://127.0.0.1:5187');
  const click=name=>page.getByRole('button',{name,exact:true}).click();
  await click('Linux 网关实测');
  async function login(token){
    await page.getByLabel('访问令牌').fill(token);
    await click('验证令牌');
    await page.getByText(/实时同步/).waitFor();
  }
  await login(process.env.RELAXNETLAB_READ_TOKEN);
  assert.ok(await page.getByText('启动隔离实测').isDisabled());
  await click('锁定');
  await login(process.env.RELAXNETLAB_TOKEN);
  await click('启动隔离实测');
  await page.getByText('计划丢包 0%').first().waitFor();
  const list=JSON.parse(execFileSync('dotnet',['src/RelaxNetLab.Cli/bin/Debug/net11.0/RelaxNetLab.Cli.dll','gateway','list'],{encoding:'utf8'}));
  assert.equal(list[0].status,'running');
  await click('取消实测');
  await page.getByText('清理已确认').waitFor();
  await page.getByText('恢复回显').waitFor();
  const download=page.waitForEvent('download');
  await page.getByText('导出 CSV').first().click();
  assert.equal((await download).suggestedFilename(),list[0].runId+'.csv');
  await click('TCP 持续连接恢复');
  await click('启动隔离实测');
  await page.getByText(/UDP 对照/).first().waitFor();
  await click('取消实测');
  await page.getByText('清理已确认').waitFor();
  assert.match(await page.locator('small[aria-live]').innerText(),/已取消/);
  await page.getByLabel('测试路径').selectOption('probe');
  assert.ok(await page.getByRole('button',{name:/N10/}).isDisabled());
  await click('启动局域网实测');
  await page.getByText(/入口已就绪/).waitFor();
  await click('取消实测');
  await page.getByText('清理已确认').waitFor();
  await page.getByText('合计',{exact:true}).waitFor();
  assert.match(await page.locator('small[aria-live]').innerText(),/已取消/);
  const search=page.getByLabel('筛选实测记录');
  await search.fill('no-such-record');
  await page.getByText('没有匹配的实测记录').waitFor();
  await search.fill(list[0].runId);
  assert.equal(await page.locator('.entry').count(),1);
  await search.clear();
  if(await page.getByText('下一页').isEnabled()){
    await click('下一页');
    await click('上一页');
  }
  await page.setViewportSize({width:375,height:780});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.goto(pathToFileURL('tools/marker.html').href);
  await page.waitForFunction(()=>{
    const cells=Array.from(document.querySelectorAll('i'));
    if(cells.length!==4 || cells.some(c=>c.offsetWidth!==80))return false;
    const colors=cells.map(c=>getComputedStyle(c).backgroundColor);
    if(colors[0]!=='rgb(0, 255, 255)' || colors[3]!=='rgb(255, 0, 255)')return false;
    window.states??=new Set();
    window.states.add(colors.slice(1,3).join('/'));
    return window.states.size===4;
  });
  assert.deepEqual(failures,[]);
  console.log('PASS Edge operator/read-only, SignalR, CLI visibility, real stage, cancel, cleanup and CSV');
} finally { await browser.close(); }
