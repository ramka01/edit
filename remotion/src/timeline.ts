// Timeline of the edit, bound to the reference audio (60 fps, 1080x1080, 20.43 s).
// Beat grid and kick onsets were measured on the reference track (150.4 bpm).
import palettes from './palettes.json';

export const FPS = 60;
export const W = 1080;
export const DURATION = 1226; // 20.433 s
export const BLACK_FROM = 888; // 14.80 s: picture is pure black from here on
export const AUDIO_FADE_FROM = 900; // 15.00 s

export const MAG = '#A80088';
export const MAG2 = '#C412A6';
export const TEAL = '#2EC4B6';
export const GREY = '#4D5052';

export const BEAT0 = 2.1454;
export const BEAT = 0.3988;
// [seconds, strength]
export const KICKS: [number, number][] = [
	[2.345, 0.82], [2.932, 0.81], [3.727, 0.63], [4.522, 1.0], [4.679, 0.54], [5.219, 0.57],
	[5.323, 0.78], [6.118, 0.45], [7.715, 0.83], [7.814, 0.46], [8.429, 0.45], [8.516, 0.73],
	[8.678, 0.47], [10.902, 0.88], [11.064, 0.5], [11.529, 0.71], [11.674, 0.65], [13.299, 0.7],
	[14.095, 0.65], [14.896, 0.72],
];

// 2-frame black strobes (33 ms): the double click into the drop (2.03 s + 2.10 s),
// then the main beats 5.20 / 5.97 / 8.37 s and the same accents in the later loops.
export const STROBES = [122, 126, 312, 358, 502, 548, 692, 738];
export const isStrobe = (f: number) => STROBES.some((s) => f >= s && f < s + 2);

// camera offset of an entry / exit move (world px, degrees)
export type Move = {x?: number; y?: number; z?: number; rx?: number; ry?: number; rz?: number};
export type Enter = Move & {dur: number; spring?: boolean};
export type Exit = Move & {dur?: number};

export type Kind = 'intro' | 'gallery' | 'goggles' | 'insert' | 'closeup' | 'back' | 'face' | 'full' | 'sit';

export type Scene = {
	a: number; // first frame
	b: number; // end frame (exclusive)
	nb?: number; // black strobe frames at the end of the scene (exit move ends before them)
	kind: Kind;
	clip?: string;
	t0?: number; // clip start (s)
	ramp?: [number, number][]; // speed-ramp keys: [local frame, playback speed]
	enter?: Enter;
	exit?: Exit;
	who?: string; // fan art / cut-out
	variant?: 'mag' | 'grey';
	mirror?: boolean;
	vhs?: boolean;
	glitchIn?: boolean;
	glitchOut?: boolean;
	slices?: number;
	outro?: boolean;
	palette: string[];
};

const pal = palettes as Record<string, string[]>;
const teal = (n: string) => [TEAL, ...pal[n].slice(0, 3)];
const mag = (n: string) => [MAG, ...pal[n].slice(0, 3)];

const RAMP_GOG: [number, number][] = [[0, 2.0], [8, 0.75], [22, 0.55]];
const RAMP_INS: [number, number][] = [[0, 1.8], [10, 0.85], [26, 0.7]];
const RAMP_CL: [number, number][] = [[0, 1.6], [10, 0.8], [28, 0.6]];
const RAMP_BACK: [number, number][] = [[0, 1.5], [16, 0.8]];
const RAMP_FACE: [number, number][] = [[0, 1.4], [12, 0.75], [28, 0.6]];
const RAMP_ARM: [number, number][] = [[0, 1.3], [24, 0.7]];

// whip moves of the main drop (camera offsets, matched inertia across the cut)
const IN_GOG = (dir: number): Enter => ({x: -170 * dir, z: 280, dur: 18});
const IN_CL = (r: number): Enter => ({z: 420, rz: -5 * r, dur: 22});
const IN_BACK = (dir: number): Enter => ({z: 300, x: 100 * dir, dur: 14});
const IN_FACE = (dir: number): Enter => ({x: 160 * dir, z: 220, ry: -8 * dir, dur: 20});
const IN_FULL = (dir: number): Enter => ({z: 350, x: 110 * dir, dur: 18});
const IN_SIT = (dir: number): Enter => ({x: 170 * dir, z: 260, ry: 8 * dir, dur: 22});
const IN_SPIN = (r: number): Enter => ({rz: -70 * r, z: -520, dur: 30, spring: true});
const OUT_ZOOM = (r: number): Exit => ({z: 300, rz: 3 * r});
const OUT_PAN = (dir: number): Exit => ({x: -120 * dir, z: 220});
const OUT_SPIN = (r: number): Exit => ({rz: 22 * r, z: 260});

export const SCENES: Scene[] = [
	// ---- 0.00-2.07 intro: dark live shot, subtitles, exponential 3D push into the drop
	{a: 0, b: 124, nb: 2, kind: 'intro', clip: 'intro', t0: 0, ramp: [[0, 1.25], [60, 1.0], [100, 1.6], [121, 3.0]], palette: []},
	// ---- 2.07-4.53 three pictures in one 3D space, the camera flies between them
	{a: 124, b: 272, kind: 'gallery', exit: {z: 320, rz: 4}, palette: mag('fan1')},
	// ---- 4.53-14.50 main drop (old pass structure of the reference, beat locked)
	{a: 272, b: 294, kind: 'goggles', clip: 'gog', t0: 0.117, ramp: RAMP_GOG, enter: {z: 380, x: -120, rz: -3, dur: 18}, exit: OUT_SPIN(1), palette: teal('gog')},
	{a: 294, b: 314, nb: 2, kind: 'insert', clip: 'hood', t0: 0.0, ramp: RAMP_INS, enter: IN_SPIN(1), exit: {z: 300}, palette: pal.hood},
	{a: 314, b: 342, kind: 'closeup', clip: 'bottle', t0: 0.0, ramp: RAMP_CL, enter: IN_CL(1), exit: OUT_ZOOM(1), slices: 4, palette: teal('bottle')},
	{a: 342, b: 360, nb: 2, kind: 'back', clip: 'back', t0: 0.04, ramp: RAMP_BACK, enter: IN_BACK(1), exit: OUT_PAN(1), palette: teal('back')},
	{a: 360, b: 388, kind: 'face', clip: 'angry', t0: 0.037, ramp: RAMP_FACE, enter: IN_FACE(1), exit: {z: 280, x: -70}, variant: 'grey', palette: [MAG, GREY, ...pal.angry.slice(0, 2)]},
	{a: 388, b: 412, kind: 'full', clip: 'arm', t0: 0.037, ramp: RAMP_ARM, enter: IN_FULL(1), exit: OUT_PAN(1), variant: 'grey', palette: [MAG, GREY, ...pal.arm.slice(2, 4)]},
	{a: 412, b: 462, kind: 'sit', who: 'fan3', enter: IN_SIT(1), exit: OUT_PAN(-1), palette: mag('fan3')},
	{a: 462, b: 484, kind: 'goggles', clip: 'gog', t0: 0.687, ramp: RAMP_GOG, enter: IN_GOG(1), exit: {z: 140}, vhs: true, glitchOut: true, palette: teal('gog')},
	{a: 484, b: 504, nb: 2, kind: 'insert', clip: 'hood', t0: 0.42, ramp: RAMP_INS, enter: {z: 220, dur: 16}, exit: {z: 300}, vhs: true, glitchIn: true, palette: pal.hood},
	{a: 504, b: 532, kind: 'closeup', clip: 'grin', t0: 0.087, ramp: RAMP_CL, enter: IN_CL(-1), exit: OUT_ZOOM(-1), slices: 4, palette: teal('grin')},
	{a: 532, b: 550, nb: 2, kind: 'back', clip: 'back', t0: 0.0, ramp: RAMP_BACK, enter: IN_BACK(-1), exit: OUT_PAN(-1), palette: teal('back')},
	{a: 550, b: 578, kind: 'face', clip: 'eyes', t0: 0.037, ramp: RAMP_FACE, enter: IN_FACE(-1), exit: {z: 280, x: 70}, variant: 'mag', palette: [MAG, ...pal.eyes.slice(0, 3)]},
	{a: 578, b: 602, kind: 'full', who: 'fan1', enter: IN_FULL(-1), exit: OUT_PAN(-1), variant: 'mag', palette: mag('fan1')},
	{a: 602, b: 626, kind: 'sit', who: 'fan2', enter: IN_SIT(-1), exit: OUT_PAN(1), palette: mag('fan2')},
	{a: 626, b: 652, kind: 'insert', clip: 'armp', t0: 0.587, ramp: RAMP_INS, enter: {x: 420, z: 150, dur: 18}, exit: {x: -160, z: 180}, palette: pal.armp},
	{a: 652, b: 674, kind: 'goggles', clip: 'gog', t0: 0.427, ramp: RAMP_GOG, enter: IN_GOG(1), exit: OUT_SPIN(-1), palette: teal('gog')},
	{a: 674, b: 694, nb: 2, kind: 'insert', clip: 'hood', t0: 0.85, ramp: RAMP_INS, enter: IN_SPIN(-1), exit: {z: 300}, palette: pal.hood},
	{a: 694, b: 722, kind: 'closeup', clip: 'bottle', t0: 0.0, ramp: RAMP_CL, enter: IN_CL(1), exit: OUT_ZOOM(1), slices: 4, palette: teal('bottle')},
	{a: 722, b: 740, nb: 2, kind: 'back', clip: 'back', t0: 0.04, ramp: RAMP_BACK, enter: IN_BACK(1), exit: OUT_PAN(1), palette: teal('back')},
	{a: 740, b: 768, kind: 'face', clip: 'angry', t0: 0.037, ramp: RAMP_FACE, enter: IN_FACE(1), exit: {z: 280, x: -70}, variant: 'grey', palette: [MAG, GREY, ...pal.angry.slice(0, 2)]},
	{a: 768, b: 792, kind: 'full', clip: 'arm', t0: 0.037, ramp: RAMP_ARM, enter: IN_FULL(1), exit: OUT_PAN(1), variant: 'grey', palette: [MAG, GREY, ...pal.arm.slice(2, 4)]},
	{a: 792, b: 842, kind: 'sit', who: 'fan3', mirror: true, enter: IN_SIT(1), exit: OUT_PAN(-1), palette: mag('fan3')},
	{a: 842, b: 864, kind: 'goggles', clip: 'gog', t0: 0.147, ramp: RAMP_GOG, enter: IN_GOG(1), exit: {z: 140}, glitchOut: true, palette: teal('gog')},
	// ---- 14.40 last insert, 14.50-14.80 3D pull-back + twist into darkness
	{a: 864, b: BLACK_FROM, kind: 'insert', clip: 'hood', t0: 0.8, ramp: [[0, 1.6], [6, 0.8], [24, 0.45]], enter: {z: 220, dur: 16}, glitchIn: true, outro: true, palette: pal.hood},
];

export const OUTRO_START = 870; // 14.50 s

export const sceneAt = (f: number): Scene | null => {
	for (const s of SCENES) {
		if (f >= s.a && f < s.b) {
			return s;
		}
	}
	return null;
};

// ---------------------------------------------------------------- beat hits for the shakes
// strong beats: kicks and grid beats in holds; none inside a whip (it already hits)
export type Hit = {f: number; s: number; n: number};

const nearCut = (f: number) =>
	SCENES.some((sc) => {
		const cut = sc.b - (sc.nb ?? 0);
		return (f > sc.a - 4 && f < sc.a + 5) || (f > cut - 5 && f < cut + 2);
	});

const buildHits = (): Hit[] => {
	const cand: [number, number][] = KICKS.filter(([, s]) => s >= 0.45).map(([t, s]) => [t * FPS, 0.45 + 0.55 * s]);
	for (let n = 0; n < 40; n++) {
		const t = BEAT0 + n * BEAT;
		if (!KICKS.some(([k]) => Math.abs(k - t) < 0.12)) {
			cand.push([t * FPS, 0.5]);
		}
	}
	cand.sort((p, q) => p[0] - q[0]);
	const out: Hit[] = [];
	for (const [f, s] of cand) {
		if (f < 128 || f > 866 || nearCut(f) || isStrobe(Math.round(f))) {
			continue;
		}
		const last = out[out.length - 1];
		if (last && f - last.f < 9) {
			if (s > last.s) {
				out[out.length - 1] = {f, s, n: last.n};
			}
			continue;
		}
		out.push({f, s, n: out.length});
	}
	return out;
};

export const HITS = buildHits();
