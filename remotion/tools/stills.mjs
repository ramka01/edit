// Render a list of frames to PNGs with one bundle: node tools/stills.mjs <outdir> <f1,f2,...>
import {bundle} from '@remotion/bundler';
import {renderStill, selectComposition, openBrowser} from '@remotion/renderer';
import path from 'node:path';
import fs from 'node:fs';

const [outDir, list] = process.argv.slice(2);
const frames = list.split(',').map(Number);
fs.mkdirSync(outDir, {recursive: true});
const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const serveUrl = await bundle({entryPoint: path.join(root, 'src/index.ts'), publicDir: path.join(root, 'public')});
const browserExecutable = process.env.REMOTION_CHROME ?? '/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell';
const browser = await openBrowser('chrome', {browserExecutable, chromiumOptions: {gl: 'swangle'}});
const composition = await selectComposition({serveUrl, id: 'Edit', puppeteerInstance: browser, browserExecutable});
for (const frame of frames) {
	const t = Date.now();
	await renderStill({composition, serveUrl, frame, output: path.join(outDir, `f_${String(frame).padStart(4, '0')}.png`), puppeteerInstance: browser, browserExecutable, chromiumOptions: {gl: 'swangle'}, timeoutInMilliseconds: 120000});
	console.log(frame, ((Date.now() - t) / 1000).toFixed(2) + 's');
}
await browser.close({silent: true});
