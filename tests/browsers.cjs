/* The explorer in every browser engine students use: Chromium (Chrome, Edge), WebKit (Safari on iPhone, iPad and Mac)
   and Firefox, on a laptop and on a phone. The full checks in e2e.cjs run in Chromium; these walk through what a
   student does most, in each engine, and fail on any page error.

   node tests/browsers.cjs                    # every engine
   node tests/browsers.cjs webkit firefox     # some of them
   APP_URL=https://wslsa.github.io/degree-pathway-copy/ node tests/browsers.cjs   # the live site
   On a failure, a screenshot of the page is saved to test-results/. */
const path = require('path');
const fs = require('fs');
const pw = require('playwright');

const ROOT = path.resolve(__dirname, '..');
// APP_URL runs it against a published copy, such as the live site, in place of the local build
const APP = process.env.APP_URL || 'file:///' + path.join(ROOT, 'dist', 'wslsa-pathway-explorer.html').replace(/\\/g, '/');
const OUT = path.join(ROOT, 'test-results');
// the explorer's page on the WSLSA website: its code in the narrow column of a page there, under the menu
const PAGE = 'https://wslsa.com.au/public/pages/degree-explorer';
const WEBSITE = '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Degree Explorer</title></head><body style="margin:0"><nav style="height:70px">WSLSA</nav><main><div style="max-width:900px;margin:0 auto;padding:32px;overflow:auto">' +
  fs.readFileSync(path.join(ROOT, 'dist', 'wslsa-website-page.txt'), 'utf8') + '</div></main><footer style="height:220px">WSLSA</footer></body></html>';
const ENGINES = process.argv.slice(2).length ? process.argv.slice(2) : ['chromium', 'webkit', 'firefox'];
const RESULTS = [
  'Subject Results', '2785 - Bachelor of Accounting/Bachelor of Laws',
  '2024 LAWS1003 Fundamentals of Australian Law C 66 10 ✓ Autumn', '2024 ACCT1005 Accounting in Context D 73 10 ✓ Autumn',
  '2024 LAWS2004 Criminal Law C 64 10 ✓ Autumn', '2024 LAWS1009 Legal Analysis and Critique D 72 10 ✓ Spring',
  '2025 LAWS2003 Contracts C 69 10 ✓ Autumn', '2025 ECON2002 Corporate Financial Management P 62 10 ✓ Spring',
  'Total Credit Points Required 400',
];

let failures = 0;
let passes = 0;
function check(ok, msg) { if (ok) passes++; else { failures++; console.log('FAIL', msg); } }

async function walk(browser, engine, device) {
  const tag = engine + (device ? ' ' + device : ' laptop');
  const opts = device ? Object.assign({}, pw.devices[device]) : { viewport: { width: 1360, height: 900 } };
  if (engine === 'firefox') delete opts.isMobile; // Firefox has no mobile emulation; its size and touch still apply
  const context = await browser.newContext(Object.assign(opts, { reducedMotion: 'reduce' }));
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', m => { if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) errors.push(m.text()); });
  page.on('dialog', d => d.accept());
  await page.addInitScript(() => { try { localStorage.setItem('wslsa-2027-tour-dismissed', '1'); } catch (e) { /* about:blank */ } });
  const step = async (name, fn) => {
    try { await fn(); } catch (e) {
      failures++;
      console.log('FAIL', tag + ': ' + name + ': ' + e.message.split('\n')[0]);
      fs.mkdirSync(OUT, { recursive: true });
      await page.screenshot({ path: path.join(OUT, (tag + ' ' + name).replace(/[^a-z0-9]+/gi, '-') + '.png'), fullPage: false }).catch(() => {});
    }
  };
  const press = sel => page.evaluate(s => { const e = document.querySelector(s); if (!e) throw new Error('no ' + s); e.click(); }, sel);
  const ctx = () => page.evaluate(() => { const c = WSLSA.context(); return { total: c.totalCP, n: c.slots.length, done: c.doneCP, edit: !!c.edit }; });

  await step('opens', async () => {
    await page.goto(APP);
    await page.waitForFunction(() => !!window.WSLSA && document.querySelectorAll('#grid .subj').length > 0);
    await page.evaluate(() => WSLSA.setNow('2026-11-09'));
    check(/WSLSA Degree Explorer/.test(await page.title()), tag + ': the title should name the site');
  });
  await step('every degree draws', async () => {
    const bad = await page.evaluate(() => {
      const seen = {};
      return WSLSA.keys().filter(k => !seen[k.split('|')[0]] && (seen[k.split('|')[0]] = 1)).map(k => {
        WSLSA.select(k);
        const c = WSLSA.context();
        const cards = document.querySelectorAll('#grid .subj').length;
        return c.totalCP === c.deg.cp && cards === c.slots.length && !/undefined|NaN|\[object/.test(document.getElementById('app').innerText) ? '' : k + ' ' + c.totalCP + '/' + c.deg.cp + ' ' + cards + '/' + c.slots.length;
      }).filter(Boolean);
    });
    check(!bad.length, tag + ': every degree should draw its whole pathway, got ' + bad.join('; '));
  });
  await step('goes between the pages', async () => {
    await page.evaluate(() => WSLSA.select('2785|BASE'));
    for (const [to, holds] of [['checks', '#advisory .sheet-head'], ['subjects', '#cat-results tbody tr'], ['degree', '#details .structure-row']]) {
      await page.click('.page-tab[data-page="' + to + '"]');
      check(await page.isVisible(holds) && await page.isHidden('#grid'), tag + ': the ' + to + ' page should open on its own');
    }
    await page.goBack();
    await page.waitForFunction(() => document.body.dataset.page === 'subjects');
    await page.click('.page-tab[data-page="plan"]');
    check(await page.isVisible('#grid') && await page.isVisible('#shelf'), tag + ': the plan should come back');
  });
  await step('the shelf reads across', async () => {
    const books = await page.$$eval('#dmap .bk:not(.open)', b => b.map(x => { const r = x.getBoundingClientRect(); const t = x.querySelector('span'); return r.width > r.height * 1.5 && getComputedStyle(t).writingMode === 'horizontal-tb' && t.getClientRects().length > 0 && t.scrollWidth <= x.clientWidth + 1; }));
    check(books.length > 25 && books.every(Boolean), tag + ': every book should lie flat with its whole code showing, got ' + books.filter(x => !x).length + ' of ' + books.length + ' that do not');
  });
  await step('the shelf folds and drops down', async () => {
    const tall = () => page.evaluate(() => Math.round(document.getElementById('shelf-body').getBoundingClientRect().height));
    const was = await tall();
    await press('#shelf-btn');
    await page.waitForFunction(() => document.getElementById('shelf-body').getBoundingClientRect().height < 1);
    check(await page.isHidden('#tracker'), tag + ': the folded shelf should leave only its bar');
    await page.evaluate(() => document.getElementById('year-3').scrollIntoView());
    await press('#shelf-btn');
    await page.waitForFunction(h => document.getElementById('shelf-body').getBoundingClientRect().height > h * 0.6, was);
    check(await page.evaluate(() => document.getElementById('shelf').classList.contains('is-drop') && document.getElementById('shelf').getBoundingClientRect().top < 80), tag + ': the shelf should drop down over the plan');
    await press('#dmap .dm-y[data-y="2"]');
    await page.waitForFunction(() => document.getElementById('shelf-body').getBoundingClientRect().height < 1);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForFunction(() => scrollY === 0);
    await press('#shelf-btn');
    await page.waitForFunction(h => Math.abs(document.getElementById('shelf-body').getBoundingClientRect().height - h) < 2, was);
  });
  await step('ticks and undo', async () => {
    await page.evaluate(() => WSLSA.select('2785|BASE'));
    await press('#grid .tick input');
    check((await ctx()).done === 10, tag + ': ticking a subject should count 10 CP');
    await press('#section-tools [data-action="undo"]');
    check((await ctx()).done === 0, tag + ': Undo should untick it');
  });
  await step('edits a card', async () => {
    const id = await page.evaluate(() => WSLSA.context().slots.find(s => s.code === 'LAWS 2013').id);
    await press('#slot-' + id + ' .subj-more');
    check(await page.evaluate(i => document.getElementById('slot-' + i).classList.contains('is-open'), id), tag + ': Edit should open the card\'s tools');
    await page.evaluate(i => { const s = document.querySelector('#slot-' + i + ' .move-sel'); s.dispatchEvent(new FocusEvent('focusin', { bubbles: true })); s.value = '2|Spring'; s.dispatchEvent(new Event('change', { bubbles: true })); }, id);
    const c = await ctx();
    check(c.edit && c.total === 400 && await page.evaluate(() => WSLSA.context().slots.some(s => s.code === 'LAWS 2013' && s.year === 2 && s.session === 'Spring')), tag + ': Move to should move the card');
    await press('#section-tools [data-action="undo"]');
    check(!(await ctx()).edit, tag + ': Undo should give the pathway back');
  });
  await step('switches Handbook', async () => {
    await page.selectOption('#sel-cohort', 'pre2027');
    check(await page.evaluate(() => WSLSA.context().slots.filter(s => s.kind === 'llb').length === 8), tag + ': the pre-2027 structure should have eight LLB Alternate slots');
    await page.selectOption('#sel-cohort', '2027');
  });
  await step('folds a year from its banner', async () => {
    await page.evaluate(() => document.querySelector('#year-2 .year-bar h2').click());
    check(await page.evaluate(() => document.getElementById('year-2-body').hidden), tag + ': pressing a year\'s banner should fold it');
    await page.evaluate(() => document.querySelector('#year-2 .year-bar h2').click());
  });
  await step('picks a subject', async () => {
    const llb = await page.evaluate(() => WSLSA.context().slots.find(s => s.kind === 'llb' && s.pending).id);
    await press('#slot-' + llb + ' [data-action="picker-open"]');
    await page.waitForSelector('#pick-q');
    await page.fill('#pick-q', 'LAWS');
    await page.waitForSelector('#pick-results [data-action="pick"]:not([disabled])');
    const code = await page.evaluate(() => document.querySelector('#pick-results [data-action="pick"]:not([disabled])').dataset.code);
    await press('#pick-results [data-action="pick"]:not([disabled])');
    check(await page.evaluate(([i, c]) => { const s = WSLSA.context().byId[i]; return !s.pending && s.code === c; }, [llb, code]), tag + ': choosing from the picker should fill the slot');
  });
  await step('imports a record and uses the guide', async () => {
    await press('[data-action="progress-open"]');
    await page.evaluate(r => WSLSA.importPdfLines(r, '2026-11-09T10:00:00', 'results.pdf'), RESULTS);
    await press('#progress-apply');
    await page.waitForFunction(() => !!WSLSA.guide());
    const g = await page.evaluate(() => WSLSA.guide().cp);
    await page.evaluate(() => { document.querySelectorAll('#guide .guide-sess').forEach(d => { d.open = true; }); });
    await press('#guide [data-action="guide-add"]');
    check(await page.evaluate(() => WSLSA.guide().cp) === g - 10, tag + ': + Add should place a suggestion');
    await press('#guide [data-action="guide-dismiss"]');
    check(await page.evaluate(() => WSLSA.guide().cp) === g - 20, tag + ': Dismiss should take one suggestion out');
  });
  await step('keeps the plan through a reload and a share link', async () => {
    const before = await ctx();
    const link = await page.evaluate(() => WSLSA.planUrl());
    await page.reload();
    await page.waitForFunction(() => !!window.WSLSA && document.querySelectorAll('#grid .subj').length > 0);
    check(JSON.stringify(await ctx()) === JSON.stringify(before), tag + ': a reload should keep the plan');
    const other = await context.newPage();
    other.on('pageerror', e => errors.push(e.message));
    await other.goto(APP + '#' + link.split('#')[1]);
    await other.waitForFunction(() => !!window.WSLSA && document.querySelectorAll('#grid .subj').length > 0);
    check(await other.evaluate(() => WSLSA.context().doneCP) === before.done, tag + ': a share link should open the same plan');
    await other.close();
  });
  await step('opens on the WSLSA website', async () => {
    const site = await context.newPage();
    site.on('pageerror', e => errors.push(e.message));
    await site.route(PAGE + '**', r => r.fulfill({ contentType: 'text/html; charset=utf-8', body: WEBSITE }));
    const plan = await page.evaluate(() => ({ text: WSLSA.linkText(), code: WSLSA.planUrl().split('#')[1] }));
    await site.goto(PAGE + '#' + plan.code);
    const frame = await (await site.waitForSelector('#wslsa-degree-explorer iframe')).contentFrame();
    await frame.waitForFunction(() => !!window.WSLSA && document.querySelectorAll('#grid .subj').length > 0);
    check(await frame.evaluate(() => WSLSA.linkText()) === plan.text && site.url() === PAGE, tag + ': a plan link should open the plan on the WSLSA website, at ' + site.url());
    check((await frame.evaluate(() => WSLSA.planUrl())).startsWith(PAGE + '#'), tag + ': a plan link made on the WSLSA website should lead back there');
    const lie = await site.evaluate(() => { const r = document.querySelector('#wslsa-degree-explorer iframe').getBoundingClientRect(); return { left: r.left, top: r.top, under: Math.round(window.innerHeight - r.bottom), sideways: document.documentElement.scrollWidth > window.innerWidth + 1 }; });
    check(!lie.left && lie.top === 70 && Math.abs(lie.under) < 2 && !lie.sideways, tag + ': the explorer should fill the window under the menu of the website, got ' + JSON.stringify(lie));
    await site.close();
  });
  // a press that comes while something still moves has to count. WebKit says nothing of a finger until it is lifted while the pages
  // cross-fade in a frame, and Firefox is left out as this is about the engines that phones and tablets have
  if (engine !== 'firefox') await step('counts a second press that comes quickly', async () => {
    const site = await context.newPage();
    site.on('pageerror', e => errors.push(e.message));
    await site.emulateMedia({ reducedMotion: 'no-preference' });
    await site.route(PAGE + '**', r => r.fulfill({ contentType: 'text/html; charset=utf-8', body: WEBSITE }));
    await site.goto(PAGE);
    const holder = await site.waitForSelector('#wslsa-degree-explorer iframe');
    const frame = await holder.contentFrame();
    await frame.waitForFunction(() => !!window.WSLSA && document.querySelectorAll('#grid .subj').length > 0);
    const real = async sel => {
      const at = await frame.evaluate(q => { const r = document.querySelector(q).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }, sel);
      const box = await holder.boundingBox();
      await (device ? site.touchscreen.tap(box.x + at[0], box.y + at[1]) : site.mouse.click(box.x + at[0], box.y + at[1]));
    };
    const comes = (fn, arg) => frame.waitForFunction(fn, arg, { timeout: 5000 }).then(() => true, () => false);
    const on = page => comes(p => document.body.dataset.page === p, page);
    await real('.page-tab[data-page="checks"]');
    await on('checks');
    await real('.page-tab[data-page="subjects"]');
    check(await on('subjects'), tag + ': a page tab pressed while another page comes up should be opened');
    await real('.page-tab[data-page="plan"]');
    check(await on('plan'), tag + ': and the plan again');
    await comes(() => !document.getAnimations().some(a => /view-transition/.test((a.effect || {}).pseudoElement || '')));
    await frame.evaluate(() => document.querySelector('#year-1').scrollIntoView({ behavior: 'instant' }));
    await comes(() => Math.abs(document.querySelector('#year-1').getBoundingClientRect().top) < 300);
    await real('#year-1 .year-toggle');
    const seen = await frame.evaluate(() => { const t = document.querySelector('.page-tab[aria-current]'); const r = t.getBoundingClientRect(); const e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!e && t.contains(e); });
    check(seen && await comes(() => document.getElementById('year-1-body').hidden && !document.querySelector('#grid.is-gliding')), tag + ': closing a year should leave the word on the raised tab in sight and put the year away');
    await site.close();
  });
  await step('the name in the logo', async () => {
    const drawn = await page.evaluate(() => ['.ct-ws', '.ct-lsa', '.foot-ws', '.foot-lsa'].map(s => Math.round(document.querySelector(s).getBBox().width)));
    check(drawn.every(w => w > 2000), tag + ': the name should be drawn in the letters of the logo, in the masthead and in the footer, got ' + drawn.join(', '));
  });
  await step('the PDF', async () => {
    const doc = await page.evaluate(() => WSLSA.buildPrintDoc({ mode: 'A' }));
    check(doc.length > 5000 && !/undefined|NaN|\[object/.test(doc.replace(/pd-plan"[^>]*>[^<]*</, '')), tag + ': the PDF guide should build');
  });
  if (device) {
    await step('fits the phone', async () => {
      await page.evaluate(() => window.scrollTo(0, 0));
      for (const at of ['checks', 'subjects', 'degree', 'plan']) {
        await page.click('.page-tab[data-page="' + at + '"]');
        check(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), tag + ': nothing on the ' + at + ' page should scroll sideways on a phone');
      }
      check(await page.evaluate(() => Math.abs(document.getElementById('pages').getBoundingClientRect().bottom - window.innerHeight) < 2), tag + ': the page tabs should sit along the bottom');
    });
  }
  check(!errors.length, tag + ': page errors: ' + errors.slice(0, 3).join(' | '));
  await context.close();
}

(async () => {
  await Promise.all(ENGINES.map(async engine => {
    const browser = await pw[engine].launch();
    await walk(browser, engine, '');
    await walk(browser, engine, engine === 'chromium' ? 'Pixel 7' : 'iPhone 13');
    await browser.close();
  }));
  console.log(`\n${passes} checks passed, ${failures} failed (${ENGINES.join(', ')})`);
  process.exit(failures ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
