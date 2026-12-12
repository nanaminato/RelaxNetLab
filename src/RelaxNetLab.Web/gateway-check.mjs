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
  await click('场景编辑器');
  await page.getByLabel('场景名称').fill('隔离联调');
  for(let n=1;n<=3;n++)await page.getByLabel('阶段 '+n+' 时长').fill('2');
  await page.getByLabel('阶段 3 时长').fill('3');
  await page.getByLabel('协议').selectOption('udp');
  await click('保存场景');
  await page.getByText(/已保存 · 隔离联调/).waitFor();
  await click('载入弱网对照预设');
  await click('保存场景');
  await page.getByText(/已保存 · UDP 弱网/).waitFor();
  await page.setViewportSize({width:1366,height:950});
  await page.screenshot({path:'reports/layout/impairment.png'});
  await page.setViewportSize({width:375,height:800});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.setViewportSize({width:1366,height:950});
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
  await page.getByLabel('已保存的场景').selectOption({label:'隔离联调'});
  await click('启动隔离实测');
  await page.locator('lab-report').getByText(/隔离联调/).waitFor();
  await page.locator('lab-report').getByText('已完成',{exact:true}).waitFor();
  await page.locator('lab-report').getByText('清理已确认').waitFor();
  await page.getByLabel('已保存的场景').selectOption({label:'UDP 弱网与突发排队'});
  await click('启动隔离实测');
  await page.locator('lab-report').getByText(/UDP 弱网与突发排队/).waitFor();
  await page.locator('lab-report').getByText('已完成',{exact:true}).waitFor({timeout:25000});
  assert.equal(await page.locator('.train').count(),3);
  await page.locator('.train').getByText(/回显载荷/).first().waitFor();
  await page.getByLabel('已保存的场景').selectOption('');
  await page.locator('.option[aria-pressed=true]').filter({hasText:'N11'}).waitFor();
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
  await page.getByLabel('已保存的场景').locator('option').filter({hasText:'UDP 弱网'}).waitFor({state:'detached'});
  await page.getByLabel('测试路径').selectOption('desk');
  await page.getByLabel('已保存的场景').selectOption({label:'隔离联调'});
  await page.getByText(/包级测试/).waitFor();
  await page.getByLabel('测试路径').selectOption('probe');
  await page.getByLabel('已保存的场景').selectOption({label:'隔离联调'});
  await click('启动局域网实测');
  await page.getByText(/入口已就绪/).waitFor();
  await page.locator('lab-report').getByText('已完成',{exact:true}).waitFor({timeout:20000});
  await page.getByText('内核链路累计丢弃量').waitFor();
  await page.getByLabel('已保存的场景').selectOption('');
  assert.ok(await page.getByRole('button',{name:/N10/}).isDisabled());
  await click('启动局域网实测');
  await page.getByText(/入口已就绪/).waitFor();
  await page.locator('.entry button:first-child').nth(1).click();
  await click('返回当前实测');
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
  // Deterministic comparison fixtures are scoped to this browser after live tests.
  const sample = (id, scenarioId, delay) => ({
    runId:id.repeat(8),mode:'linux-isolated',scenarioId,status:'completed',started:'2026-01-01T00:00:00Z',
    events:[
      {kind:'stage',sequence:1,atMs:0,lossPercent:0,tcpMs:delay,udpMs:1.2},
      {kind:'stage',sequence:2,atMs:12010,lossPercent:100,tcpMs:1.8,udpMs:null},
      {kind:'stage',sequence:3,atMs:15006,lossPercent:0,tcpMs:1.3,udpMs:delay+1.5}
    ]
  });
  await page.route('**/api/v1/gateway/runs',route=>route.fulfill({
    json:[sample('a','N11',0),sample('b','N11',4),sample('c','N10',9),
      {...sample('d','N11',6),status:'cancelled'}, {...sample('e','N11',7),mode:'lan-desk'}]
  }));
  await click('刷新');
  const compare=page.getByLabel('同路径同场景对比');
  await compare.waitFor();
  assert.equal(await compare.locator('option').count(),2);
  await compare.selectOption('bbbbbbbb');
  await page.locator('lab-summary .secondary').first().waitFor();
  await page.setViewportSize({width:1366,height:900});
  await page.getByLabel('测试路径').selectOption('');
  await page.evaluate(()=>window.scrollTo(0,0));
  await page.screenshot({path:'reports/layout/gateway-example.png'});
  await page.setViewportSize({width:375,height:780});
  assert.deepEqual(await page.locator('lab-summary strong').allTextContents(),['0 ms','4 ms','1.2 ms','1.2 ms','1.8 ms','1.8 ms','超时','超时','1.3 ms','1.3 ms','1.5 ms','5.5 ms']);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.locator('.entry button:first-child').nth(1).click();
  await page.locator('lab-report p').filter({hasText:'bbbbbbbb'}).first().waitFor();
  assert.equal(await compare.inputValue(),'');
  assert.equal(await page.locator('lab-summary .secondary').count(),0);
  await page.unroute('**/api/v1/gateway/runs');
  await click('报告中心');
  await click('网关实测报告');
  await login(process.env.RELAXNETLAB_READ_TOKEN);
  await page.getByLabel('筛选实测记录').waitFor();
  assert.equal(await page.getByLabel('测试路径').count(),0);
  assert.equal(await page.locator('.start,.stop').count(),0);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await click('网关设备');
  await click('检查连接');
  await page.getByText('SSH 验证成功').waitFor();
  assert.equal(await page.locator('.tool').count(),4);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.setViewportSize({width:1366,height:900});
  await page.screenshot({path:'reports/layout/device.png'});
  const health='http://127.0.0.1:5187/api/v1/gateway/health';
  assert.equal((await page.request.get(health)).status(),401);
  const headers={Authorization:'Bearer '+process.env.RELAXNETLAB_READ_TOKEN};
  const first=await (await page.request.get(health,{headers})).json();
  const second=await (await page.request.get(health,{headers})).json();
  assert.equal(first.checkedAt,second.checkedAt);
  assert.equal(first.device.host,'192.168.1.4');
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
