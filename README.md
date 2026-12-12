# edit

Beat-synced 1080×1080 / 60 fps / 20.43 s edit, built in **Remotion (React + TypeScript)**.
The final render with sound is `output.mp4` in the repository root.

## Layout

```
remotion/
  src/
    timeline.ts   beat grid, scene list, strobes, shake hits (all in 60 fps frames)
    motion.ts     camera physics: Easing.bezier(0.16,1,0.3,1), spring(), spring shake impulses, sin(frame/40) drift
    components.tsx 3D stage (perspective 1200px, preserve-3d, overscan 1.2), planes, speed-ramped OffthreadVideo, glitch layers
    scenes.tsx    intro, 3-picture 3D gallery, goggles / insert / closeup / back / face / full / sit scenes, outro
    Edit.tsx      <CameraMotionBlur shutterAngle={270} samples={12}>, audio, strobes, subtitles, swatches, grain
  public/         prepared assets (reference audio, clip cuts, alpha cutouts, fan art, textures, fonts)
  tools/
    prepare_assets.py  one-off asset preparation (ffmpeg cuts, rembg masks, textures); no animation
    stills.mjs         render single frames for checking
    sheet.py           contact sheet of rendered stills
```

## Render

```bash
cd remotion && npm install
```

```bash
cd remotion && npx remotion render src/index.ts Edit ../output.mp4
```

`remotion.config.ts` points at the pre-installed headless Chromium; set `REMOTION_CHROME` to use another browser binary.
