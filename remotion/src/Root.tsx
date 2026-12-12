import React from 'react';
import {Composition, staticFile} from 'remotion';
import {loadFont} from '@remotion/fonts';
import {Edit} from './Edit';
import {DURATION, FPS, W} from './timeline';

for (const weight of ['400', '600', '800']) {
	loadFont({family: 'Inter', url: staticFile(`fonts/inter-latin-${weight}-normal.woff2`), weight});
}

export const Root: React.FC = () => (
	<Composition id="Edit" component={Edit} durationInFrames={DURATION} fps={FPS} width={W} height={W} />
);
