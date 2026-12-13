import QtQuick

QtObject {
    id: root

    property string themeName: "pearl"
    property bool light: themeName === "pearl"
    property bool compact: false
    property bool motion: true

    readonly property bool jubileeTheme: themeName === "jubilee"
    readonly property bool graphiteTheme: themeName === "graphite" || jubileeTheme
    readonly property bool verdantTheme: themeName === "verdant"

    // Four palettes for one shell, independent of the current light renderer.
    readonly property color field: light ? "#E7EFF3" : jubileeTheme ? "#030B14" : graphiteTheme ? "#070B12" : "#08201D"
    readonly property color field2: light ? "#DCE7EC" : jubileeTheme ? "#06111B" : graphiteTheme ? "#0E1520" : "#041815"
    readonly property color surface: light ? "#D7F3F8F7" : jubileeTheme ? "#AD091A27" : graphiteTheme ? "#66151E2B" : "#1896D4B5"
    readonly property color surface2: light ? "#EAF9FCFB" : jubileeTheme ? "#B8102536" : graphiteTheme ? "#99151E2B" : "#99103027"
    readonly property color surface3: light ? "#F7FCFEFF" : jubileeTheme ? "#D3122D40" : graphiteTheme ? "#D01B2836" : "#D30C3429"
    readonly property color line: light ? "#FFD0DEE2" : jubileeTheme ? "#FF28556A" : graphiteTheme ? "#59253344" : "#3189D4BD"
    readonly property color lineSoft: light ? "#FFE3EDF0" : jubileeTheme ? "#7028556A" : graphiteTheme ? "#30253344" : "#1D89D4BD"
    readonly property color lineStrong: light ? "#FFAAC1C9" : jubileeTheme ? "#FF397890" : graphiteTheme ? "#8C253344" : "#5D89D4BD"
    readonly property color controlLine: light ? "#FF9EB8C1" : jubileeTheme ? "#A375A5FF" : graphiteTheme ? "#A34D9FFF" : "#6386EFC3"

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
    readonly property color ink: light ? "#0B1B24" : jubileeTheme ? "#E8F4FA" : graphiteTheme ? "#EAF1F8" : "#E3F5EC"
    readonly property color ink2: light ? "#3C5563" : jubileeTheme ? "#B6CBD5" : graphiteTheme ? "#C1D0DF" : "#D7EFE3"
    readonly property color ink3: light ? "#4E6973" : jubileeTheme ? "#A1BDC9" : graphiteTheme ? "#A2B4C5" : "#83B3A0"
    readonly property color ink4: light ? "#5A6E75" : jubileeTheme ? "#91AAB8" : graphiteTheme ? "#91A4B8" : "#789F8D"
    readonly property color graphite: light ? "#435C67" : jubileeTheme ? "#B7CCD6" : graphiteTheme ? "#C1D0DF" : "#C7E4D6"
    readonly property color mist: light ? "#596F77" : jubileeTheme ? "#92ADBC" : graphiteTheme ? "#91A4B8" : "#91B5A2"

    readonly property color rail: light ? "#EDF4F4FC" : jubileeTheme ? "#F0131633" : graphiteTheme ? "#F21C1928" : "#F0232A20"
    readonly property color rail2: light ? "#EEE8F4F7" : jubileeTheme ? "#F0082B38" : graphiteTheme ? "#F1283040" : "#F111352D"
    readonly property color railInk: light ? "#31566A" : ink
    readonly property color railInk2: light ? "#546F7E" : ink3
    readonly property color railLine: light ? "#9CAAC3D0" : jubileeTheme ? "#4654B8CB" : graphiteTheme ? "#4D819FCB" : "#4380E8BE"
    readonly property color railHover: light ? "#55C9E7EF" : jubileeTheme ? "#2033F2D2" : graphiteTheme ? "#204D9FFF" : "#1C86EFC3"
    readonly property color railActive: light ? "#A6C8E7F5" : jubileeTheme ? "#3533F2D2" : graphiteTheme ? "#399EBBFF" : "#3F56DEAB"
    readonly property color navActive: railActive
    readonly property color navGlow: light ? "#267F87" : jubileeTheme ? "#33F2D2" : graphiteTheme ? "#A9C3FF" : "#84FFD5"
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
    readonly property color primary: light ? "#177F88" : jubileeTheme ? "#33F2D2" : graphiteTheme ? "#28E8C5" : "#44C6A0"
    readonly property color primaryInk: light ? "#146E76" : jubileeTheme ? "#33F2D2" : graphiteTheme ? "#28E8C5" : "#44C6A0"
    readonly property color primaryDeep: light ? "#105F69" : jubileeTheme ? "#13A993" : graphiteTheme ? "#18B89D" : "#23A879"
    readonly property color primaryTint: light ? "#DDEEF0" : jubileeTheme ? "#2933F2D2" : graphiteTheme ? "#2928E8C5" : "#2934D399"
    readonly property color aqua: light ? "#368F9C" : jubileeTheme ? "#33F2D2" : graphiteTheme ? "#28E8C5" : "#54C8B2"
    readonly property color aquaInk: light ? "#256F7B" : jubileeTheme ? "#97F8E8" : graphiteTheme ? "#9AF7E8" : "#A1EBDD"
    readonly property color cobalt: light ? "#5577C7" : jubileeTheme ? "#75A5FF" : graphiteTheme ? "#4D9FFF" : "#9ABAF5"
    readonly property color cobaltInk: light ? "#3F5DA8" : jubileeTheme ? "#A2C0FF" : graphiteTheme ? "#8EC2FF" : "#9ABAF5"
    readonly property color lilac: light ? "#9A87DD" : jubileeTheme ? "#A68BFF" : graphiteTheme ? "#A58BFA" : "#C3B4FF"
    readonly property color lilacInk: light ? "#6D5AB4" : jubileeTheme ? "#C5B5FF" : graphiteTheme ? "#C9BBFF" : "#C3B4FF"
    readonly property color aquaTint: light ? "#DDECF3" : jubileeTheme ? "#2933F2D2" : graphiteTheme ? "#2928E8C5" : "#315F9ED4"
    readonly property color mint: light ? "#238F76" : jubileeTheme ? "#72E8A5" : graphiteTheme ? "#6EE7A0" : "#6ED5AD"
    readonly property color mintDeep: light ? "#0F6E5B" : jubileeTheme ? "#35A878" : graphiteTheme ? "#24A56D" : "#23A879"
    readonly property color mintGlow: light ? "#4ABF9C" : jubileeTheme ? "#72E8A5" : graphiteTheme ? "#6EE7A0" : "#64D5A8"
    readonly property color mintGlass: light ? "#6699E5D2" : jubileeTheme ? "#2A72E8A5" : graphiteTheme ? "#2A6EE7A0" : "#6034D399"
    // mintInk is a badge foreground, so it is measured against mintTint, not
    // against the field: #0B7F62 was 4.27 on the field and 4.39 on its own
    // tint.  #096B52 is 5.57 / 5.73.
    readonly property color mintInk: light ? "#096B52" : jubileeTheme ? "#B5F5CC" : graphiteTheme ? "#A8F3C1" : "#A7F3D0"
    readonly property color mintTint: light ? "#FFE2F5EF" : jubileeTheme ? "#2672E8A5" : graphiteTheme ? "#266EE7A0" : "#2634D399"
    readonly property color amber: light ? "#D69318" : jubileeTheme ? "#F1BD67" : graphiteTheme ? "#F1BA65" : "#E8C268"
    readonly property color amberInk: light ? "#8A5A05" : jubileeTheme ? "#FFD993" : graphiteTheme ? "#F4D18C" : "#F3D58B"
    readonly property color amberTint: light ? "#FFFDF3DC" : jubileeTheme ? "#2CF1BD67" : graphiteTheme ? "#2CF1BA65" : "#22E8C268"
    readonly property color red: light ? "#C8443F" : jubileeTheme ? "#F18A9E" : graphiteTheme ? "#ED7185" : "#F38FB1"
    readonly property color redInk: light ? "#A5322D" : jubileeTheme ? "#FFB0BD" : graphiteTheme ? "#FFA5B4" : "#FDA4AF"
    readonly property color redTint: light ? "#FFFBE9E8" : jubileeTheme ? "#2AF18A9E" : graphiteTheme ? "#2BED7185" : "#22F38FB1"
    // lime is a badge foreground too.  #91B84C on its own tint was 1.84 -- the
    // worst pair in the file -- because the tint was a 10% wash of the same hue.
    // The tint is now a real pale lime and the foreground is the readable value.
    readonly property color lime: light ? "#4A6218" : jubileeTheme ? "#B2D875" : graphiteTheme ? "#B7D76A" : "#B2D875"
    readonly property color limeTint: light ? "#FFE8F2D8" : jubileeTheme ? "#22B2D875" : graphiteTheme ? "#22A3E635" : "#22A7E163"
    readonly property color fail: red
    readonly property color failTint: redTint
    readonly property color warn: amberInk
    readonly property color warnTint: amberTint
    readonly property color verified: mint
    readonly property color verifiedTint: mintTint

    readonly property color consoleBg: light ? "#08141D" : jubileeTheme ? "#030B14" : graphiteTheme ? "#070B12" : "#071A14"
    readonly property color console2: light ? "#10232D" : jubileeTheme ? "#0A1B27" : graphiteTheme ? "#0E1520" : "#0B211A"
    readonly property color console3: light ? "#1B3540" : jubileeTheme ? "#102536" : graphiteTheme ? "#151E2B" : "#142D24"
    readonly property color consoleInk: light ? "#D7E6EC" : jubileeTheme ? "#E8F4FA" : graphiteTheme ? "#EAF1F8" : "#E4F2EC"
    readonly property color consoleDim: light ? "#94ADB7" : jubileeTheme ? "#92ADBC" : graphiteTheme ? "#91A4B8" : "#91B5A2"

    readonly property color topbarTop: light ? "#FBF7FEFF" : jubileeTheme ? "#F2103643" : graphiteTheme ? "#F52E3749" : "#F020453B"
    readonly property color topbarBottom: light ? "#F5EFEFFF" : jubileeTheme ? "#F41E1B3F" : graphiteTheme ? "#F5262036" : "#F32C3120"
    readonly property color glassHighlight: light ? "#F8FFFFFF" : jubileeTheme ? "#294FECD7" : graphiteTheme ? "#29BFD6FF" : "#2DAFFCDC"
    // Stronger surfaces stand in for backdrop blur on Qt Quick platforms where
    // native background blur is unavailable, keeping floating tools legible.
    readonly property color glassTop: light ? "#F4FFFFFF" : jubileeTheme ? "#D1133447" : graphiteTheme ? "#D8283246" : "#D714382F"
    readonly property color glassBottom: light ? "#EAE8F1FB" : jubileeTheme ? "#D6111B34" : graphiteTheme ? "#E1191A2C" : "#DE0F261E"

    // The central text stack stays opaque. No backdrop peak or animated beam
    // can wash out chat or composer labels. Only the framing glass catches it.
    readonly property color readingTop: light ? "#E9F7FA" : jubileeTheme ? "#0D2B3D" : graphiteTheme ? "#222838" : "#0D3029"
    readonly property color readingMiddle: light ? "#FBFDFF" : jubileeTheme ? "#071525" : graphiteTheme ? "#0E1420" : "#061C18"
    readonly property color readingBottom: light ? "#F0F0FC" : jubileeTheme ? "#171930" : graphiteTheme ? "#1D1A2D" : "#19291F"
    readonly property color composerStart: light ? "#E7F5F7" : jubileeTheme ? "#0D3040" : graphiteTheme ? "#202A3A" : "#0B312C"
    readonly property color composerMiddle: light ? "#F6FAFF" : jubileeTheme ? "#112238" : graphiteTheme ? "#171F2E" : "#0C241B"
    readonly property color composerEnd: light ? "#F2EFFF" : jubileeTheme ? "#241F42" : graphiteTheme ? "#261E36" : "#2A2A1D"
    readonly property color rimStart: light ? "#4DC3CD" : jubileeTheme ? "#76FFF0" : graphiteTheme ? "#9FD6FF" : "#84FFD5"
    readonly property color rimEnd: light ? "#7784DF" : jubileeTheme ? "#9E9BFF" : graphiteTheme ? "#CFABFF" : "#FFCB6D"
    readonly property color newChatStart: light ? "#0F6E76" : jubileeTheme ? "#5FF3D1" : graphiteTheme ? "#BDDCFF" : "#6BE4B4"
    readonly property color newChatEnd: light ? "#304F97" : jubileeTheme ? "#74B6F9" : graphiteTheme ? "#B9AAFA" : "#E6CF80"

    // A single, serializable colour ramp for the native ribbons, optional
    // background renderer and swatches. Keep the two ends on the glass rim.
    readonly property var beamPalette: (light ? [rimStart, primary, aqua, cobalt, rimEnd]
        : jubileeTheme ? [rimStart, primary, mint, cobalt, rimEnd]
        : graphiteTheme ? [rimStart, cobalt, cobaltInk, lilac, rimEnd]
        : [rimStart, primary, mint, amber, rimEnd]).map(function(c) { return c.toString() })

    readonly property color kineticSendStart: light ? "#2853A8" : "#75E7FF"
    readonly property color kineticSendMiddle: light ? "#414BA9" : "#849BFF"
    readonly property color kineticSendEnd: light ? "#6942A8" : "#BC8AFF"
    readonly property color kineticSendInk: light ? "#FFFFFF" : "#101B38"
    readonly property color actionInk: light ? "#FFFFFF" : jubileeTheme ? "#030B14" : graphiteTheme ? "#07121B" : "#06251B"

    readonly property string display: "Segoe UI"
    readonly property string text: "Segoe UI"
    readonly property string serif: "Georgia"
    readonly property string mono: "Consolas"
    readonly property string code: "Consolas"

    readonly property int pageMargin: compact ? 18 : jubileeTheme ? 12 : 24
    readonly property int gap: compact ? 12 : jubileeTheme ? 10 : 16
    readonly property int radius: compact ? 14 : (light ? 17 : jubileeTheme ? 20 : graphiteTheme ? 17 : 20)
    readonly property int radiusInner: compact ? 10 : (graphiteTheme ? 12 : 13)
    readonly property int radiusControl: compact ? 8 : (graphiteTheme ? 10 : 10)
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
