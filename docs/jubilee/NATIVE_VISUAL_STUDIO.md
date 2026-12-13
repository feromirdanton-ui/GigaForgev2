# Native visual studio

This update takes its cues from the immutable `TheReference.html` without
replacing the desktop shell with a browser mockup. The optional reference
renderer still runs only where its existing desktop requirements are met.
No runtime permissions, provider configuration, or transcripts are migrated.

- Jubilee, Graphite, Verdant and Pearl have separate material palettes.
  Glass frames and bevels catch the background; the reading surface stays
  opaque. The composer, navigation and starter cards have distinct roles
  and accents. This is native gradient composition, not per-panel blur.
- The main and floating composers share vector icons and a width budget.
  Icons retain their hit targets at compact widths, with labels appearing
  when there is room. Press/hover motion follows the existing global and
  studio motion settings; Safe graphics removes the moving effects.
- Settings groups Style, Lighting, Connection and launch/permission controls
  into separate sections. Real theme previews and current renderer
  diagnostics live beside the controls they describe.
- In the native Canvas field, adjacent silk strips reuse their common edge.
  The rail accent uses a single 32×512 logical-pixel image and the existing
  field phase; it is static with reduced motion and not loaded in Safe
  graphics. The attached reference HTML is unchanged.

## Check the sampler

With the locked Qt test environment, compare against a trusted checkout of
`7cec0101e5f38cb6bbd0c8ceb675aa1c1cecd712`:

```text
python -I scripts/benchmark_silk.py /path/to/trusted-baseline
python -I scripts/check_offline.py --suite qt
```

For eight strips and 53 positions, the isolated silk pass performs 477
instead of 1,272 wave evaluations (62.5% fewer). The 1,272 output vertices
are identical, in order, in idle, pointer, click and focus fixtures. This
does not measure frame rate or total GPU load.

## Desktop acceptance

Check the native app at compact and wide widths. On Windows, compare normal
`start.bat` with `start-safe.bat` if the GPU still produces artifacts.
Check the renderer displayed under **Settings → Lighting**; a Linux
software screenshot does not establish hardware or WebEngine parity.
