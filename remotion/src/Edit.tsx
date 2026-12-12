import React from 'react';
import {AbsoluteFill, Audio, Img, interpolate, staticFile, useCurrentFrame} from 'remotion';
import {CameraMotionBlur} from '@remotion/motion-blur';
import {Back, Closeup, Face, Full, Gallery, galleryPalette, Goggles, Insert, Intro, Sit} from './scenes';
import palettes from './palettes.json';
import {AUDIO_FADE_FROM, BLACK_FROM, DURATION, isStrobe, OUTRO_START, sceneAt, W} from './timeline';

// The 12 motion-blur samples are summed with plus-lighter at 1/12 opacity in 8-bit layers, which
// posterises dark gradients. A different grain pattern in every sample dithers the rounding away.
const Dither: React.FC<{f: number}> = ({f}) => {
	const k = Math.round((((f % 1) + 1) % 1) * 16);
	const i = (k + Math.floor(f) * 5) % 6;
	return (
		<Img
			src={staticFile(`tex/grain_${i}.png`)}
			style={{
				position: 'absolute',
				left: 0,
				top: 0,
				width: W,
				height: W,
				mixBlendMode: 'overlay',
				opacity: 0.42,
				transform: `scale(${k % 2 ? -1 : 1}, ${k % 4 < 2 ? 1 : -1}) translate(${(k * 37) % 9}px, ${(k * 53) % 7}px)`,
			}}
		/>
	);
};

const SceneView: React.FC<{f: number}> = ({f}) => {
	const s = sceneAt(f);
	if (!s) {
		return null;
	}
	switch (s.kind) {
		case 'intro':
			return <Intro s={s} f={f} />;
		case 'gallery':
			return <Gallery s={s} f={f} />;
		case 'goggles':
			return <Goggles s={s} f={f} />;
		case 'insert':
			return <Insert s={s} f={f} />;
		case 'closeup':
			return <Closeup s={s} f={f} />;
		case 'back':
			return <Back s={s} f={f} />;
		case 'face':
			return <Face s={s} f={f} />;
		case 'full':
			return <Full s={s} f={f} />;
		case 'sit':
			return <Sit s={s} f={f} />;
		default:
			return null;
	}
};

// everything the camera sees: rendered 12 times per frame by <CameraMotionBlur> at sub-frame times.
// Each sample is an isolated layer, so the world needs its own opaque black backdrop: otherwise the
// overlay grain has nothing to blend with while the intro fades in and shows up as flat grey noise.
const World: React.FC = () => {
	const f = useCurrentFrame();
	return (
		<AbsoluteFill style={{backgroundColor: 'black'}}>
			<SceneView f={f} />
			<Dither f={f} />
		</AbsoluteFill>
	);
};

const SUBS: [number, number, string][] = [
	[48, 68, 'Bravo,'],
	[68, 116, 'Bravo, sis.'],
];

// screen-space layer on top of the camera (not motion blurred): swatches, subtitles, grain, strobes
const Overlays: React.FC<{frame: number}> = ({frame}) => {
	if (frame >= BLACK_FROM || isStrobe(frame)) {
		return <AbsoluteFill style={{backgroundColor: 'black'}} />;
	}
	const s = sceneAt(frame);
	const pal = s?.kind === 'gallery' ? ['#A80088', ...(palettes as Record<string, string[]>)[galleryPalette(frame)].slice(0, 3)] : s?.palette ?? [];
	const sub = SUBS.find(([a, b]) => frame >= a && frame < b);
	const g = frame % 6;
	return (
		<AbsoluteFill>
			{sub ? (
				<div
					style={{
						position: 'absolute',
						left: 0,
						width: W,
						top: 1008,
						textAlign: 'center',
						fontFamily: 'Inter',
						fontWeight: 400,
						fontSize: 25,
						letterSpacing: 0.2,
						color: 'white',
						textShadow: '1px 2px 3px rgba(0,0,0,0.75)',
					}}
				>
					{sub[2]}
				</div>
			) : null}
			{s && s.kind !== 'intro' && frame < OUTRO_START
				? pal.map((c, i) => (
						<div key={i} style={{position: 'absolute', left: 24 + 30 * i, top: 23, width: 21, height: 21, backgroundColor: c}} />
					))
				: null}
			<Img
				src={staticFile(`tex/grain_${g}.png`)}
				style={{
					position: 'absolute',
					left: 0,
					top: 0,
					width: W,
					height: W,
					mixBlendMode: 'overlay',
					opacity: 0.08,
					transform: `scale(${g % 2 ? -1 : 1}, ${g % 3 ? 1 : -1})`,
				}}
			/>
		</AbsoluteFill>
	);
};

// B&W grade that keeps the blue hair (alpha = 5 * (B - R) - 0.35, clamped)
const Filters: React.FC = () => (
	<svg width={0} height={0} style={{position: 'absolute'}}>
		<defs>
			<filter id="keepBlue" colorInterpolationFilters="sRGB">
				<feColorMatrix in="SourceGraphic" type="saturate" values="0" result="gray" />
				<feComponentTransfer in="gray" result="grayc">
					<feFuncR type="linear" slope="1.3" intercept="-0.1" />
					<feFuncG type="linear" slope="1.3" intercept="-0.1" />
					<feFuncB type="linear" slope="1.3" intercept="-0.1" />
				</feComponentTransfer>
				<feColorMatrix
					in="SourceGraphic"
					type="matrix"
					values="0.85 0 0 0 0  0 1.05 0 0 0  0 0 1.3 0 0.02  -5 0 5 0 -0.35"
					result="blue"
				/>
				<feComposite in="blue" in2="SourceGraphic" operator="in" result="blue2" />
				<feMerge>
					<feMergeNode in="grayc" />
					<feMergeNode in="blue2" />
				</feMerge>
			</filter>
		</defs>
	</svg>
);

export const Edit: React.FC = () => {
	const frame = useCurrentFrame();
	return (
		<AbsoluteFill style={{backgroundColor: 'black'}}>
			<Audio
				src={staticFile('audio/ref.wav')}
				volume={(f) =>
					f < AUDIO_FADE_FROM
						? 1
						: Math.sin((Math.PI / 2) * (1 - interpolate(f, [AUDIO_FADE_FROM, DURATION], [0, 1], {extrapolateRight: 'clamp'})))
				}
			/>
			<Filters />
			{frame < BLACK_FROM ? (
				<CameraMotionBlur shutterAngle={270} samples={12}>
					<World />
				</CameraMotionBlur>
			) : null}
			<Overlays frame={frame} />
		</AbsoluteFill>
	);
};
