import React, {useId} from 'react';
import {AbsoluteFill, interpolate} from 'remotion';
import {
	clipTime,
	cssId,
	GlitchFlash,
	Lyric,
	Plane,
	RampVideo,
	RGBSplit,
	Slices,
	Stage3D,
	Stripes,
	Tex,
	VHS,
	Vignette,
	wx,
} from './components';
import {add, Cam, IN_EXPO, OUT_EXPO, breathe, exitAmount, sceneCam, shake, sp} from './motion';
import {FPS, GREY, MAG, OUTRO_START, Scene, TEAL, W} from './timeline';

const clamp01 = (u: number) => Math.min(1, Math.max(0, u));
// discrete frame index of a (sub-frame) motion-blur sample: all samples of one output frame agree
const frameIndex = (f: number) => Math.floor(f + 1e-6);

const TEAL_GRADE: React.CSSProperties = {filter: 'contrast(1.16) saturate(0.95) brightness(1.06)'};

const TealLight: React.FC<{amount?: number}> = ({amount = 0.42}) => (
	<>
		<AbsoluteFill style={{backgroundColor: TEAL, mixBlendMode: 'soft-light', opacity: amount}} />
		<AbsoluteFill style={{backgroundColor: 'rgba(46,196,182,0.05)', mixBlendMode: 'screen'}} />
	</>
);

// ================================================================= 0.00-2.07 intro
export const Intro: React.FC<{s: Scene; f: number}> = ({s, f}) => {
	const u = (f - 108) / 14; // 1.80 s -> 2.03 s: exponential 3D push
	const push = u > 0 ? IN_EXPO(clamp01(u)) : 0;
	const pull = u > 0 ? OUT_EXPO(clamp01(u)) : 0;
	const anchor = {x: wx(0.43 * W), y: wx(0.3 * W)}; // the figure: pulled to the centre while pushing in
	const cam: Cam = add(breathe(f), {x: anchor.x * pull, y: anchor.y * pull, z: 1050 * push, rz: 7 * push});
	const t = clipTime('intro', s.t0 ?? 0, s.ramp, f);
	const expo = 0.86 * (1 + 1.15 * push);
	const fade = OUT_EXPO(clamp01((f - 6) / 22));
	const idx = frameIndex(f);
	const stage = (
		<Stage3D cam={cam}>
			<Plane w={W} h={W}>
				<RampVideo clip="intro" time={t} style={{filter: `brightness(${expo}) contrast(1.18) saturate(0.7)`}} />
				<TealLight amount={0.28} />
				<Vignette strength={0.92} />
			</Plane>
		</Stage3D>
	);
	return (
		<AbsoluteFill style={{opacity: fade}}>
			{idx >= 116 && idx < 122 ? (
				<RGBSplit dx={6}>
					<Slices seed={idx * 7} n={6} amp={90}>
						{stage}
					</Slices>
				</RGBSplit>
			) : (
				stage
			)}
		</AbsoluteFill>
	);
};

// ================================================================= 2.07-4.53 three pictures in one 3D space
const G_IN = 124;
const G_P2 = 176; // 2.93 s kick: whip right to picture 2
const G_P3 = 224; // 3.73 s kick: whip back left to picture 3
const PICS = [
	{x: 0, y: 0, z: 0},
	{x: 1300, y: -30, z: -180},
	{x: -1300, y: 20, z: -100},
];
const BLOTS = [
	{x: -760, y: -470, z: -420, s: 760, r: 18, i: 0},
	{x: 690, y: 430, z: -380, s: 900, r: -32, i: 1},
	{x: 2050, y: -380, z: -520, s: 1000, r: 64, i: 2},
	{x: -2000, y: 460, z: -460, s: 980, r: -12, i: 3},
	{x: 620, y: -560, z: 120, s: 380, r: 40, i: 4},
	{x: -640, y: 540, z: 160, s: 420, r: -70, i: 5},
	{x: 1930, y: 560, z: 90, s: 360, r: 12, i: 0},
	{x: -1950, y: -560, z: 140, s: 400, r: 95, i: 2},
	{x: 30, y: -700, z: -600, s: 820, r: 150, i: 1},
	{x: 1300, y: 760, z: -700, s: 1100, r: -110, i: 3},
	{x: -1320, y: -760, z: -650, s: 1000, r: 75, i: 4},
	{x: 2700, y: 40, z: -300, s: 700, r: 20, i: 5},
	{x: -2700, y: -40, z: -300, s: 700, r: -20, i: 1},
];

const flight = (t: number) => sp(t) - sp(t - 8); // arc of a whip: peaks mid-flight, then lands

export const galleryCam = (s: Scene, f: number): Cam => {
	const land = OUT_EXPO(clamp01((f - G_IN) / 40)); // sharp fly-in onto picture 1, viscous landing
	const s2 = sp(f - G_P2);
	const s3 = sp(f - G_P3);
	const b2 = flight(f - G_P2);
	const b3 = flight(f - G_P3);
	let c: Cam = {
		x: (PICS[1].x - PICS[0].x) * s2 + (PICS[2].x - PICS[1].x) * s3,
		y: 150 * (1 - land) + (PICS[1].y - PICS[0].y) * s2 + (PICS[2].y - PICS[1].y) * s3,
		z: -1700 * (1 - land) - (PICS[1].z - PICS[0].z) * s2 - (PICS[2].z - PICS[1].z) * s3 - 380 * b2 - 520 * b3,
		rx: 8 * (1 - land),
		ry: -9 * b2 + 11 * b3,
		rz: -12 * (1 - land) + 3 * b2 - 4 * b3,
	};
	c = add(c, add(breathe(f), shake(f)));
	if (s.exit) {
		c = add(c, s.exit, exitAmount(s.exit, f, s.b));
	}
	return c;
};

export const galleryPalette = (f: number) => (f < G_P2 + 6 ? 'fan1' : f < G_P3 + 6 ? 'fan2' : 'fan3');

const Paint: React.FC<{color: string; opacity?: number}> = ({color, opacity = 0.55}) => (
	<AbsoluteFill style={{backgroundColor: color, isolation: 'isolate'}}>
		<Tex name="tex/paint.png" style={{mixBlendMode: 'overlay', opacity}} />
	</AbsoluteFill>
);

export const Gallery: React.FC<{s: Scene; f: number}> = ({s, f}) => {
	const local = f - s.a;
	return (
		<Stage3D cam={galleryCam(s, f)} bg={MAG}>
			<Plane w={9000} h={5200} z={-900}>
				<Paint color={MAG} opacity={0.45} />
			</Plane>
			{BLOTS.filter((b) => b.z < 0).map((b, i) => (
				<Plane key={`bb${i}`} x={b.x} y={b.y} z={b.z} w={b.s} h={b.s} rz={b.r}>
					<Tex name={`tex/blot_${b.i}.png`} />
				</Plane>
			))}
			{/* picture 1: the coat, magenta + black grunge frame */}
			<Plane x={PICS[0].x} y={PICS[0].y} z={PICS[0].z - 2} w={W} h={W}>
				<Tex name="tex/frame_black.png" />
			</Plane>
			<Plane x={PICS[0].x + 50} y={PICS[0].y + 427 - 420} z={PICS[0].z + 40} w={382} h={840}>
				<Tex name="img/fan1.png" />
			</Plane>
			<Plane x={PICS[0].x - 260} y={PICS[0].y - 30} z={PICS[0].z + 10} w={260} h={90}>
				<Lyric local={local} at={8} color="#140012" />
			</Plane>
			{/* picture 2: braids, magenta wedge on black */}
			<Plane x={PICS[1].x} y={PICS[1].y} z={PICS[1].z - 4} w={W} h={W}>
				<AbsoluteFill style={{backgroundColor: '#050005'}} />
				<Tex name="tex/wedge.png" />
			</Plane>
			<Plane x={PICS[1].x - 40} y={PICS[1].y + 500 - 460} z={PICS[1].z + 50} w={445} h={920}>
				<Tex name="img/fan2.png" />
			</Plane>
			<Plane x={PICS[1].x + 260} y={PICS[1].y - 360} z={PICS[1].z + 10} w={260} h={90}>
				<Lyric local={f - G_P2} at={4} color="#140012" size={16} />
			</Plane>
			{/* picture 3: profile, grey + magenta rim + black grunge */}
			<Plane x={PICS[2].x} y={PICS[2].y} z={PICS[2].z - 4} w={W} h={W}>
				<Paint color={GREY} opacity={0.6} />
				<Tex name="tex/frame_rim.png" />
				<Tex name="tex/frame_black.png" />
			</Plane>
			<Plane x={PICS[2].x - 40} y={PICS[2].y + 495 - 450} z={PICS[2].z + 50} w={464} h={900}>
				<Tex name="img/fan3.png" />
			</Plane>
			<Plane x={PICS[2].x + 250} y={PICS[2].y + 40} z={PICS[2].z + 10} w={260} h={90}>
				<Lyric local={f - G_P3} at={4} color={MAG} />
			</Plane>
			{BLOTS.filter((b) => b.z >= 0).map((b, i) => (
				<Plane key={`fb${i}`} x={b.x} y={b.y} z={b.z} w={b.s} h={b.s} rz={b.r}>
					<Tex name={`tex/blot_${b.i}.png`} />
				</Plane>
			))}
		</Stage3D>
	);
};

// ================================================================= teal goggles close-up (live)
export const Goggles: React.FC<{s: Scene; f: number}> = ({s, f}) => {
	const local = f - s.a;
	const t = clipTime('gog', s.t0 ?? 0, s.ramp, local);
	const panX = 179 - 296 * (t - 0.067); // follow the face across the wide frame
	const idx = frameIndex(f);
	const stage = (
		<Stage3D cam={sceneCam(s, f)}>
			<Plane w={1435} h={W} x={panX}>
				<RampVideo clip="gog" time={t} style={TEAL_GRADE} />
				<TealLight />
				<Vignette strength={0.55} />
			</Plane>
		</Stage3D>
	);
	const fr = idx - s.a;
	if (s.glitchOut && idx >= s.b - 2) {
		return <GlitchFlash seed={idx}>{stage}</GlitchFlash>;
	}
	if (s.vhs && [0, 1, 4].includes(fr % 7)) {
		return (
			<VHS seed={idx * 3} strength={0.55}>
				{stage}
			</VHS>
		);
	}
	return stage;
};

// ================================================================= small window insert on black
export const Insert: React.FC<{s: Scene; f: number}> = ({s, f}) => {
	const local = f - s.a;
	const clip = s.clip ?? 'hood';
	const t = clipTime(clip, s.t0 ?? 0, s.ramp, local);
	let cam = sceneCam(s, f);
	let dim = 0;
	if (s.outro) {
		// 14.50 s: sharp 3D pull-back with a slight twist, into absolute darkness by 14.80 s
		const u = clamp01((f - OUTRO_START) / 18);
		const a = f > OUTRO_START ? OUT_EXPO(u) : 0;
		const b = f > OUTRO_START ? IN_EXPO(u) : 0;
		cam = add(cam, {z: -900 * a - 2200 * b, rz: -28 * a - 70 * b, rx: 10 * a + 14 * b, y: -40 * a});
		dim = clamp01(u * 0.6 + b * 0.6);
	}
	const lift = clip === 'armp' ? 'brightness(1.85) contrast(1.06) saturate(0.95)' : 'contrast(1.1) saturate(0.92)';
	const tiny: React.CSSProperties = {position: 'absolute', fontFamily: 'Inter', fontSize: 10, lineHeight: 1.5, color: 'rgba(235,235,235,0.75)', whiteSpace: 'pre'};
	const stage = (
		<Stage3D cam={cam}>
			<Plane w={230} h={442} y={wx(533)}>
				<RampVideo clip={clip} time={t} style={{filter: lift}} />
				<AbsoluteFill style={{backgroundColor: TEAL, mixBlendMode: 'soft-light', opacity: 0.25}} />
			</Plane>
			<Plane w={60} h={60} x={115 + 8 + 30} y={wx(268 + 140) + 30}>
				<div style={tiny}>{'// 01\n// 02\n// 03'}</div>
			</Plane>
			<Plane w={60} h={40} x={-115 - 48 + 30} y={wx(268 + 330) + 20}>
				<div style={tiny}>{'J1NX\n---- --'}</div>
			</Plane>
			{dim > 0 ? <Plane w={8000} h={8000} z={200} style={{backgroundColor: `rgba(0,0,0,${dim})`}} /> : null}
		</Stage3D>
	);
	const idx = frameIndex(f);
	const fr = idx - s.a;
	let out = stage;
	if (s.vhs) {
		out = (
			<VHS seed={idx * 5} strength={0.9}>
				{out}
			</VHS>
		);
	}
	if (s.glitchIn && fr < 2) {
		return <GlitchFlash seed={idx}>{out}</GlitchFlash>;
	}
	if (s.glitchIn && fr < 5) {
		return (
			<RGBSplit dx={6}>
				<Slices seed={idx * 11} n={5} amp={50}>
					{out}
				</Slices>
			</RGBSplit>
		);
	}
	return out;
};

// ================================================================= hero close-up: live cut-out over teal light bars
export const Closeup: React.FC<{s: Scene; f: number}> = ({s, f}) => {
	const local = f - s.a;
	const clip = s.clip ?? 'grin';
	const t = clipTime(clip, s.t0 ?? 0, s.ramp, local);
	const idx = frameIndex(f);
	const fr = idx - s.a;
	const stage = (
		<Stage3D cam={sceneCam(s, f)}>
			<Plane w={1700} h={1700} z={-300}>
				<Stripes t={f / FPS} phase={s.a * 0.013} />
			</Plane>
			<Plane w={1200} h={1200} z={-120}>
				<RampVideo clip={clip} time={t} style={{filter: 'brightness(0.2) saturate(0.7)', opacity: 0.6, mixBlendMode: 'screen'}} />
			</Plane>
			<Plane w={W} h={W}>
				<RampVideo
					clip={clip}
					time={t}
					alpha
					style={{filter: 'contrast(1.12) saturate(1.05) brightness(1.06) drop-shadow(0 0 9px rgba(46,196,182,0.85)) drop-shadow(0 0 2px rgba(150,255,245,0.9))'}}
				/>
			</Plane>
			<Plane w={1500} h={1500} z={40} style={{pointerEvents: 'none'}}>
				<Vignette strength={0.5} />
			</Plane>
		</Stage3D>
	);
	const n = s.slices ?? 0;
	if (fr < n) {
		const k = 1 - fr / n;
		return (
			<RGBSplit dx={8 * k}>
				<Slices seed={idx * 13} n={6} amp={120 * k * k}>
					{stage}
				</Slices>
			</RGBSplit>
		);
	}
	return stage;
};

// ================================================================= back / braids (live), sinking into darkness
export const Back: React.FC<{s: Scene; f: number}> = ({s, f}) => {
	const local = f - s.a;
	const t = clipTime('back', s.t0 ?? 0, s.ramp, local);
	const u = clamp01(local / (s.b - (s.nb ?? 0) - s.a));
	return (
		<Stage3D cam={sceneCam(s, f)}>
			<Plane w={W} h={W}>
				<RampVideo clip="back" time={t} style={{filter: 'saturate(0.75) contrast(1.18) brightness(1.02)'}} />
				<TealLight amount={0.38} />
				<Vignette strength={0.5} />
				<AbsoluteFill style={{backgroundColor: 'black', opacity: 0.55 * u * u * u}} />
			</Plane>
		</Stage3D>
	);
};

// ================================================================= B&W face, magenta grunge grows over the background
export const Face: React.FC<{s: Scene; f: number}> = ({s, f}) => {
	const local = f - s.a - 2; // the content clock of the reference shot (cut moved 2 frames earlier)
	const clip = s.clip ?? 'eyes';
	const t = clipTime(clip, s.t0 ?? 0, s.ramp, Math.max(local, 0));
	const tl = local / FPS;
	const g = OUT_EXPO(clamp01((tl - 0.07) / 0.3)); // growth graph: sharp start, viscous spread
	const th = interpolate(g, [0, 1], [1.1, 0.26]); // threshold in grow-map units
	const id = cssId(useId());
	const slope = 38;
	const grey = s.variant === 'grey';
	return (
		<Stage3D cam={sceneCam(s, f)}>
			<svg width={0} height={0} style={{position: 'absolute'}}>
				<defs>
					<filter id={`${id}a`} colorInterpolationFilters="sRGB">
						<feComponentTransfer>
							<feFuncA type="linear" slope={slope} intercept={-slope * (th - 0.025)} />
						</feComponentTransfer>
					</filter>
					<filter id={`${id}d`} colorInterpolationFilters="sRGB">
						<feComponentTransfer>
							<feFuncA type="linear" slope={14} intercept={-14 * (th + 0.2)} />
						</feComponentTransfer>
					</filter>
					<filter id={`${id}e`} colorInterpolationFilters="sRGB">
						<feColorMatrix type="matrix" values="0 0 0 0 0.302  0 0 0 0 0.314  0 0 0 0 0.322  0 0 0 1 0" />
						<feComponentTransfer>
							<feFuncA type="linear" slope={14} intercept={-14 * (th + 0.26)} />
						</feComponentTransfer>
					</filter>
					<filter id={`${id}b`} colorInterpolationFilters="sRGB">
						<feColorMatrix type="matrix" values="0 0 0 0 0.302  0 0 0 0 0.314  0 0 0 0 0.322  0 0 0 1 0" />
						<feComponentTransfer>
							<feFuncA type="linear" slope={slope} intercept={-slope * th} />
						</feComponentTransfer>
					</filter>
				</defs>
			</svg>
			<Plane w={W} h={W}>
				<RampVideo clip={clip} time={t} style={{filter: 'url(#keepBlue)'}} />
				<Tex name="tex/grow.png" style={{filter: `url(#${id}a)`}} />
				{grey ? <Tex name="tex/grow.png" style={{filter: `url(#${id}b)`}} /> : null}
				<Tex name="tex/grow_spots.png" style={{filter: `url(#${id}a)`, opacity: 0.85}} />
			</Plane>
			<Plane w={W} h={W} z={30}>
				<RampVideo clip={clip} time={t} alpha style={{filter: 'url(#keepBlue)'}} />
				{/* the far edge of the growth paints over the body too */}
				<Tex name="tex/grow.png" style={{filter: `url(#${id}d)`}} />
				{grey ? <Tex name="tex/grow.png" style={{filter: `url(#${id}e)`}} /> : null}
			</Plane>
			<Plane w={300} h={100} x={wx(0.715 * W) + 150} y={wx(0.4 * W) + 50} z={50}>
				<Lyric local={local} at={12} color="#140012" />
			</Plane>
		</Stage3D>
	);
};

// ================================================================= full-body cut-out on magenta / grey grunge
export const Full: React.FC<{s: Scene; f: number}> = ({s, f}) => {
	const local = f - s.a;
	const grey = s.variant === 'grey';
	return (
		<Stage3D cam={sceneCam(s, f)}>
			<Plane w={1500} h={1500} z={-160}>
				<Paint color={grey ? GREY : MAG} opacity={0.6} />
			</Plane>
			<Plane w={W} h={W} z={-20}>
				{grey ? <Tex name="tex/frame_rim.png" /> : null}
				<Tex name="tex/frame_black.png" />
			</Plane>
			<Plane w={300} h={100} x={wx(0.125 * W) + 150} y={wx(0.47 * W) + 50} z={10}>
				<Lyric local={local} at={1} color={grey ? MAG : '#140012'} />
			</Plane>
			{s.who === 'fan1' ? (
				<Plane w={382} h={837} x={54} y={427 - 418} z={60}>
					<Tex name="img/fan1.png" />
				</Plane>
			) : (
				<Plane w={W} h={W} z={60}>
					<RampVideo
						clip={s.clip ?? 'arm'}
						time={clipTime(s.clip ?? 'arm', s.t0 ?? 0, s.ramp, local)}
						alpha
						style={{filter: 'brightness(1.35) contrast(1.2) saturate(1.1) drop-shadow(0 0 6px rgba(46,196,182,0.6))'}}
					/>
				</Plane>
			)}
		</Stage3D>
	);
};

// ================================================================= sitting cut-out on the magenta wedge
export const Sit: React.FC<{s: Scene; f: number}> = ({s, f}) => {
	const local = f - s.a;
	const tl = local / FPS;
	const ghost = s.who === 'fan2' ? 0.3 * (1 - OUT_EXPO(clamp01(tl / 0.55))) : 0;
	const fan = s.who === 'fan3' ? {w: 464, h: 900, b: 495} : {w: 445, h: 918, b: 504};
	const dir = s.mirror ? -1 : 1;
	return (
		<Stage3D cam={sceneCam(s, f)} bg="#030003">
			<Plane w={1400} h={1400} z={-80} x={-25 * OUT_EXPO(clamp01(tl / 0.8)) * dir} sx={dir}>
				<Tex name="tex/wedge.png" />
			</Plane>
			{ghost > 0.005 ? (
				<Plane w={382 * 0.92} h={837 * 0.92} x={-300 - 80 * tl} y={40} z={-30} style={{opacity: ghost}}>
					<Tex name="img/fan1.png" />
				</Plane>
			) : null}
			<Plane w={fan.w} h={fan.h} x={-126 * dir} y={fan.b - fan.h / 2} z={50} sx={dir}>
				<Tex name={`img/${s.who}.png`} />
			</Plane>
			<Plane w={240} h={80} x={wx(0.58 * W) + 120} y={wx(0.045 * W) + 40} z={20} style={{opacity: 0.8}}>
				<Lyric local={local} at={6} color="#140012" size={15} handle={false} />
			</Plane>
		</Stage3D>
	);
};
