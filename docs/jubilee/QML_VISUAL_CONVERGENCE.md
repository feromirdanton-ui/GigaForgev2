# QML visual convergence — phase 1

Base: Wave 6, 01dabe14c27c1c7b24480bca630264eb978bd73e.

The active shell previously kept the reference HTML, adapter and ANIMA modules
as data, while LivingField and LivingCore used only the R10 native paths.
This change reconnects the original reference renderer to the actual desktop
scene, without replacing the Wave 6 shell, provider settings, evidence store,
or navigation.

- Jubilee Auto now tries the optional local Qt WebEngine renderer on hardware
  desktop launches. QML and Canvas remain explicit alternatives; missing or
  failed WebEngine retains the existing fallback. Headless/standalone QML
  probes do not initialize it.
- HARMONIA is visible in Studio. New settings enable the restored options;
  explicit persisted values are respected. Apply Harmonia to existing profiles
  if they kept the disabled flags.
- The snapshot uses real panel rectangles, reading masks, current phase and
  Wave 6 node states, with demo evidence excluded from active links. Lifecycle
  transfer marks are not reconstructed here.
- ANIMA's original projected filaments are reconnected to the semantic phase
  and clock. The old logo is reduced inside the sculpted core.
- TEMPO and full MATERIA integration are not restored in this pass.
- A QML contract test checks the actual snapshot, renderer gating and preset.
  Native rendering, performance and pixel parity still require acceptance on
  a desktop with Qt WebEngine. No browser mockup is offered as native evidence.

## Windows acceptance

1. Update main, start via start.bat, choose Jubilee and Harmonia in Studio.
2. In Settings check Graphics renderer: Reference · WebGL2 · HDR or
   Reference · Canvas 2D. If the reference fails, the label reports fallback.
   Choose renderer qml or canvas to explicitly return to the original native path.
3. Check agent catalog vs live execution, text masks, verification, reduced
   motion, input and popup interactions, and resize. Compare screenshots of
   the actual running window, not a separate HTML shell.

No provider credentials, runtime permissions or project data are migrated.

## Phase 2 — native material continuity and profile contracts

The Phase 1 CI run (49019495921) passed its Qt job and 855 + 372 Python tests, but stopped at the first legacy JavaScript profile assertion. Schema defaults are now separate from the HARMONIA factory profile: missing or malformed flags remain disabled, old profiles can turn off newer effects, and factory settings explicitly select the restored features. Reset preserves motion, theme and panel preferences. Existing persisted choices are not overwritten.

Materia is selectable in Studio and assigned to actual graph, composer and context QML cards. Existing navigation, transcript and file roles remain intact. Dense materials retain explicit custom surfaces. A lightweight reflection is rendered beneath card content. No extra per-card framebuffer is allocated.

The native focus rectangle now supplies finite width and height to the photonic adapter, with invalid rectangles rejected. The WebEngine overlay is transparent until its first usable report, avoiding double emission during startup. TEMPO is still not restored; full native visual parity requires desktop acceptance.

## Phase 3 — living agent graph

Phase 2 passed both GitHub Actions jobs (run 49020137036). The real AgentNetworkPanel now uses AUREA's shared graphPlan for the same coordinates of nodes, core and local structural paths. The optional GigaCore label is placed only when its bounds and clearance fit; its object name connects it to the existing reference protection mask. ANIMA role glyphs replace letters when enabled and when space permits. Canonical run states select independent status shapes, including queued and missing outcome. Catalog/unknown evidence semantics are unchanged. When the reference graph is active, native links are subdued and native animated sparks stop; fallback still animates running participants. Reduced motion also suppresses sparks. Added compact layout, status-enum and actual Qt geometry regression checks. No change to providers, tool permissions, task execution or original reference equations. Native desktop screenshot/performance acceptance remains outstanding.

## Phase 4 — one adaptive environment, no preset dependency

The user's Windows screenshot still shows the old native field and logo treatment. This is not evidence of reference parity. Phase 3 CI passed, but those tests use software/offscreen Qt and do not verify the WebEngine overlay on Windows.

Main now normalizes all legacy persisted visual settings through unifiedVisual: the restored artistic subsystems are always enabled in Jubilee, the renderer and adaptation are automatic, and only motion, layout, quality, intensity and speed survive as practical user preferences. The old preset definitions remain for legacy data contracts and regression tests but are not exposed in Studio. The Studio offers practical controls and shows the actual renderer plus a specific fallback status. TEMPO is not enabled yet because its full native integration is unfinished.

This change does not replace the native shell with the reference HTML UI. The real QML composition still needs visual convergence and a live Windows capture. No browser screenshot is used as proof. No provider settings, project data, or permissions are changed. Existing custom artistic presets are no longer applied to the live Jubilee environment; other appearance themes remain selectable.

## Phase 5 — safe adaptive rendering

Two screenshots show the old native desktop and a DEMO reference/browser surface with severe visual artifacts. They do not establish the Windows graphics driver cause. The desktop now offers three understandable performance modes, not artistic presets. All share a restrained configuration; legacy intensity is capped at 100%, motion/layout are retained. The embedded host uses a strict frame gate even for dirty snapshots, 18/25/30 FPS targets, 0.65/1.1/1.6 MP pixel budgets, and SDR render targets for the unified profile. Repeated overload reduces quality; six consecutive >100ms frames at the lowest tier stop the reference layer and release WebEngine to the native fallback. GPU failure selects the lowest Canvas tier; inactive gaps alone do not trigger overload. QML reports the effective tier and failure. Mask backing allocations are reused and native geometry is quantized outward. The immutable reference remains unchanged. This is a conservative reliability correction, not proof of Windows pixel parity or measured speedup. Native capture and long-running GPU stress tests remain required.

## Phase 6 — stable workspace and recovery

The Phase 5 CI run 49024263403 passed. The same three quality tiers remain; Safe graphics is a separate persistent recovery preference, not an artistic preset. It stops the photonic layer and native light shader, leaves a static palette and suppresses core/graph animation. Zero light intensity also unloads the reference. On reference failure the field becomes static, low-intensity native Canvas instead of restarting high-load GPU effects. Explicitly enabling and disabling Safe graphics clears the failed-layer latch for a deliberate retry. Settings sizing follows actual content height. Inactive windows send one pause snapshot, stop rendering and resume without accumulating time. Mask changes are coalesced into draw; Canvas dimensions are preserved, the GPU mask matches the bounded render target, morph uploads reuse storage, and GPU errors free resources and keep the desktop fallback sticky. CPU ribbon quality is bounded even on the first failed GPU frame. The immutable reference is unchanged and the generated host is checked against its builder. These changes do not constitute a real GPU soak test or measured FPS improvement on Windows.
