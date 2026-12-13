# A single workspace, two lighting backends

The workspace, layout, controls and themes belong to native Qt. The embedded
Jubilee reference is a local light renderer, not a second application.
The immutable reference in this directory has not been edited.

## What diverged

Earlier builds requested the embedded renderer only for Jubilee. That
renderer resolved its own palette, separately from Qt. Also, Safe graphics
hid decorations that took up layout space and changed some native materials,
so a recovery toggle could move text and change the composition.

## What stays the same

The selected Qt theme supplies five beam colors to both backends. Native
widgets keep their dimensions, position and palette when Safe graphics is
switched. The common vector accents occupy margins rather than reading or
input areas. Normal graphics can add the reference renderer's light; Safe
graphics keeps the common accents static and does not start WebEngine or
the moving field. Turning light intensity to zero hides the accents as well.
Lighting speed, motion and quality are separate from choosing a theme.

## Desktop acceptance

Check the same project, same theme, and same window size before and after
toggling **Settings → Lighting → Safe graphics**. The welcome mark,
header, starter cards, transcript and composer should stay in place; only
moving light and extra reflections should change. Use `start-safe.bat`
if a graphics problem prevents reaching Settings. Switching themes in
normal mode with the enhanced renderer active should recolor the beams
without reloading the workspace. Check the actual renderer in Settings.

The locked Linux Qt suite covers the software and recovery paths, and the
JavaScript checks cover the hosted palette and lifecycle contract. A
standalone sandboxed QtWebEngine Canvas test exercises the actual local
light page. It does not substitute for testing the full native WebGL
composition or driver behavior on Windows.
