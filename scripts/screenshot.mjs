import { chromium } from 'playwright';

const BASE = 'http://localhost:30080';
const EMAIL = 'admin@example.com';
const PASSWORD = 'admin123456';
const OUT = new URL('../docs/screenshots/', import.meta.url).pathname;

const PAGES = [
  { name: 'dashboard',     path: '/' },
  { name: 'accounts',      path: '/accounts' },
  { name: 'transactions',  path: '/transactions' },
  { name: 'import',        path: '/import' },
  { name: 'budget',        path: '/budget' },
  { name: 'subscriptions', path: '/subscriptions' },
  { name: 'goals',         path: '/goals' },
  { name: 'categories',    path: '/categories' },
  { name: 'settings',      path: '/settings' },
];

async function run() {
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();

  // ── Login ────────────────────────────────────────────────────────────────
  console.log('Navigating to login...');
  await page.goto(`${BASE}/login`);
  await page.waitForLoadState('networkidle');

  await page.locator('#email').fill(EMAIL);
  await page.locator('#password').fill(PASSWORD);
  await page.locator('button[type="submit"]').click();

  // App re-renders in place — wait for the sidebar (only present when logged in)
  // or the "hello, email" flash, or anything outside the login card
  console.log('Waiting for auth...');
  try {
    await page.waitForSelector('nav, aside, [class*="sidebar"], h2', { timeout: 10000 });
  } catch {
    // Capture login state for debugging
    await page.screenshot({ path: `${OUT}_login_debug.png` });
    // Check what error the API returned
    const html = await page.content();
    const errorMatch = html.match(/text-red-400[^>]*>([^<]+)</) ;
    console.error('Login may have failed. Error hint:', errorMatch?.[1] || 'none found');
    console.error('Debug screenshot saved to _login_debug.png');
    await browser.close();
    process.exit(1);
  }
  console.log('Logged in successfully.');

  // ── Capture each page ───────────────────────────────────────────────────
  for (const { name, path } of PAGES) {
    console.log(`  Capturing ${name}...`);

    // Navigate using the app's own SPA navigate function
    await page.evaluate((href) => {
      window.history.pushState({}, '', href);
      window.dispatchEvent(new PopStateEvent('popstate'));
    }, path);

    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(800); // let animations settle

    // Redact payee/merchant names on sensitive pages
    if (name === 'transactions') {
      await page.evaluate(() => {
        const merchants = [
          'Coffee House', 'Grocery Store', 'Online Retailer', 'Gas Station',
          'Restaurant', 'Pharmacy', 'Streaming Service', 'Utility Co.',
          'Department Store', 'Fast Food', 'Bookstore', 'Electronics Store',
          'Home Improvement', 'Fitness Club', 'Travel Agency', 'Insurance Co.',
          'Telecom Provider', 'Clothing Store', 'Hardware Store', 'Bakery',
        ];
        // Payee cells are column index 1 (font-medium td)
        document.querySelectorAll('tbody tr').forEach((row, i) => {
          const tds = row.querySelectorAll('td');
          if (tds[1]) tds[1].textContent = merchants[i % merchants.length];
        });
      });
    }

    if (name === 'subscriptions') {
      await page.evaluate(() => {
        const payees = [
          'Monthly Service A', 'Grocery Delivery', 'Toll Provider', 'Meal Delivery',
          'Café Chain', 'Healthcare Provider', 'Mobile Carrier', 'Mortgage Lender',
          'Streaming Service', 'Cloud Storage', 'News Subscription', 'Gym Membership',
        ];
        // Payee is in a <span class="...font-medium"> inside the first td
        document.querySelectorAll('tbody tr').forEach((row, i) => {
          const span = row.querySelector('td:first-child span.font-medium, td:first-child .text-white');
          if (span) span.textContent = payees[i % payees.length];
          // Also redact any expanded transaction sub-rows
          row.querySelectorAll('[class*="text-zinc-300"]').forEach(el => {
            if (el.textContent && el.textContent.length > 6) el.textContent = '••••••••';
          });
        });
      });
    }

    if (name === 'settings') {
      await page.evaluate(() => {
        const ruleNames = [
          'Airline Charges', 'Online Marketplace', 'E-Commerce', 'App Store',
          'Fast Food Chain', 'Fast Food Chain 2', 'Fast Food Chain 3', 'Streaming',
          'Grocery Chain', 'Hardware Store', 'Pharmacy', 'Gas Station',
        ];
        const patterns = [
          '"AIRLINE"', '"MARKETPLACE"', '"E-COMMERCE"', '"APP STORE"',
          '"FAST FOOD A"', '"FAST FOOD B"', '"FAST FOOD C"', '"STREAMING"',
          '"GROCERY"', '"HARDWARE"', '"PHARMACY"', '"GAS STATION"',
        ];
        document.querySelectorAll('tbody tr').forEach((row, i) => {
          const tds = row.querySelectorAll('td');
          // Column 0: rule name
          if (tds[0]) {
            const nameEl = tds[0].querySelector('.text-zinc-200, .font-medium') || tds[0];
            if (nameEl.textContent.trim()) nameEl.textContent = ruleNames[i % ruleNames.length];
          }
          // Column 1: payee pattern — replace just the quoted pattern text
          if (tds[1]) {
            tds[1].querySelectorAll('span[class*="font-mono"], code, span:not([class*="border"])').forEach(el => {
              if (el.textContent && el.textContent.includes('"')) {
                el.textContent = patterns[i % patterns.length];
              }
            });
          }
        });
      });
    }

    await page.screenshot({ path: `${OUT}${name}.png`, fullPage: false });
    console.log(`    → docs/screenshots/${name}.png`);
  }

  await browser.close();
  console.log('Done.');
}

run().catch(err => { console.error(err); process.exit(1); });
