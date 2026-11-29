import QtQuick

QtObject {
    id: root

    property string themeName: "pearl"
    property bool light: themeName === "pearl"
    property bool compact: false
    property bool motion: true

    readonly property bool graphiteTheme: themeName === "graphite"
    readonly property bool verdantTheme: themeName === "verdant"

    // Three distinct materials from the styleesh2 reference: pearl glass,
    // precise graphite, and bioluminescent verdant.
    readonly property color field: light ? "#E7EFF3" : graphiteTheme ? "#070B12" : "#08201D"
    readonly property color field2: light ? "#DCE7EC" : graphiteTheme ? "#0E1520" : "#041815"
    readonly property color surface: light ? "#D7F3F8F7" : graphiteTheme ? "#66151E2B" : "#1896D4B5"
    readonly property color surface2: light ? "#EAF9FCFB" : graphiteTheme ? "#CC151E2B" : "#CA103027"
    readonly property color surface3: light ? "#F7FCFEFF" : graphiteTheme ? "#E61B2836" : "#E50C3429"
    readonly property color line: light ? "#FFD0DEE2" : graphiteTheme ? "#59253344" : "#3189D4BD"
    readonly property color lineSoft: light ? "#FFE3EDF0" : graphiteTheme ? "#30253344" : "#1D89D4BD"
    readonly property color lineStrong: light ? "#FFAAC1C9" : graphiteTheme ? "#8C253344" : "#5D89D4BD"
    readonly property color controlLine: light ? "#FF9EB8C1" : graphiteTheme ? "#A34D9FFF" : "#6386EFC3"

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
    readonly property color ink: light ? "#0B1B24" : graphiteTheme ? "#EAF1F8" : "#E3F5EC"
    readonly property color ink2: light ? "#3C5563" : graphiteTheme ? "#C1D0DF" : "#D7EFE3"
    readonly property color ink3: light ? "#4E6973" : graphiteTheme ? "#A2B4C5" : "#83B3A0"
    readonly property color ink4: light ? "#5A6E75" : graphiteTheme ? "#91A4B8" : "#789F8D"
    readonly property color graphite: light ? "#435C67" : graphiteTheme ? "#C1D0DF" : "#C7E4D6"
    readonly property color mist: light ? "#596F77" : graphiteTheme ? "#91A4B8" : "#91B5A2"

    readonly property color rail: light ? "#DDEBF5F7" : graphiteTheme ? "#E10E1520" : "#E6081F18"
    readonly property color rail2: light ? "#E6F2F8FA" : graphiteTheme ? "#F20E1520" : "#F00B2B22"
    readonly property color railInk: light ? "#31566A" : ink
    readonly property color railInk2: light ? "#546F7E" : ink3
    readonly property color railLine: light ? "#78B5CFD8" : graphiteTheme ? "#40253344" : "#2186EFC3"
    readonly property color railHover: light ? "#55C9E7EF" : graphiteTheme ? "#204D9FFF" : "#1C86EFC3"
    readonly property color railActive: light ? "#A6CDECF1" : graphiteTheme ? "#2928E8C5" : "#2634D399"
    readonly property color navActive: railActive
    readonly property color navGlow: light ? "#267F87" : graphiteTheme ? "#28E8C5" : "#6EE7B7"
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
    readonly property color primary: light ? "#177F88" : graphiteTheme ? "#28E8C5" : "#44C6A0"
    readonly property color primaryInk: light ? "#146E76" : graphiteTheme ? "#28E8C5" : "#44C6A0"
    readonly property color primaryDeep: light ? "#105F69" : graphiteTheme ? "#18B89D" : "#23A879"
    readonly property color primaryTint: light ? "#DDEEF0" : graphiteTheme ? "#2928E8C5" : "#2934D399"
    readonly property color aqua: light ? "#368F9C" : graphiteTheme ? "#28E8C5" : "#54C8B2"
    readonly property color aquaInk: light ? "#256F7B" : graphiteTheme ? "#9AF7E8" : "#A1EBDD"
    readonly property color cobalt: light ? "#5577C7" : graphiteTheme ? "#4D9FFF" : "#9ABAF5"
    readonly property color cobaltInk: light ? "#3F5DA8" : graphiteTheme ? "#8EC2FF" : "#9ABAF5"
    readonly property color lilac: light ? "#9A87DD" : graphiteTheme ? "#A58BFA" : "#C3B4FF"
    readonly property color lilacInk: light ? "#6D5AB4" : graphiteTheme ? "#C9BBFF" : "#C3B4FF"
    readonly property color aquaTint: light ? "#DDECF3" : graphiteTheme ? "#2928E8C5" : "#315F9ED4"
    readonly property color mint: light ? "#238F76" : graphiteTheme ? "#6EE7A0" : "#6ED5AD"
    readonly property color mintDeep: light ? "#0F6E5B" : graphiteTheme ? "#24A56D" : "#23A879"
    readonly property color mintGlow: light ? "#4ABF9C" : graphiteTheme ? "#6EE7A0" : "#64D5A8"
    readonly property color mintGlass: light ? "#6699E5D2" : graphiteTheme ? "#2A6EE7A0" : "#6034D399"
    // mintInk is a badge foreground, so it is measured against mintTint, not
    // against the field: #0B7F62 was 4.27 on the field and 4.39 on its own
    // tint.  #096B52 is 5.57 / 5.73.
    readonly property color mintInk: light ? "#096B52" : graphiteTheme ? "#A8F3C1" : "#A7F3D0"
    readonly property color mintTint: light ? "#FFE2F5EF" : graphiteTheme ? "#266EE7A0" : "#2634D399"
    readonly property color amber: light ? "#D69318" : graphiteTheme ? "#F1BA65" : "#E8C268"
    readonly property color amberInk: light ? "#8A5A05" : graphiteTheme ? "#F4D18C" : "#F3D58B"
    readonly property color amberTint: light ? "#FFFDF3DC" : graphiteTheme ? "#2CF1BA65" : "#22E8C268"
    readonly property color red: light ? "#C8443F" : graphiteTheme ? "#ED7185" : "#F38FB1"
    readonly property color redInk: light ? "#A5322D" : graphiteTheme ? "#FFA5B4" : "#FDA4AF"
    readonly property color redTint: light ? "#FFFBE9E8" : graphiteTheme ? "#2BED7185" : "#22F38FB1"
    // lime is a badge foreground too.  #91B84C on its own tint was 1.84 -- the
    // worst pair in the file -- because the tint was a 10% wash of the same hue.
    // The tint is now a real pale lime and the foreground is the readable value.
    readonly property color lime: light ? "#4A6218" : graphiteTheme ? "#B7D76A" : "#B2D875"
    readonly property color limeTint: light ? "#FFE8F2D8" : graphiteTheme ? "#22A3E635" : "#22A7E163"
    readonly property color fail: red
    readonly property color failTint: redTint
    readonly property color warn: amberInk
    readonly property color warnTint: amberTint
    readonly property color verified: mint
    readonly property color verifiedTint: mintTint

    readonly property color consoleBg: light ? "#08141D" : graphiteTheme ? "#070B12" : "#071A14"
    readonly property color console2: light ? "#10232D" : graphiteTheme ? "#0E1520" : "#0B211A"
    readonly property color console3: light ? "#1B3540" : graphiteTheme ? "#151E2B" : "#142D24"
    readonly property color consoleInk: light ? "#D7E6EC" : graphiteTheme ? "#EAF1F8" : "#E4F2EC"
    readonly property color consoleDim: light ? "#94ADB7" : graphiteTheme ? "#91A4B8" : "#91B5A2"

    readonly property color topbarTop: light ? "#F0FFFFFF" : graphiteTheme ? "#D90E1520" : "#CC0B2B22"
    readonly property color topbarBottom: light ? "#DDEAF2F4" : graphiteTheme ? "#C60E1520" : "#C207211A"
    readonly property color glassHighlight: light ? "#EDFFFFFF" : graphiteTheme ? "#20EAF1F8" : "#18DCFFF0"
    // Stronger surfaces stand in for backdrop blur on Qt Quick platforms where
    // native background blur is unavailable, keeping floating tools legible.
    readonly property color glassTop: light ? "#F3FFFFFF" : graphiteTheme ? "#B3151E2B" : "#F00B2B22"
    readonly property color glassBottom: light ? "#E8F4F9FA" : graphiteTheme ? "#C00E1520" : "#EC0A241C"

    readonly property color actionInk: light ? "#FFFFFF" : graphiteTheme ? "#07121B" : "#06251B"

    readonly property string display: "Segoe UI"
    readonly property string text: "Segoe UI"
    readonly property string serif: "Georgia"
    readonly property string mono: "Consolas"
    readonly property string code: "Consolas"

    readonly property int pageMargin: compact ? 18 : 24
    readonly property int gap: compact ? 12 : 16
    readonly property int radius: compact ? 14 : (light ? 17 : graphiteTheme ? 17 : 20)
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
