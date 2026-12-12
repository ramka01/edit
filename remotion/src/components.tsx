import React, {useId} from 'react';
import {AbsoluteFill, Freeze, Img, OffthreadVideo, staticFile} from 'remotion';
import {Cam, camTransform, rampSeconds, sp} from './motion';
import {FPS, TEAL, W} from './timeline';

export const OVERSCAN = 1.2; // >= 1.18: shakes, drift and whips never reveal an edge, no mirrored tiles
export const PERSPECTIVE = 1200;

// screen px (unscaled reference layout) -> world px on a z = 0 plane
export const wx = (screen: number) => (screen - W / 2) / OVERSCAN;

export const cssId = (raw: string) => 'f' + raw.replace(/[^a-zA-Z0-9]/g, '');

// ---------------------------------------------------------------- 3D stage
export const Stage3D: React.FC<{cam: Cam; bg?: string; children: React.ReactNode}> = ({cam, bg = '#000', children}) => (
	<AbsoluteFill style={{perspective: `${PERSPECTIVE}px`, perspectiveOrigin: '50% 50%', overflow: 'hidden', backgroundColor: bg}}>
		<AbsoluteFill style={{transformStyle: 'preserve-3d', transform: camTransform(cam, OVERSCAN)}}>{children}</AbsoluteFill>
	</AbsoluteFill>
);

type PlaneProps = {
	x?: number;
	y?: number;
	z?: number;
	w: number;
	h: number;
	ry?: number;
	rz?: number;
	s?: number;
	sx?: number;
	style?: React.CSSProperties;
	children?: React.ReactNode;
};

// a flat layer placed in the 3D world (centre at x, y, z)
export const Plane: React.FC<PlaneProps> = ({x = 0, y = 0, z = 0, w, h, ry = 0, rz = 0, s = 1, sx = 1, style, children}) => (
	<div
		style={{
			position: 'absolute',
			left: W / 2 - w / 2,
			top: W / 2 - h / 2,
			width: w,
			height: h,
			transform: `translate3d(${x}px, ${y}px, ${z}px) rotateY(${ry}deg) rotateZ(${rz}deg) scale(${s * sx}, ${s})`,
			...style,
		}}
	>
		{children}
	</div>
);

// ---------------------------------------------------------------- live footage with speed ramps
export const CLIPS: Record<string, {fps: number; frames: number}> = {
	intro: {fps: 60, frames: 202},
	gog: {fps: 60, frames: 128},
	back: {fps: 60, frames: 38},
	hood: {fps: 60, frames: 92},
	armp: {fps: 60, frames: 98},
	grin: {fps: 30, frames: 18},
	bottle: {fps: 30, frames: 14},
	eyes: {fps: 30, frames: 16},
	angry: {fps: 30, frames: 16},
	arm: {fps: 30, frames: 17},
};

export const clipTime = (clip: string, t0: number, ramp: [number, number][] | undefined, local: number) => {
	const {fps, frames} = CLIPS[clip];
	const t = t0 + (ramp ? rampSeconds(ramp, Math.max(local, 0)) : Math.max(local, 0) / FPS);
	return Math.min(Math.max(t, 0), (frames - 0.5) / fps);
};

// <OffthreadVideo> frozen on a remapped time: speed-ramped playback
export const RampVideo: React.FC<{
	clip: string;
	time: number;
	alpha?: boolean;
	style?: React.CSSProperties;
}> = ({clip, time, alpha, style}) => (
	<Freeze frame={time * FPS}>
		<OffthreadVideo
			muted
			transparent={alpha}
			src={staticFile(`clips/${clip}${alpha ? '_a.webm' : '.mp4'}`)}
			style={{width: '100%', height: '100%', display: 'block', ...style}}
		/>
	</Freeze>
);

export const Tex: React.FC<{name: string; style?: React.CSSProperties}> = ({name, style}) => (
	<Img src={staticFile(name)} style={{position: 'absolute', left: 0, top: 0, width: '100%', height: '100%', ...style}} />
);

// ---------------------------------------------------------------- text
export const Lyric: React.FC<{local: number; color: string; size?: number; at?: number; handle?: boolean; style?: React.CSSProperties}> = ({
	local,
	color,
	size = 19,
	at = 0,
	handle = true,
	style,
}) => {
	const lines = ["I'm gonna be your", 'bubblegum bitch'];
	return (
		<div style={{position: 'absolute', fontFamily: 'Inter', color, whiteSpace: 'nowrap', ...style}}>
			{lines.map((l, i) => {
				const p = sp(local - at - i * 3);
				return (
					<div
						key={l}
						style={{
							fontWeight: 800,
							fontSize: size,
							lineHeight: 1.18,
							letterSpacing: -0.2,
							opacity: Math.min(1, p * 1.4),
							transform: `translateY(${(1 - p) * 9}px)`,
						}}
					>
						{l}
					</div>
				);
			})}
			{handle ? (
				<div style={{fontWeight: 400, fontSize: size * 0.56, marginTop: 6, opacity: Math.min(1, sp(local - at - 6) * 1.4)}}>arcane . edit</div>
			) : null}
		</div>
	);
};

// ---------------------------------------------------------------- deterministic randomness (per frame)
export const rng = (seed: number) => {
	let a = seed >>> 0;
	return () => {
		a = (a + 0x6d2b79f5) | 0;
		let t = Math.imul(a ^ (a >>> 15), 1 | a);
		t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
		return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
	};
};
const gauss = (r: () => number) => Math.sqrt(-2 * Math.log(r() + 1e-9)) * Math.cos(2 * Math.PI * r());

// ---------------------------------------------------------------- glitch / VHS
export const RGBSplit: React.FC<{dx: number; children: React.ReactNode}> = ({dx, children}) => {
	const id = cssId(useId());
	if (Math.abs(dx) < 0.5) {
		return <>{children}</>;
	}
	return (
		<AbsoluteFill>
			<svg width={0} height={0} style={{position: 'absolute'}}>
				<defs>
					<filter id={id} x="-5%" y="0%" width="110%" height="100%" colorInterpolationFilters="sRGB">
						<feColorMatrix in="SourceGraphic" type="matrix" values="1 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 1 0" result="r" />
						<feOffset in="r" dx={dx} dy={0} result="r2" />
						<feColorMatrix in="SourceGraphic" type="matrix" values="0 0 0 0 0  0 1 0 0 0  0 0 0 0 0  0 0 0 1 0" result="g" />
						<feColorMatrix in="SourceGraphic" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 1 0 0  0 0 0 1 0" result="b" />
						<feOffset in="b" dx={-dx} dy={0} result="b2" />
						<feBlend in="r2" in2="g" mode="screen" result="rg" />
						<feBlend in="rg" in2="b2" mode="screen" />
					</filter>
				</defs>
			</svg>
			<AbsoluteFill style={{filter: `url(#${id})`}}>{children}</AbsoluteFill>
		</AbsoluteFill>
	);
};

// horizontal tear bands (copies of the picture shifted sideways)
export const Slices: React.FC<{seed: number; n: number; amp: number; children: React.ReactNode}> = ({seed, n, amp, children}) => {
	const r = rng(seed);
	const bands = Array.from({length: n}, () => {
		const y = Math.floor(r() * (W - 10));
		const h = Math.min(6 + Math.floor(r() * 64), W - y);
		return {y, h, dx: gauss(r) * amp};
	});
	return (
		<AbsoluteFill>
			<AbsoluteFill>{children}</AbsoluteFill>
			{bands.map((b, i) => (
				<AbsoluteFill key={i} style={{clipPath: `inset(${b.y}px 0px ${W - b.y - b.h}px 0px)`}}>
					<AbsoluteFill style={{transform: `translateX(${b.dx}px)`}}>{children}</AbsoluteFill>
				</AbsoluteFill>
			))}
		</AbsoluteFill>
	);
};

// teal VHS tracking tears: partial-width shifted bands, tint, noise, scanlines, RGB split
export const VHS: React.FC<{seed: number; strength: number; children: React.ReactNode}> = ({seed, strength, children}) => {
	const r = rng(seed);
	const tears = Array.from({length: Math.floor(2 + 4 * strength)}, () => {
		const y = Math.floor(r() * (W - 20));
		const h = Math.min(4 + Math.floor(r() * (16 + 50 * strength)), W - y);
		const x0 = Math.floor((r() - 0.33) * W * 0.8);
		const x1 = x0 + Math.floor(W / 3 + r() * W);
		return {y, h, sh: gauss(r) * (70 * strength + 12), tint: 0.22 + 0.33 * r(), x0, x1, g: Math.floor(r() * 6)};
	});
	const lines = Array.from({length: Math.floor(1 + 2 * strength)}, () => Math.floor(r() * (W - 3)));
	return (
		<RGBSplit dx={3 + 7 * strength}>
			<AbsoluteFill>
				{children}
				{tears.map((t, i) => (
					<AbsoluteFill
						key={i}
						style={{
							clipPath: `inset(${t.y}px 0px ${W - t.y - t.h}px 0px)`,
							WebkitMaskImage: `linear-gradient(90deg, transparent ${t.x0}px, #000 ${t.x0 + 60}px, #000 ${t.x1 - 60}px, transparent ${t.x1}px)`,
							maskImage: `linear-gradient(90deg, transparent ${t.x0}px, #000 ${t.x0 + 60}px, #000 ${t.x1 - 60}px, transparent ${t.x1}px)`,
						}}
					>
						<AbsoluteFill style={{transform: `translateX(${t.sh}px)`}}>{children}</AbsoluteFill>
						<AbsoluteFill style={{backgroundColor: TEAL, opacity: t.tint}} />
						<Tex name={`tex/grain_${t.g}.png`} style={{mixBlendMode: 'overlay', opacity: 0.9}} />
					</AbsoluteFill>
				))}
				{lines.map((y, i) => (
					<div key={i} style={{position: 'absolute', left: 0, top: y, width: W, height: 2, background: 'rgba(242,255,235,0.65)'}} />
				))}
				<AbsoluteFill style={{background: 'repeating-linear-gradient(180deg, rgba(0,0,0,0.09) 0px, rgba(0,0,0,0.09) 1px, transparent 1px, transparent 3px)'}} />
			</AbsoluteFill>
		</RGBSplit>
	);
};

// white glitch hit: horizontal smear, over-exposure and bright bars
export const GlitchFlash: React.FC<{seed: number; children: React.ReactNode}> = ({seed, children}) => {
	const id = cssId(useId());
	const r = rng(seed);
	const bars = Array.from({length: 7}, () => ({
		y: Math.floor(r() * (W - 40)),
		h: 10 + Math.floor(r() * 70),
		x: Math.floor(r() * (W / 2)),
		w: 150 + Math.floor(r() * 550),
		v: 0.8 + 0.2 * r(),
	}));
	return (
		<RGBSplit dx={10}>
			<AbsoluteFill>
				<svg width={0} height={0} style={{position: 'absolute'}}>
					<defs>
						<filter id={id} x="0" y="0" width="100%" height="100%" colorInterpolationFilters="sRGB">
							<feGaussianBlur stdDeviation="45 0" edgeMode="duplicate" />
							<feComponentTransfer>
								<feFuncR type="linear" slope="1.9" intercept="0.05" />
								<feFuncG type="linear" slope="1.9" intercept="0.05" />
								<feFuncB type="linear" slope="1.9" intercept="0.05" />
							</feComponentTransfer>
						</filter>
					</defs>
				</svg>
				<AbsoluteFill style={{filter: `url(#${id})`}}>{children}</AbsoluteFill>
				{bars.map((b, i) => (
					<div key={i} style={{position: 'absolute', left: b.x, top: b.y, width: b.w, height: b.h, background: `rgba(255,247,230,${b.v})`}} />
				))}
			</AbsoluteFill>
		</RGBSplit>
	);
};

// moving neon teal light bars behind the hero close-ups
export const Stripes: React.FC<{t: number; phase: number}> = ({t, phase}) => {
	const P = 150;
	const off = (((t * 1.35 + phase) % 1) + 1) % 1;
	const dash = (((t * 0.4 + phase * 0.7) % 1) + 1) % 1;
	const bar = `repeating-linear-gradient(180deg, transparent 0px, transparent 44px, rgba(46,196,182,0.18) 56px, rgba(46,196,182,0.8) 67px, rgba(205,255,250,1) 74px, rgba(46,196,182,0.8) 81px, rgba(46,196,182,0.18) 92px, transparent 104px, transparent ${P}px)`;
	const mask = `repeating-linear-gradient(90deg, #000 0px, #000 190px, rgba(0,0,0,0.25) 215px, rgba(0,0,0,0.25) 245px, #000 270px)`;
	return (
		<AbsoluteFill style={{overflow: 'hidden'}}>
			<div
				style={{
					position: 'absolute',
					left: -700,
					top: -700,
					width: 2600,
					height: 2600,
					transform: `rotate(-22deg) translate(${-dash * 270}px, ${off * P}px)`,
					background: bar,
					WebkitMaskImage: mask,
					maskImage: mask,
				}}
			/>
			<AbsoluteFill style={{background: 'linear-gradient(180deg, rgba(0,0,0,0.3) 0%, rgba(0,0,0,0) 60%)'}} />
		</AbsoluteFill>
	);
};

// dithered texture instead of a CSS gradient: no 8-bit banding on dark footage
export const Vignette: React.FC<{strength?: number}> = ({strength = 0.45}) => (
	<Tex name="tex/vignette.png" style={{opacity: Math.min(1, strength)}} />
);
