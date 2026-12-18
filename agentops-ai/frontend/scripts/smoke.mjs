/**
 * Browser smoke test against the already-running frontend/backend.
 * Run: npx playwright install chromium && npm run test:e2e
 * Uses a new demo workflow; run with a local development database.
 */
import { chromium } from 'playwright';
const browser = await chromium.launch({headless:true,...(process.env.BROWSER_EXECUTABLE ? {executablePath:process.env.BROWSER_EXECUTABLE,args:["--no-sandbox"]}: {})});
try {
  const page=await browser.newPage({viewport:{width:1440,height:900}});
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(process.env.AGENTOPS_UI_URL||'http://127.0.0.1:5173',{waitUntil:'networkidle'});
  await page.locator('.system-indicator').filter({hasText:'API connected'}).waitFor({timeout:15000});
  await page.getByRole('button',{name:/Support operations/}).click();
  await page.getByRole('textbox',{name:'Workspace',exact:true}).fill('smoke-'+Date.now());
  await page.getByRole('button',{name:'Start workflow'}).click();
  await page.getByRole('heading',{name:'Human approval required'}).waitFor({timeout:15000});
  await page.getByRole('button',{name:'Approve & execute'}).click();
  await page.locator('.detail-id .status.completed').waitFor({timeout:30000});
  await page.getByRole('button',{name:'Report',exact:true}).click();
  await page.getByRole('heading',{name:'Workflow findings'}).waitFor();
  await page.getByText('Evidence sources').waitFor();
  await page.getByRole('button',{name:'Evaluation',exact:true}).click();
  await page.getByText('Quality threshold met').waitFor();
  await page.getByRole('button',{name:'Agent memory',exact:true}).click();
  await page.getByText('Analyze support operations metrics and identify automation savings opportunities.',{exact:true}).waitFor();
  await page.setViewportSize({width:390,height:844});
  await page.getByRole('button',{name:'Open navigation'}).click();
  await page.getByRole('button',{name:'Overview',exact:true}).click();
  await page.waitForTimeout(260);
  if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth)) throw Error('Mobile horizontal overflow');
  if(errors.length)throw Error(errors.join('\n'));
  console.log('UI smoke passed: template, approval, execution, report, evaluation, memory, responsive layout.');
} finally {
  await browser.close();
}
