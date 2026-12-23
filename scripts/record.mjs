#!/usr/bin/env node
// Record a scripted browser demo with headless Chrome and log every interaction.
//
//   node record.mjs demo.json --out out/demo
//
// Writes <out>/capture.mp4 (constant frame rate, viewport x scale pixels) and <out>/events.json.
// Needs playwright-core in the current project (npm i playwright-core@1.66.1), Google Chrome, and FFmpeg.

import { spawnSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { createReadStream, mkdirSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const HELP = `usage: node record.mjs <demo.json> --out <dir> [--channel chrome|msedge|chromium] [--keep-frames]

Records the steps in demo.json with headless Chrome. Outputs capture.mp4 and events.json.
  --out <dir>       output folder (created)
  --channel <name>  browser channel for playwright-core (default chrome)
  --keep-frames     keep the JPEG frames beside the capture
Environment: FFMPEG sets the ffmpeg binary; PLAYWRIGHT_CORE points at a playwright-core folder.`;

function parseArgs(argv) {
  const args = { channel: 'chrome', keep: false };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--help' || a === '-h') { console.log(HELP); process.exit(0); }
    else if (a === '--out') args.out = argv[++i];
    else if (a === '--channel') args.channel = argv[++i];
    else if (a === '--keep-frames') args.keep = true;
    else if (!a.startsWith('-') && !args.script) args.script = a;
    else throw new Error(`unknown argument ${a}\n${HELP}`);
  }
  if (!args.script || !args.out) throw new Error(HELP);
  return args;
}

async function loadPlaywright() {
  const roots = [process.env.PLAYWRIGHT_CORE, path.join(process.cwd(), 'x'), import.meta.filename];
  for (const root of roots.filter(Boolean)) {
    try {
      const require = createRequire(root === process.env.PLAYWRIGHT_CORE ? path.join(root, 'x') : root);
      const name = root === process.env.PLAYWRIGHT_CORE ? root : 'playwright-core';
      const found = await import(pathToFileURL(require.resolve(name)).href);
      return found.default ?? found;
    } catch { /* try the next location */ }
  }
  throw new Error('playwright-core not found: run "npm i playwright-core@1.66.1" in the folder you run this from');
}

const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.mjs': 'text/javascript', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.gif': 'image/gif', '.ico': 'image/x-icon',
  '.woff2': 'font/woff2', '.woff': 'font/woff', '.wasm': 'application/wasm', '.mp4': 'video/mp4' };
const ACTIONS = ['wait', 'waitFor', 'move', 'click', 'type', 'press', 'scroll'];

function serve(folder) {
  const root = path.resolve(folder);
  const server = createServer((req, res) => {
    const name = decodeURIComponent(new URL(req.url, 'http://localhost').pathname);
    let file = path.join(root, name === '/' ? 'index.html' : name);
    try {
      if (!file.startsWith(root + path.sep) || !statSync(file).isFile()) throw new Error('outside');
    } catch { res.writeHead(404).end(); return; }
    res.writeHead(200, { 'content-type': TYPES[path.extname(file)] ?? 'application/octet-stream' });
    createReadStream(file).pipe(res);
  });
  return new Promise((done) => server.listen(0, '127.0.0.1', () => done(server)));
}

// Seeded generator so the same script gives the same pointer arcs and typing rhythm.
function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const minJerk = (u) => u * u * u * (u * (u * 6 - 15) + 10);
const wordCount = (text) => (text ?? '').match(/[\p{L}\p{N}]+(?:['’.,-][\p{L}\p{N}]+)*/gu)?.length ?? 0;
const sleep = (ms) => new Promise((done) => setTimeout(done, Math.max(0, ms)));

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const scriptPath = path.resolve(args.script);
  const script = JSON.parse(readFileSync(scriptPath, 'utf8'));
  const flat = (script.scenes ?? []).flatMap((scene) => scene.steps.map((step) => ({ ...step, scene: scene.id })));
  if (!flat.length) throw new Error('no steps: add scenes[].steps[] (check_script.py lists every problem)');
  for (const step of flat) {
    if (!ACTIONS.includes(step.action)) throw new Error(`step ${step.id}: unknown action "${step.action}"; use one of ${ACTIONS.join(', ')}`);
  }
  const beside = (name) => path.resolve(path.dirname(scriptPath), name);
  const viewport = { width: 1280, height: 720, ...script.viewport };
  const scale = script.scale ?? 2;
  const fps = script.fps ?? 30;
  const wpm = script.narration_wpm ?? 145;
  const output = { width: 1280, height: 720, ...script.output };
  const ffmpeg = process.env.FFMPEG || 'ffmpeg';
  if (spawnSync(ffmpeg, ['-version']).status !== 0) throw new Error('ffmpeg not found: add it to PATH or set FFMPEG');

  const { chromium } = await loadPlaywright();
  const server = script.serve ? await serve(beside(script.serve)) : null;
  const url = server ? `http://127.0.0.1:${server.address().port}/${script.url ?? ''}` : script.url;

  // Chrome's screencast ignores the context's deviceScaleFactor in headless mode; the launch
  // switch is what makes frames viewport x scale pixels (checked with playwright-core 1.66.1).
  const browser = await chromium.launch({ channel: args.channel, headless: true, args: [`--force-device-scale-factor=${scale}`] });
  const frames = [];
  const events = [];
  const cursor = [];
  let origin = null;
  const now = () => (origin === null ? 0 : (Date.now() - origin) / 1000);
  const frameDir = args.keep ? path.join(args.out, 'frames') : mkdtempSync(path.join(tmpdir(), 'demo-frames-'));
  try {
    const context = await browser.newContext({
      viewport, deviceScaleFactor: scale,
      locale: script.locale ?? 'en-GB', timezoneId: script.timezone ?? 'UTC',
      colorScheme: script.color_scheme ?? 'light',
      storageState: script.storage_state ? beside(script.storage_state) : undefined,
    });
    const page = await context.newPage();
    if (script.clock) await page.clock.setFixedTime(new Date(script.clock));
    if (script.setup) {
      // The project's own hook: stub routes, set flags or cookies before the first navigation.
      const hook = (await import(pathToFileURL(beside(script.setup)).href)).default;
      if (typeof hook !== 'function') throw new Error(`${script.setup} must export a default function`);
      await hook({ context, page });
    }
    await page.goto(url);
    await page.evaluate(() => document.fonts.ready.then(() => true));
    if (script.ready) await page.locator(script.ready).waitFor();

    let pointer = { x: viewport.width * 0.62, y: viewport.height * 0.72 };
    await page.mouse.move(pointer.x, pointer.y);

    const size = { width: viewport.width * scale, height: viewport.height * scale };
    let firstFrame;
    const started = new Promise((done) => { firstFrame = done; });
    await page.screencast.start({
      size,
      quality: 95,
      onFrame: ({ data, timestamp }) => {
        if (origin === null) { origin = timestamp; firstFrame(); }
        const slot = Math.max(0, Math.ceil(((timestamp - origin) / 1000) * fps));
        const last = frames.at(-1);
        if (last && last.slot === slot) last.data = data; // newest frame wins the slot
        else frames.push({ slot, data });
      },
    });
    await Promise.race([started, sleep(5000).then(() => { throw new Error('no screencast frame within 5 s'); })]);
    cursor.push([0, pointer.x, pointer.y]);

    const rand = mulberry32(script.seed ?? 1);

    async function moveTo(x, y, targetWidth) {
      const dx = x - pointer.x;
      const dy = y - pointer.y;
      const distance = Math.hypot(dx, dy);
      if (distance < 1) return;
      // Fitts's law (Shannon form) with constants chosen for viewers, not for speed.
      const seconds = Math.min(1.1, 0.2 + 0.13 * Math.log2(distance / Math.max(targetWidth, 8) + 1));
      const bend = (rand() - 0.5) * 0.12 * distance;
      const from = { ...pointer };
      const begin = Date.now();
      cursor.push([now(), from.x, from.y]);
      for (;;) {
        const u = Math.min(1, (Date.now() - begin) / (seconds * 1000));
        const s = minJerk(u);
        const arc = Math.sin(Math.PI * s) * bend;
        pointer = { x: from.x + dx * s - (dy / distance) * arc, y: from.y + dy * s + (dx / distance) * arc };
        await page.mouse.move(pointer.x, pointer.y);
        cursor.push([now(), pointer.x, pointer.y]);
        if (u >= 1) break;
        await sleep(12);
      }
    }

    async function boxOf(locator) {
      const box = await locator.boundingBox();
      if (!box) throw new Error('element has no bounding box');
      return [box.x, box.y, box.width, box.height];
    }

    async function clickOn(locator, step) {
      await locator.waitFor();
      const [, top, , height] = await boxOf(locator);
      if (top < 0 || top + height > viewport.height) {
        console.error(`warning: step ${step.id}: target is off screen, so the page will jump to it; add a scroll step before it`);
      }
      await locator.scrollIntoViewIfNeeded();
      await locator.click({ trial: true }); // runs the actionability checks without clicking
      const rect = await boxOf(locator);
      const x = rect[0] + rect[2] * 0.5;
      const y = rect[1] + rect[3] * 0.5;
      await moveTo(x, y, Math.min(rect[2], rect[3]));
      await sleep(180);
      const event = { kind: 'click', step: step.id, t: now(), x, y, rect, zoom: step.zoom };
      await page.mouse.down();
      await sleep(70);
      await page.mouse.up();
      events.push(event);
      return rect;
    }

    await sleep((script.lead_in ?? 0.8) * 1000);
    for (const step of flat) {
      const startedAt = now();
      const locator = step.selector ? page.locator(step.selector) : null;
      let rect = null;
      if (step.action === 'waitFor') await locator.waitFor();
      if (step.action === 'move') {
        rect = await boxOf(locator);
        await moveTo(rect[0] + rect[2] / 2, rect[1] + rect[3] / 2, Math.min(rect[2], rect[3]));
      }
      if (step.action === 'click') rect = await clickOn(locator, step);
      if (step.action === 'type') {
        rect = await clickOn(locator, step);
        const event = { kind: 'type', step: step.id, t: now(), rect, zoom: step.zoom };
        for (const char of step.text) {
          await page.keyboard.type(char);
          await sleep(45 + rand() * 60);
        }
        event.t_end = now();
        events.push(event);
      }
      if (step.action === 'press') await page.keyboard.press(step.key);
      if (step.action === 'scroll') {
        const seconds = step.seconds ?? 1.2;
        const event = { kind: 'scroll', step: step.id, t: now() };
        const count = Math.max(1, Math.round(seconds * 60));
        let done = 0;
        const begin = Date.now();
        for (let i = 1; i <= count; i += 1) {
          const target = step.dy * minJerk(i / count);
          await page.mouse.wheel(0, target - done);
          done = target;
          await sleep(begin + (i / count) * seconds * 1000 - Date.now());
        }
        event.t_end = now();
        events.push(event);
      }
      if (step.action === 'wait') await sleep((step.seconds ?? 1) * 1000);
      if (step.callout) {
        const target = step.callout.selector ? page.locator(step.callout.selector) : locator;
        if (!target) throw new Error(`step ${step.id}: callout needs a selector`);
        await target.waitFor();
        await sleep(250); // let the interface settle before measuring
        const length = step.callout.seconds ?? 2;
        events.push({ kind: 'callout', step: step.id, t: now(), t_end: now() + length, text: step.callout.text, rect: await boxOf(target), zoom: step.callout.zoom });
        await sleep(length * 1000);
      }
      await sleep((step.hold ?? 0) * 1000);
      const words = wordCount(step.narration);
      if (words) await sleep(((words / wpm) * 60 + 0.3 - (now() - startedAt)) * 1000);
      events.push({ kind: 'step', step: step.id, scene: step.scene, t: startedAt, t_end: now(), narration: step.narration ?? '' });
      console.log(`${startedAt.toFixed(2)}s  ${step.id}  ${step.action}`);
    }
    await sleep((script.tail ?? 1.5) * 1000);
    const duration = now();
    await page.screencast.stop();
    await context.close();

    mkdirSync(args.out, { recursive: true });
    mkdirSync(frameDir, { recursive: true });
    const total = Math.ceil(duration * fps);
    const files = frames.map((frame, i) => {
      const file = path.join(frameDir, `f${String(i).padStart(6, '0')}.jpg`);
      writeFileSync(file, frame.data);
      return file;
    });
    // Constant frame rate: each output slot shows the newest screencast frame at or before it.
    const lines = ['ffconcat version 1.0'];
    for (let i = 0; i < frames.length; i += 1) {
      const from = i === 0 ? 0 : frames[i].slot;
      const to = Math.min(total, i + 1 < frames.length ? frames[i + 1].slot : total);
      if (to <= from) continue;
      lines.push(`file '${path.basename(files[i])}'`, `duration ${((to - from) / fps).toFixed(6)}`);
    }
    const list = path.join(frameDir, 'frames.ffconcat');
    writeFileSync(list, `${lines.join('\n')}\n`);
    const encode = spawnSync(ffmpeg, ['-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', list,
      // Screencast JPEGs are full-range BT.601; convert and tag as limited-range BT.709.
      // The concat demuxer drops the last entry's duration, so hold the final frame and cut at `total`.
      '-vf', `fps=${fps}:round=up,tpad=stop_mode=clone:stop_duration=${(total / fps).toFixed(3)},scale=in_color_matrix=bt601:in_range=pc:out_color_matrix=bt709:out_range=tv,format=yuv444p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv`,
      '-frames:v', String(total), '-c:v', 'libx264', '-preset', 'fast', '-crf', '12', path.join(args.out, 'capture.mp4')],
    { encoding: 'utf8' });
    if (encode.status !== 0) throw new Error(`ffmpeg failed: ${encode.stderr}`);

    const round = (v) => Math.round(v * 1000) / 1000;
    const log = {
      version: 1, title: script.title ?? '', viewport, scale, frame: size, output, fps,
      max_zoom: script.max_zoom,
      duration: total / fps,
      events: events.sort((a, b) => a.t - b.t).map((e) => JSON.parse(JSON.stringify(e, (k, v) => (typeof v === 'number' ? round(v) : v)))),
      cursor: cursor.map((c) => c.map(round)),
    };
    writeFileSync(path.join(args.out, 'events.json'), `${JSON.stringify(log)}\n`);
    console.log(`captured ${log.duration.toFixed(2)} s, ${frames.length} distinct frames, ${size.width}x${size.height} -> ${args.out}`);
  } finally {
    await browser.close();
    server?.close();
    if (!args.keep) rmSync(frameDir, { recursive: true, force: true });
  }
}

main().catch((error) => {
  console.error(`error: ${error.message}`);
  process.exit(2);
});
