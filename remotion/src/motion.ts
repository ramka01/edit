// Camera physics: Out-Expo bezier graphs, springs, spring-impulse shakes, breathing drift.
import {Easing, interpolate, spring} from 'remotion';
import {Enter, Exit, FPS, HITS, Move, Scene} from './timeline';

// sharp start -> long viscous landing
export const OUT_EXPO = Easing.bezier(0.16, 1, 0.3, 1);
// the same curve played backwards: slow start -> explosive acceleration into a cut
export const IN_EXPO = (u: number) => 1 - OUT_EXPO(1 - u);

export const SPRING = {damping: 13, stiffness: 190, mass: 0.8};
// beat shakes use the same spring: smooth push peaking ~6 frames after the beat, a smooth glide
// back and one soft overshoot (~14 %), matching the camera motion measured in the reference
export const SHAKE_SPRING = SPRING;

export type Cam = {x: number; y: number; z: number; rx: number; ry: number; rz: number};
export const ZERO: Cam = {x: 0, y: 0, z: 0, rx: 0, ry: 0, rz: 0};

const KEYS = ['x', 'y', 'z', 'rx', 'ry', 'rz'] as const;

export const add = (a: Cam, m: Move, k = 1): Cam => {
	const o = {...a};
	for (const key of KEYS) {
		o[key] += (m[key] ?? 0) * k;
	}
	return o;
};

export const sp = (frame: number, config = SPRING) =>
	frame <= 0 ? 0 : spring({frame: Math.min(frame, 240), fps: FPS, config});

const clamp01 = (u: number) => Math.min(1, Math.max(0, u));

// entry: the camera arrives with the inertia of the whip and lands viscously
export const enterAmount = (e: Enter | undefined, local: number) => {
	if (!e) {
		return 0;
	}
	if (e.spring) {
		return 1 - sp(local + 1);
	}
	return 1 - OUT_EXPO(clamp01(local / e.dur));
};

// exit: 4 frames of explosive acceleration that end exactly on the cut
export const exitAmount = (x: Exit | undefined, f: number, cut: number) => {
	if (!x) {
		return 0;
	}
	const dur = x.dur ?? 4;
	const u = (f - (cut - dur)) / dur;
	return u <= 0 ? 0 : IN_EXPO(clamp01(u));
};

// continuous breathing of the camera: the picture never freezes
export const breathe = (f: number): Cam => ({
	x: 9 * Math.sin(f / 40),
	y: 6 * Math.sin((f / 40) * 0.73 + 1.1),
	z: 14 * Math.sin((f / 40) * 0.45 + 0.8),
	rx: 0,
	ry: 0.6 * Math.sin((f / 40) * 0.37 + 2.0),
	rz: 0.35 * Math.sin((f / 40) * 0.57 + 0.4),
});

// spring impulse: difference of two springs = damped oscillator impulse response
const impulseRaw = (t: number) => sp(t, SHAKE_SPRING) - sp(t - 2, SHAKE_SPRING);
const IMPULSE_PEAK = (() => {
	let m = 0;
	for (let t = 0; t < 30; t += 0.05) {
		m = Math.max(m, Math.abs(impulseRaw(t)));
	}
	return m;
})();
export const impulse = (t: number) => (t <= 0 || t > 40 ? 0 : impulseRaw(t) / IMPULSE_PEAK);

const DIRS = [
	[1, -0.6, 1],
	[-1, -0.3, -1],
	[0.7, 0.8, 1],
	[-0.8, 0.5, -1],
];

// elastic camera hits on the strong beats: translateX / translateY / translateZ / rotateZ
export const shake = (f: number): Cam => {
	const c = {...ZERO};
	for (const h of HITS) {
		const t = f - h.f;
		if (t <= 0 || t > 40) {
			continue;
		}
		const p = impulse(t) * h.s;
		const [dx, dy, dr] = DIRS[h.n % 4];
		c.x += 30 * dx * p;
		c.y += 22 * dy * p;
		c.z += 80 * p;
		c.rz += 2.6 * dr * p;
	}
	return c;
};

// camera of a regular scene: entry whip + exit whip + breathing + beat shakes
export const sceneCam = (s: Scene, f: number): Cam => {
	let c = add(breathe(f), shake(f));
	if (s.enter) {
		c = add(c, s.enter, enterAmount(s.enter, f - s.a));
	}
	if (s.exit) {
		c = add(c, s.exit, exitAmount(s.exit, f, s.b - (s.nb ?? 0)));
	}
	return c;
};

// ---------------------------------------------------------------- speed ramps
// playback speed eased between keys, integrated into source time (seconds)
const speedAt = (keys: [number, number][], t: number) => {
	if (t <= keys[0][0]) {
		return keys[0][1];
	}
	for (let i = 0; i < keys.length - 1; i++) {
		const [f0, v0] = keys[i];
		const [f1, v1] = keys[i + 1];
		if (t <= f1) {
			return interpolate(t, [f0, f1], [v0, v1], {easing: OUT_EXPO});
		}
	}
	return keys[keys.length - 1][1];
};

export const rampSeconds = (keys: [number, number][], t: number) => {
	const step = 0.25;
	let acc = 0;
	let x = 0;
	for (; x + step <= t; x += step) {
		acc += speedAt(keys, x + step / 2) * step;
	}
	acc += speedAt(keys, (x + t) / 2) * Math.max(0, t - x);
	return acc / FPS;
};

export const camTransform = (c: Cam, overscan: number) =>
	`scale(${overscan}) translateZ(${c.z}px) rotateX(${c.rx}deg) rotateY(${c.ry}deg) rotateZ(${c.rz}deg) translate3d(${-c.x}px, ${-c.y}px, 0px)`;
