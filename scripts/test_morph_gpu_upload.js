/* Exercise the exact generated GPU upload method against an instrumented GL stub.
   This validates texture lifetimes, not hardware rendering. */
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
const html = fs.readFileSync(__dirname + '/../gigaforge/desktop/qml/photonic/reference-field.html', 'utf8');
const start = html.indexOf(' upload(){');
const end = html.indexOf(' targetBind(', start);
assert(start >= 0 && end > start);

const c = vm.createContext({});
vm.runInContext(`
    let routes = [], masks = [], panelFields = [], W = 1100, H = 720;
    let revision = 0, safe = false;
    const zeroForces = Array.from({length: 257}, () => ({amp: 0, spin: 0, mx: 0, my: 0}));
    const window = {GFPhotonicHost: {morphRevision: () => revision, safeLdr: () => safe}};
    this.Upload = class {${html.slice(start, end)}};
    this.set = (rs, ms, rev, useSafeLdr = false) => {
        routes = rs;
        masks = ms;
        revision = rev;
        safe = useSafeLdr;
        for (const route of routes) route.forces = zeroForces;
    };
`, c);

let calls = [], bound, transforms = [];
const gl = {
    bindTexture(t, v) { bound = v; },
    texImage2D() { calls.push('allocate:' + bound); },
    texSubImage2D() { calls.push('update:' + bound); },
    texParameteri() {},
};
const h = new c.Upload();
Object.assign(h, {
    g: gl, base: 'base', force: 'force', mask: 'mask',
    el: {width: 550, height: 360}, maskCanvas: {},
    mc: {
        fillRect() {}, beginPath() {}, roundRect() {}, stroke() {}, fill() {},
        setTransform(...args) { transforms.push(args); },
    },
    tex(t) { calls.push('allocate:' + t); },
});

const routes = [{base: Array.from({length: 257}, (_, i) => [i, 0, 0, 1])}];
const masks = [];
c.set(routes, masks, 0);
h.upload();
assert(calls.includes('allocate:base') && calls.includes('allocate:mask'));
assert.deepEqual(h.maskCanvas, {width: 1100, height: 720});
assert.deepEqual(transforms.at(-1), [1, 0, 0, 1, 0, 0]);
calls = [];

routes[0].base[0][0] = 42;
c.set(routes, masks, 1);
h.upload();
assert.deepEqual(calls, ['update:base']);
calls = [];

const panel = [{x: 10, y: 10, w: 20, h: 20, pad: 0}];
c.set(routes, panel, 1, true);
h.upload();
assert.deepEqual(calls, ['allocate:mask']);
assert.deepEqual(h.maskCanvas, {width: 550, height: 360});
assert.deepEqual(transforms.at(-1), [0.5, 0, 0, 0.5, 0, 0]);
calls = [];

c.set([], panel, 1, true);
h.upload();
assert(calls.includes('allocate:base') && !calls.includes('allocate:mask'));
console.log('PASS: full allocation, spline-only update, bounded safe-LDR mask, route retirement');
