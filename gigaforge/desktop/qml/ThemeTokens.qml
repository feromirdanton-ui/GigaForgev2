import QtQuick

QtObject {
    id: root

    property string themeName: "pearl"
    property bool light: themeName === "pearl"
    property bool compact: false
    property bool motion: true

    // ── breakpoints ─────────────────────────────────────────────────────────
    // Four named thresholds instead of the thirteen ad-hoc literals that were
    // scattered through the QML (1320, 1200, 1420, 980, 900, 760, 700, 660,
    // 620, 560, 480...).  Every layout decision now reads one of these, so a
    // width that reflows one panel reflows the others with it.
    //
    //   wide    -- full three-column workspace, rail labels visible
    //   medium  -- rail collapses to icons, side panels narrow
    //   narrow  -- side panels fold away, single content column
    //   compact -- phone-width: everything stacks, toolbars wrap
    readonly property int bpWide: 1370
    readonly property int bpMedium: 1120
    readonly property int bpNarrow: 900
    readonly property int bpCompact: 660
    // Content thresholds, not shell breakpoints: the task panel switches to a
    // stacked layout below 980px of *pane* width, and the context panel drops
    // to its dense spacing below 820px of *window* height.  They were bare
    // literals in Main.qml; naming them keeps the two kinds of threshold from
    // being confused with the four shell breakpoints above.
    readonly property int bpTaskCompact: 980
    readonly property int bpHCompact: 820

    function atLeast(width, breakpoint) { return width >= breakpoint }
    function below(width, breakpoint) { return width < breakpoint }

    readonly property bool graphiteTheme: themeName === "graphite"
    readonly property bool verdantTheme: themeName === "verdant"
    // The fourth palette, ported from the Jubilee reference: a deep navy field
    // with translucent glass panels and a cyan/indigo spectrum.  It is a dark
    // theme, so ``light`` stays false for it and every dark branch applies.
    // Each token below carries its symbiotic value as a leading branch, so the
    // three original palettes are untouched byte for byte.
    readonly property bool symbioticTheme: themeName === "symbiotic"

    // Three distinct materials from the styleesh2 reference: pearl glass,
    // precise graphite, and bioluminescent verdant.
    readonly property color field: symbioticTheme ? "#030B14" : light ? "#E7EFF3" : graphiteTheme ? "#11171C" : "#08201D"
    readonly property color field2: symbioticTheme ? "#02080F" : light ? "#DCE7EC" : graphiteTheme ? "#0B1116" : "#041815"
    readonly property color surface: symbioticTheme ? "#AD091A27" : light ? "#D7F3F8F7" : graphiteTheme ? "#18A7C6D8" : "#1896D4B5"
    readonly property color surface2: symbioticTheme ? "#D2102536" : light ? "#EAF9FCFB" : graphiteTheme ? "#D21B242B" : "#CA103027"
    readonly property color surface3: symbioticTheme ? "#E0163648" : light ? "#F7FCFEFF" : graphiteTheme ? "#E51E2B33" : "#E50C3429"
    readonly property color line: symbioticTheme ? "#FF28556A" : light ? "#FFD0DEE2" : graphiteTheme ? "#319CBBD1" : "#3189D4BD"
    readonly property color lineSoft: symbioticTheme ? "#FF1E4054" : light ? "#FFE3EDF0" : graphiteTheme ? "#1F9CBBD1" : "#1D89D4BD"
    readonly property color lineStrong: symbioticTheme ? "#FF3A6E85" : light ? "#FFAAC1C9" : graphiteTheme ? "#609CBBD1" : "#5D89D4BD"
    readonly property color controlLine: symbioticTheme ? "#FF4A7E96" : light ? "#FF9EB8C1" : graphiteTheme ? "#718EB0C4" : "#6386EFC3"

    // The ink ladder is TEXT, all of it, and it is ordered by brightness:
    // ink (body) > ink2 > ink3 > ink4 (the quietest rung).  Every rung clears
    // the 4.5 AA floor on every surface it is painted on -- measured, not
    // assumed, by gigaforge/desktop/qml_tokens.py and tests/test_qml_tokens.py.
    //
    // ink4 used to be #8498A0 in pearl: 2.58 on the field, and it is the colour
    // of 28 labels set at 7.5-9px.  It is now #5A6E75 (4.60 on the field, 5.28
    // on the lightest surface) and still reads quieter than ink3 (#4E6973,
    // 5.02).  The dark themes had the same defect in the other direction:
    // #65727D was 3.01 on graphite's surface3 and #648B79 was 3.66 on
    // verdant's, so both were lifted until the quietest rung still clears AA.
    readonly property color ink: symbioticTheme ? "#E8F4FA" : light ? "#0B1B24" : graphiteTheme ? "#E7ECEF" : "#E3F5EC"
    readonly property color ink2: symbioticTheme ? "#C3D8E4" : light ? "#3C5563" : graphiteTheme ? "#DFE5E9" : "#D7EFE3"
    readonly property color ink3: symbioticTheme ? "#92ADBC" : light ? "#4E6973" : graphiteTheme ? "#8D98A3" : "#83B3A0"
    readonly property color ink4: symbioticTheme ? "#7C99AB" : light ? "#5A6E75" : graphiteTheme ? "#8996A1" : "#789F8D"
    readonly property color graphite: symbioticTheme ? "#A8C0CE" : light ? "#435C67" : graphiteTheme ? "#C7D2D9" : "#C7E4D6"
    readonly property color mist: symbioticTheme ? "#8FA9B8" : light ? "#596F77" : graphiteTheme ? "#91A0AA" : "#91B5A2"

    readonly property color rail: symbioticTheme ? "#FF061019" : light ? "#0D282B" : graphiteTheme ? "#E7171B20" : "#E6081F18"
    readonly property color rail2: symbioticTheme ? "#FF08161F" : light ? "#12393A" : graphiteTheme ? "#F01A1F24" : "#F00B2B22"
    readonly property color railInk: light ? "#EAF3F6" : ink
    readonly property color railInk2: light ? "#9DB3BE" : ink3
    readonly property color railLine: symbioticTheme ? "#FF1E4054" : light ? "#2DFFFFFF" : graphiteTheme ? "#2496B0C4" : "#2186EFC3"
    readonly property color railHover: symbioticTheme ? "#1C33F2D2" : light ? "#18FFFFFF" : graphiteTheme ? "#1C96B0C4" : "#1C86EFC3"
    readonly property color railActive: symbioticTheme ? "#2E33F2D2" : light ? "#213CE0C2" : graphiteTheme ? "#262DD4BF" : "#2634D399"
    readonly property color navActive: railActive
    readonly property color navGlow: symbioticTheme ? "#33F2D2" : light ? "#60E0BE" : graphiteTheme ? "#2DD4BF" : "#6EE7B7"
    readonly property color navRule: railLine

    // ── accents: fill vs text ────────────────────────────────────────────────
    // The same split the web panel and the Tk palette carry, because the defect
    // is the same one: a colour chosen to be *seen* (a bar, a dot, a border, a
    // gradient stop) was also used to *read* (a label, a chip, a link).  A fill
    // only has to be visible; text has to clear 4.5.
    //
    // ``primary``/``aqua``/``cobalt``/``lilac`` stay the fills.  Every place the
    // colour becomes text uses the matching ``*Ink`` token, which is the darker
    // value in the light theme and the lighter one in the dark themes.
    //
    // Measured before the split, in pearl: primary #177F88 was 4.07 on the
    // field, aqua #368F9C 3.24, cobalt #5577C7 3.72, lilac #9A87DD 2.62 -- and
    // aqua is the colour of the terminal and chat button glyphs.
    readonly property color primary: symbioticTheme ? "#33F2D2" : light ? "#177F88" : graphiteTheme ? "#46CFC8" : "#44C6A0"
    readonly property color primaryInk: symbioticTheme ? "#5CF6DC" : light ? "#146E76" : graphiteTheme ? "#46CFC8" : "#44C6A0"
    readonly property color primaryDeep: symbioticTheme ? "#23D9C0" : light ? "#105F69" : graphiteTheme ? "#28B8B4" : "#23A879"
    readonly property color primaryTint: symbioticTheme ? "#1F33F2D2" : light ? "#DDEEF0" : graphiteTheme ? "#302DD4BF" : "#2934D399"
    readonly property color aqua: symbioticTheme ? "#75A5FF" : light ? "#368F9C" : graphiteTheme ? "#3FC7C0" : "#54C8B2"
    readonly property color aquaInk: symbioticTheme ? "#9CC0FF" : light ? "#256F7B" : graphiteTheme ? "#91F2E6" : "#A1EBDD"
    readonly property color cobalt: symbioticTheme ? "#75A5FF" : light ? "#5577C7" : graphiteTheme ? "#78A1FF" : "#9ABAF5"
    readonly property color cobaltInk: symbioticTheme ? "#9CC0FF" : light ? "#3F5DA8" : graphiteTheme ? "#78A1FF" : "#9ABAF5"
    readonly property color lilac: symbioticTheme ? "#A68BFF" : light ? "#9A87DD" : graphiteTheme ? "#B7A6FF" : "#C3B4FF"
    readonly property color lilacInk: symbioticTheme ? "#C0ACFF" : light ? "#6D5AB4" : graphiteTheme ? "#B7A6FF" : "#C3B4FF"
    readonly property color aquaTint: symbioticTheme ? "#1F75A5FF" : light ? "#DDECF3" : graphiteTheme ? "#336D8DFF" : "#315F9ED4"
    readonly property color mint: symbioticTheme ? "#2BE5B9" : light ? "#238F76" : graphiteTheme ? "#48D4A0" : "#6ED5AD"
    readonly property color mintDeep: symbioticTheme ? "#1FC9A2" : light ? "#0F6E5B" : graphiteTheme ? "#28BD83" : "#23A879"
    readonly property color mintGlow: symbioticTheme ? "#5CF0CE" : light ? "#4ABF9C" : graphiteTheme ? "#63D9AE" : "#64D5A8"
    readonly property color mintGlass: symbioticTheme ? "#3D2BE5B9" : light ? "#6699E5D2" : graphiteTheme ? "#3D2DD4BF" : "#6034D399"
    // mintInk is a badge foreground, so it is measured against mintTint, not
    // against the field: #0B7F62 was 4.27 on the field and 4.39 on its own
    // tint.  #096B52 is 5.57 / 5.73.
    readonly property color mintInk: symbioticTheme ? "#7FF0D6" : light ? "#096B52" : graphiteTheme ? "#A7F3D0" : "#A7F3D0"
    readonly property color mintTint: symbioticTheme ? "#1F2BE5B9" : light ? "#FFE2F5EF" : graphiteTheme ? "#224ADE80" : "#2634D399"
    readonly property color amber: symbioticTheme ? "#FBBF24" : light ? "#D69318" : graphiteTheme ? "#FBBF24" : "#E8C268"
    readonly property color amberInk: symbioticTheme ? "#FCD77A" : light ? "#8A5A05" : graphiteTheme ? "#FCD77A" : "#F3D58B"
    readonly property color amberTint: symbioticTheme ? "#1FFBBF24" : light ? "#FFFDF3DC" : graphiteTheme ? "#22FBBF24" : "#22E8C268"
    readonly property color red: symbioticTheme ? "#FB7185" : light ? "#C8443F" : graphiteTheme ? "#FB7185" : "#F38FB1"
    readonly property color redInk: symbioticTheme ? "#FDA4AF" : light ? "#A5322D" : graphiteTheme ? "#FDA4AF" : "#FDA4AF"
    readonly property color redTint: symbioticTheme ? "#1FFB7185" : light ? "#FFFBE9E8" : graphiteTheme ? "#22FB7185" : "#22F38FB1"
    // lime is a badge foreground too.  #91B84C on its own tint was 1.84 -- the
    // worst pair in the file -- because the tint was a 10% wash of the same hue.
    // The tint is now a real pale lime and the foreground is the readable value.
    readonly property color lime: symbioticTheme ? "#B7D76A" : light ? "#4A6218" : graphiteTheme ? "#B7D76A" : "#B2D875"
    readonly property color limeTint: symbioticTheme ? "#1FA3E635" : light ? "#FFE8F2D8" : graphiteTheme ? "#22A3E635" : "#22A7E163"
    readonly property color fail: red
    readonly property color failTint: redTint
    readonly property color warn: amberInk
    readonly property color warnTint: amberTint
    readonly property color verified: mint
    readonly property color verifiedTint: mintTint

    readonly property color consoleBg: symbioticTheme ? "#02080F" : light ? "#08141D" : "#071A14"
    readonly property color console2: symbioticTheme ? "#061019" : light ? "#10232D" : "#0B211A"
    readonly property color console3: symbioticTheme ? "#0B1B26" : light ? "#1B3540" : "#142D24"
    readonly property color consoleInk: symbioticTheme ? "#D7E6EC" : light ? "#D7E6EC" : "#E4F2EC"
    readonly property color consoleDim: symbioticTheme ? "#8FA9B8" : light ? "#94ADB7" : "#91B5A2"

    // The reference's demo transcript uses two inks that are not part of the
    // panel palette: the glyph inside the user's avatar (``#a4d8ec``) and the
    // monospace event log (``#a9c2ce``).  They are tokens rather than literals
    // so the palette audit can measure them and they follow the theme.
    readonly property color avatarInk: symbioticTheme ? "#A4D8EC" : light ? "#256F7B" : graphiteTheme ? "#A4D8EC" : "#A1EBDD"
    readonly property color traceInk: symbioticTheme ? "#A9C2CE" : light ? "#3C5563" : graphiteTheme ? "#A9C2CE" : "#A9C2CE"

    readonly property color topbarTop: symbioticTheme ? "#D80A1B28" : light ? "#F0FFFFFF" : graphiteTheme ? "#CC1A1F24" : "#CC0B2B22"
    readonly property color topbarBottom: symbioticTheme ? "#CC061019" : light ? "#DDEAF2F4" : graphiteTheme ? "#C214171B" : "#C207211A"
    readonly property color glassHighlight: symbioticTheme ? "#29DCFFF0" : light ? "#EDFFFFFF" : graphiteTheme ? "#14D2EBF0" : "#18DCFFF0"
    // Stronger surfaces stand in for backdrop blur on Qt Quick platforms where
    // native background blur is unavailable, keeping floating tools legible.
    readonly property color glassTop: symbioticTheme ? "#F0122A3C" : light ? "#F3FFFFFF" : graphiteTheme ? "#F51A1F24" : "#F00B2B22"
    readonly property color glassBottom: symbioticTheme ? "#F0081622" : light ? "#E8F4F9FA" : graphiteTheme ? "#F012171C" : "#EC0A241C"

    readonly property color actionInk: symbioticTheme ? "#042523" : light ? "#FFFFFF" : graphiteTheme ? "#11211F" : "#06251B"

    readonly property string display: "Segoe UI"
    readonly property string text: "Segoe UI"
    readonly property string serif: "Georgia"
    readonly property string mono: "Consolas"
    readonly property string code: "Consolas"

    readonly property int pageMargin: compact ? 18 : 24
    readonly property int gap: compact ? 12 : 16
    readonly property int radius: compact ? 14 : (light ? 17 : graphiteTheme ? 11 : 20)
    readonly property int radiusInner: compact ? 10 : (graphiteTheme ? 8 : 13)
    readonly property int radiusControl: compact ? 8 : (graphiteTheme ? 7 : 10)
    readonly property int radiusPill: 999

    readonly property color paper: field
    readonly property color plate: surface
    readonly property color recess: surface2
    readonly property color rule: line
    readonly property color ruleStrong: lineStrong
    readonly property color glassEdge: line
    readonly property color ember: primary
    readonly property color emberDeep: primaryDeep
    readonly property color emberTint: primaryTint
    readonly property color navCore: rail2
    readonly property color navBottom: rail
    readonly property color navInk: railInk
    readonly property color navMuted: railInk2
    readonly property color sun: amber
    readonly property color sky: aqua
}
