'use strict';
// Records the README tour from the real page: node tools/record_tour.cjs [docs/tour.gif]
// Every frame is a screenshot of index.html. The cursor is the only thing drawn on top.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { execFileSync } = require('node:child_process');
const { chromium } = require('playwright-core');

const target = path.resolve(process.argv[2] || path.join(__dirname, '../docs/tour.gif'));
const out = fs.mkdtempSync(path.join(os.tmpdir(), 'tour-'));

(async () => {
  const browser = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME, args: ['--no-sandbox'] } : { channel: 'chrome' });
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 850 } })).newPage();
  await page.clock.install({ time: new Date('2026-12-20T15:00:00') });
  await page.goto(pathToFileURL(path.join(__dirname, '../index.html')).href);
  await page.clock.runFor(40);
  const frames = [];
  const shoot = async seconds => {
    const file = `f${String(frames.length).padStart(3, '0')}.png`;
    await page.screenshot({ path: path.join(out, file) });
    frames.push([file, seconds]);
  };
  const motion = t => page.evaluate(at => document.getAnimations().forEach(a => { a.pause(); a.currentTime = at; }), t);
  let x = 960, y = 470;
  const point = (px, py, down) => page.evaluate(([a, b, press]) => {
    let c = document.getElementById('tourCursor');
    if (!c) {
      c = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      c.id = 'tourCursor';
      c.setAttribute('viewBox', '0 0 24 24');
      const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      p.setAttribute('d', 'M4 2l15 12h-7l4 7-3 1.500-4-7-5 5z');
      p.setAttribute('fill', '#fff'); p.setAttribute('stroke', '#0d211c'); p.setAttribute('stroke-width', '1.4');
      c.append(p);
      Object.assign(c.style, { position: 'fixed', width: '27px', height: '27px', zIndex: 99, pointerEvents: 'none' });
      document.body.append(c);
    }
    c.style.left = a - 4 + 'px'; c.style.top = b - 2 + 'px'; c.style.transform = press ? 'scale(.8)' : '';
  }, [px, py, down]);
  const click = async (target, act) => {
    const box = await target.boundingBox(), tx = box.x + box.width * 0.55, ty = box.y + box.height * 0.6, x0 = x, y0 = y;
    for (let i = 1; i <= 9; i++) {
      const k = 1 - (1 - i / 9) ** 3;
      x = x0 + (tx - x0) * k; y = y0 + (ty - y0) * k;
      await point(x, y);
      await shoot(0.05);
    }
    await point(x, y, true);
    await shoot(0.12);
    await act();
    await page.clock.runFor(30);
    await motion(99999);
    await point(x, y);
  };

  for (let t = 0; t <= 2150; t += 70) { await motion(t); await shoot(0.07); }
  await motion(99999);
  await shoot(2.2);
  await page.clock.runFor(3300);
  await click(page.locator('#approve'), () => page.locator('#approve').click());
  await shoot(1.9);
  await click(page.locator('#stage'), () => page.locator('#stage').selectOption('Negotiation'));
  await page.clock.runFor(4000);
  await motion(99999);
  await shoot(1.7);
  await click(page.locator('.top nav a[href="#pipeline"]'), () => page.locator('.top nav a[href="#pipeline"]').click());
  await shoot(3);
  await browser.close();

  fs.writeFileSync(path.join(out, 'frames.txt'), frames.map(([f, s]) => `file '${f}'\nduration ${s}`).join('\n') + `\nfile '${frames.at(-1)[0]}'\n`);
  const ffmpeg = args => execFileSync('ffmpeg', ['-v', 'error', '-y', ...args], { cwd: out });
  ffmpeg(['-f', 'concat', '-i', 'frames.txt', '-vf', 'palettegen=max_colors=200:stats_mode=full', '-update', '1', '-frames:v', '1', 'palette.png']);
  ffmpeg(['-f', 'concat', '-i', 'frames.txt', '-i', 'palette.png', '-lavfi', 'paletteuse=dither=none:diff_mode=rectangle', '-fps_mode', 'vfr', 'tour.gif']);
  fs.copyFileSync(path.join(out, 'tour.gif'), target);
  console.log(`${target}: ${frames.length} frames, ${Math.round(fs.statSync(target).size / 1024)} KB`);
})();
