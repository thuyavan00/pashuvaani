/* PashuVaani: low-poly village models for the district official's 3D district (district3d.js).
 * Units are metres, y is up, the front of a house and the head of an animal face +x.
 * Animals carry userData.legs (hip pivots) and userData.head so they can walk and graze. */
import * as THREE from "three";

export const URGENCY = { red: 0xd24848, yellow: 0xe0a820, green: 0x24895b };
export const RANK = { red: 3, yellow: 2, green: 1 };

export function rng(seed) {          // mulberry32: the same village every time for the same farmer
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
export const hash = s => [...String(s)].reduce((h, c) => Math.imul(h ^ c.charCodeAt(0), 16777619) >>> 0, 2166136261);

const matCache = new Map();
export function mat(color, extra = {}) {
  const key = color + JSON.stringify(extra);
  if (!matCache.has(key)) matCache.set(key, new THREE.MeshLambertMaterial({ color, flatShading: true, ...extra }));
  return matCache.get(key);
}
export function mesh(geo, material, { x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0 } = {}) {
  const m = new THREE.Mesh(geo, material);
  m.position.set(x, y, z);
  m.rotation.set(rx, ry, rz);
  return m;
}
const box = (w, h, d) => new THREE.BoxGeometry(w, h, d);

// ---------------------------------------------------------------- scenery

export function palm(r) {
  const g = new THREE.Group();
  const lean = (r() - .5) * .35, h = 6 + r() * 3;
  for (let i = 0; i < 5; i++) {
    const seg = mesh(new THREE.CylinderGeometry(.22 - i * .02, .26 - i * .02, h / 5, 6), mat(0x8a6a4a), { y: h / 10 + i * h / 5, x: lean * i * .8 });
    seg.rotation.z = -lean * .35;
    g.add(seg);
  }
  const top = new THREE.Group();
  top.position.set(lean * 4, h, 0);
  for (let i = 0; i < 7; i++) {
    const l = mesh(box(.55, .06, 3), mat(0x4f8a3c));
    l.geometry.translate(0, 0, 1.4);
    l.rotation.set(.45 + r() * .3, i / 7 * Math.PI * 2 + r() * .3, 0, "YXZ");
    top.add(l);
  }
  top.add(mesh(new THREE.SphereGeometry(.38, 6, 5), mat(0x6b4f2e)));
  g.add(top);
  g.userData.sway = top;
  return g;
}
export function roundTree(r, big = 1) {
  const g = new THREE.Group();
  const h = (1.8 + r() * 1.2) * big;
  g.add(mesh(new THREE.CylinderGeometry(.24 * big, .34 * big, h, 6), mat(0x7a5a3c), { y: h / 2 }));
  const greens = [0x5f9a48, 0x6aa653, 0x4e8a3e, 0x7bb35c];
  for (let i = 0; i < 3 + Math.floor(r() * 2); i++) {
    const s = (1.3 + r() * .9) * big;
    g.add(mesh(new THREE.IcosahedronGeometry(s, 0), mat(greens[Math.floor(r() * greens.length)]),
      { x: (r() - .5) * 1.6 * big, y: h + s * .6 + r() * .6 * big, z: (r() - .5) * 1.6 * big }));
  }
  return g;
}
export function haystack() {
  const g = new THREE.Group();
  g.add(mesh(new THREE.CylinderGeometry(.9, 1.1, 1.2, 8), mat(0xd9b65e), { y: .6 }));
  g.add(mesh(new THREE.ConeGeometry(1.0, 1.1, 8), mat(0xcfa94f), { y: 1.75 }));
  return g;
}
export function person(r) {           // the farmer, standing by the house
  const g = new THREE.Group();
  const cloth = [0xffffff, 0xf2e6c9, 0x2f6db5, 0xc0392b, 0x2e8b57][Math.floor(r() * 5)];
  g.add(mesh(new THREE.CylinderGeometry(.22, .32, .9, 8), mat(0xffffff), { y: .45 }));        // veshti / dhoti
  g.add(mesh(new THREE.CylinderGeometry(.26, .24, .7, 8), mat(cloth), { y: 1.25 }));          // shirt
  g.add(mesh(new THREE.SphereGeometry(.2, 10, 8), mat(0x8d5a3b), { y: 1.8 }));
  g.add(mesh(new THREE.CylinderGeometry(.22, .22, .12, 10), mat(0xf4f1ea), { y: 1.96 }));    // a towel on the head
  return g;
}

// ---------------------------------------------------------------- homes

export function hut(r) {
  const g = new THREE.Group();
  const tiled = r() < .5;
  const wall = [0xe2c39b, 0xd8b48a, 0xead7b8][Math.floor(r() * 3)];
  if (tiled) {   // a mud-brick house with a terracotta tiled roof and a raised front step (thinnai)
    g.add(mesh(box(5.4, .3, 4.2), mat(0xc9ad86), { y: .15 }));
    g.add(mesh(box(4.6, 2.4, 3.4), mat(wall), { y: 1.5 }));
    const roof = new THREE.CylinderGeometry(0, 3.6, 1.8, 4, 1);
    roof.rotateY(Math.PI / 4); roof.scale(1.15, 1, .85);
    g.add(mesh(roof, mat(0xb5583a), { y: 3.6 }));
    g.add(mesh(box(.1, 1.5, .9), mat(0x5a3d29), { x: 2.32, y: 1.05 }));
    g.add(mesh(box(.08, .6, .7), mat(0x3d5a70), { x: 2.32, y: 1.8, z: 1.2 }));
  } else {       // a round mud hut with a thatched roof
    g.add(mesh(new THREE.CylinderGeometry(2.6, 2.7, .25, 12), mat(0xc9ad86), { y: .12 }));
    g.add(mesh(new THREE.CylinderGeometry(2.1, 2.25, 2.3, 12), mat(wall), { y: 1.4 }));
    g.add(mesh(new THREE.ConeGeometry(3.1, 2.7, 12), mat(0xc9a15a), { y: 3.85 }));
    g.add(mesh(new THREE.TorusGeometry(2.6, .14, 4, 12), mat(0xa9853f), { y: 2.6, rx: Math.PI / 2 }));
    g.add(mesh(box(.2, 1.5, .9), mat(0x5a3d29), { x: 2.12, y: 1 }));
  }
  return g;
}

export function clinic() {
  const g = new THREE.Group();
  g.add(mesh(box(8, .3, 6), mat(0xd7d3cc), { y: .15 }));
  g.add(mesh(box(7, 3.4, 4.6), mat(0xf6f4ef), { y: 1.85 }));
  g.add(mesh(box(7.3, .35, 4.9), mat(0x5a7fb5), { y: 3.7 }));        // blue band, like government buildings
  g.add(mesh(box(7.1, .5, 4.7), mat(0xeeeae2), { y: 4.1 }));
  g.add(mesh(box(1.4, 2, .15), mat(0x4a6d93), { y: 1.2, z: 2.32 }));
  [-2.4, 2.4].forEach(x => g.add(mesh(box(1.1, .9, .1), mat(0x9cc3d9), { x, y: 2.1, z: 2.32 })));
  const sign = new THREE.Group();
  sign.position.set(0, 5.4, 0);
  sign.add(mesh(box(2.1, 2.1, .3), mat(0xffffff)));
  sign.add(mesh(box(1.5, .45, .36), mat(0x2f9a63)));
  sign.add(mesh(box(.45, 1.5, .36), mat(0x2f9a63)));
  g.add(sign);
  g.userData.sign = sign;
  const van = new THREE.Group();                                         // the 1962 ambulance
  van.position.set(5.6, 0, 1.2);
  van.rotation.y = -.25;
  van.add(mesh(box(1.8, 1.5, 3.4), mat(0xffffff), { y: 1.05 }));
  van.add(mesh(box(1.82, .3, 3.42), mat(0xd24848), { y: 1.0 }));
  [[-.85, 1.1], [.85, 1.1], [-.85, -1.1], [.85, -1.1]].forEach(([x, z]) =>
    van.add(mesh(new THREE.CylinderGeometry(.35, .35, .3, 10), mat(0x2b2b2b), { x, y: .35, z, rz: Math.PI / 2 })));
  g.add(van);
  return g;
}

export function pen(w, d) {          // a fence of posts and rails, with a water trough
  const g = new THREE.Group();
  const post = mat(0x8a6a4a);
  const nx = Math.max(3, Math.round(w / 1.2)), nz = Math.max(3, Math.round(d / 1.2));
  for (let i = 0; i <= nx; i++) for (const z of [-d / 2, d / 2]) g.add(mesh(box(.14, 1, .14), post, { x: -w / 2 + i * w / nx, y: .5, z }));
  for (let i = 1; i < nz; i++) for (const x of [-w / 2, w / 2]) g.add(mesh(box(.14, 1, .14), post, { x, y: .5, z: -d / 2 + i * d / nz }));
  for (const z of [-d / 2, d / 2]) g.add(mesh(box(w, .08, .08), post, { y: .78, z }));
  for (const x of [-w / 2, w / 2]) g.add(mesh(box(.08, .08, d), post, { x, y: .78 }));
  g.add(mesh(box(w - .3, .06, d - .3), mat(0xbfa577), { y: .04 }));
  g.add(mesh(box(1.8, .4, .55), mat(0x8f8f8f), { x: w / 2 - 1.3, y: .2, z: d / 2 - .7 }));
  return g;
}

// ---------------------------------------------------------------- animals

function legSet(g, w, d, h, color) {
  const legs = [];
  [[-w, -d], [w, -d], [-w, d], [w, d]].forEach(([x, z]) => {
    const hip = new THREE.Group();
    hip.position.set(x, h, z);
    const leg = mesh(box(.15, h, .15), mat(color));
    leg.position.y = -h / 2;
    hip.add(leg);
    g.add(hip);
    legs.push(hip);
  });
  g.userData.legs = legs;
}
function headGroup(g, x, y) {
  const head = new THREE.Group();
  head.position.set(x, y, 0);
  g.add(head);
  g.userData.head = head;
  return head;
}

export const ANIMALS = {
  cow(r) {
    const g = new THREE.Group();
    const c = [0xf1ece2, 0xe8dcc6, 0xb98a5e, 0xf4f1ea, 0x9a7b5c][Math.floor(r() * 5)];
    legSet(g, .55, .25, .85, 0xd9cfbf);
    g.add(mesh(box(1.6, .85, .8), mat(c), { y: 1.25 }));
    g.add(mesh(box(.3, .55, .55), mat(c), { x: .55, y: 1.7 }));       // the hump of an Indian cow
    const head = headGroup(g, 1.0, 1.55);
    head.add(mesh(box(.55, .5, .45), mat(c), { x: .15 }));
    head.add(mesh(box(.2, .22, .4), mat(0xd9a88f), { x: .45, y: -.08 }));
    [-.2, .2].forEach(z => head.add(mesh(new THREE.ConeGeometry(.06, .45, 4), mat(0x8a7560), { x: .05, y: .38, z, rz: z * -1.2 })));
    g.add(mesh(box(.08, .6, .08), mat(c), { x: -.85, y: 1.05 }));
    g.userData.speed = .7; g.userData.size = 1.8;
    return g;
  },
  buffalo(r) {
    const g = new THREE.Group();
    const c = 0x3d3b40;
    legSet(g, .6, .28, .8, 0x2e2c30);
    g.add(mesh(box(1.8, .95, .95), mat(c), { y: 1.25 }));
    const head = headGroup(g, 1.15, 1.35);
    head.add(mesh(box(.6, .5, .5), mat(c), { x: .15 }));
    [-1, 1].forEach(s => head.add(mesh(new THREE.TorusGeometry(.3, .06, 4, 8, Math.PI), mat(0x8c8478), { x: 0, y: .25, z: s * .3, rx: Math.PI / 2, rz: s * .4 })));
    g.userData.speed = .55; g.userData.size = 2;
    return g;
  },
  goat(r) {
    const g = new THREE.Group();
    const c = [0x8a5a3b, 0xf0ebe3, 0x3b3330, 0xb07c52][Math.floor(r() * 4)];
    legSet(g, .3, .14, .6, 0x5d463a);
    g.add(mesh(box(.95, .5, .42), mat(c), { y: .85 }));
    const head = headGroup(g, .58, 1.08);
    head.add(mesh(box(.34, .3, .26), mat(c), { x: .1 }));
    [-.08, .08].forEach(z => head.add(mesh(new THREE.ConeGeometry(.04, .3, 4), mat(0x5d5248), { x: 0, y: .22, z, rz: .6 })));
    g.userData.speed = 1.0; g.userData.size = 1.1;
    return g;
  },
  sheep(r) {
    const g = new THREE.Group();
    legSet(g, .28, .15, .55, 0x3b3330);
    const wool = mat(0xefeee8);
    [[-.25, 0], [.2, 0], [0, .12], [0, -.12]].forEach(([x, z]) => g.add(mesh(new THREE.IcosahedronGeometry(.37, 0), wool, { x, y: .9, z })));
    const head = headGroup(g, .55, 1.0);
    head.add(mesh(box(.28, .3, .24), mat(0x3b3330), { x: .08 }));
    g.userData.speed = .9; g.userData.size = 1.1;
    return g;
  },
  pig() {
    const g = new THREE.Group();
    const c = 0xe9b3a6;
    legSet(g, .3, .16, .38, c);
    g.add(mesh(box(1, .55, .55), mat(c), { y: .65 }));
    const head = headGroup(g, .6, .7);
    head.add(mesh(box(.3, .4, .4), mat(c), { x: .05 }));
    head.add(mesh(box(.1, .2, .25), mat(0xd69585), { x: .23 }));
    g.userData.speed = .6; g.userData.size = 1.1;
    return g;
  },
  poultry(r) {
    const g = new THREE.Group();
    const c = [0xffffff, 0xb0482e, 0x8a5a3b][Math.floor(r() * 3)];
    g.add(mesh(new THREE.IcosahedronGeometry(.24, 0), mat(c), { y: .34 }));
    const head = headGroup(g, .17, .55);
    head.add(mesh(new THREE.IcosahedronGeometry(.12, 0), mat(c)));
    head.add(mesh(box(.04, .1, .1), mat(0xd23a2e), { y: .11 }));
    head.add(mesh(new THREE.ConeGeometry(.035, .1, 4), mat(0xe0a820), { x: .13, rz: -Math.PI / 2 }));
    g.add(mesh(box(.03, .16, .03), mat(0xe0a820), { y: .08 }));
    g.userData.speed = .8; g.userData.size = .5; g.userData.hops = true;
    return g;
  },
};
ANIMALS.other = ANIMALS.unknown = ANIMALS.goat;

// ---------------------------------------------------------------- markers

export function casePin(color) {
  const g = new THREE.Group();
  const m = new THREE.MeshLambertMaterial({ color, emissive: color, emissiveIntensity: .45 });
  g.add(mesh(new THREE.SphereGeometry(1.1, 16, 12), m, { y: 1.7 }));
  g.add(mesh(new THREE.ConeGeometry(.75, 1.7, 16), m, { y: .35, rx: Math.PI }));
  g.add(mesh(new THREE.SphereGeometry(.45, 12, 8), new THREE.MeshLambertMaterial({ color: 0xffffff, emissive: 0xffffff, emissiveIntensity: .4 }), { y: 1.7, z: .75 }));
  return g;
}
export function groundRing(radius, color, opacity = .6, width = .45) {
  const m = new THREE.Mesh(new THREE.RingGeometry(radius - width, radius, 40),
    new THREE.MeshBasicMaterial({ color, transparent: true, opacity, side: THREE.DoubleSide, depthWrite: false }));
  m.rotation.x = -Math.PI / 2;
  return m;
}

/* ---------------------------------------------------------------- a whole homestead
 * The house, a pen, the farmer, a few palms, and the herd grazing in the field around the house.
 * Returns { group, tick(dt, t) } so the animals can walk about. */
// big: animals drawn larger than life next to the house, so they read from a distance; pace: how much faster than
// life they walk, so the movement is easy to see.
export function homestead(f, { reduced = false, big = 1, pace = 1 } = {}) {
  const r = rng(hash(f.id + "home"));
  const g = new THREE.Group();
  const h = hut(r); h.rotation.y = r() * Math.PI * 2; g.add(h);
  const hs = haystack(); hs.position.set(-5, 0, -3.5); g.add(hs);
  const p = person(r); p.position.set(3.4, 0, -1.5); g.add(p);
  const drum = new THREE.Group();                                   // the water drum the farmer fills the pot from
  drum.add(mesh(new THREE.CylinderGeometry(.55, .5, 1.1, 12), mat(0x3d6f9c), { y: .55 }));
  drum.add(mesh(new THREE.CylinderGeometry(.5, .5, .05, 12), mat(0x5fa8cf), { y: 1.1 }));
  drum.position.set(-9.3, 0, -1.9); g.add(drum);
  const penG = pen(7, 5.5); penG.position.set(-1, 0, 7.5); g.add(penG);
  // what an animal must walk around: the hut, the haystack, the farmer, the trees, and the pen's fence
  const blocks = [{ x: 0, z: 0, r: 4.4 }, { x: -5, z: -3.5, r: 1.7 }, { x: 3.4, z: -1.5, r: 1.2 }, { x: -9.3, z: -1.9, r: .8 }];
  // the farmer's round: from the door, round the back of the hut to the haystack and the drum,
  // up the west side of the pen to the trough. Every leg keeps clear of the hut, the haystack and the fence.
  const ROUTE = [[3.4, -1.5], [4.6, -5.6], [-3, -6.8], [-7.4, -5.8], [-7.6, -3.4], [-7.2, 4], [-5.8, 11.7], [1.2, 11.6]];
  const route = ROUTE.map(([x, z]) => ({ x, z }));
  const nearRoute = (x, z, rad) => route.slice(1).some((b, i) => {
    const a = route[i], dx = b.x - a.x, dz = b.z - a.z, l2 = dx * dx + dz * dz;
    const k = Math.max(0, Math.min(1, ((x - a.x) * dx + (z - a.z) * dz) / l2));
    return Math.hypot(x - a.x - dx * k, z - a.z - dz * k) < 1.2 + rad;
  });
  const PEN = { x0: -4.5 - .6, x1: 2.5 + .6, z0: 4.75 - .6, z1: 10.25 + .6 };
  const inPen = (x, z, m = 0) => x > PEN.x0 - m && x < PEN.x1 + m && z > PEN.z0 - m && z < PEN.z1 + m;
  const free = (x, z, rad) => blocks.every(b => Math.hypot(b.x - x, b.z - z) > b.r + rad) && !inPen(x, z, rad) && !nearRoute(x, z, rad);
  for (let i = 0, n = 4 + Math.floor(r() * 3), tries = 0; i < n && tries < 60; tries++) {
    const a = r() * Math.PI * 2, d = 12 + r() * 7, x = Math.cos(a) * d, z = Math.sin(a) * d;
    if (!free(x, z, 1.8)) continue;
    const tree = r() < .7 ? palm(r) : roundTree(r);
    tree.position.set(x, 0, z);
    g.add(tree);
    blocks.push({ x, z, r: 1.55 });
    i++;
  }

  const hay = mesh(box(.7, .45, .5), mat(0xd9b65e), { x: .4, y: 1.3 }); hay.visible = false; p.add(hay);
  const pot = new THREE.Group();
  pot.add(mesh(new THREE.SphereGeometry(.3, 10, 8), mat(0xb0643a), { y: 0 }));
  pot.add(mesh(new THREE.CylinderGeometry(.14, .18, .18, 10), mat(0xb0643a), { y: .3 }));
  pot.position.set(.38, 1.35, 0); pot.visible = false; p.add(pot);
  const troughHay = mesh(box(1.5, .18, .4), mat(0xd9b65e), { x: 1.2, y: .45, z: 9.55 }); troughHay.visible = false; g.add(troughHay);
  const troughWater = mesh(box(1.6, .05, .45), mat(0x5fa8cf), { x: 1.2, y: .38, z: 9.55 }); troughWater.scale.y = .2; g.add(troughWater);

  // which animals are sick: the case names an animal, or a species
  const open = f.cases.filter(c => c.open);
  const sickBy = new Map();
  open.forEach(c => {
    const k = c.animal_id || c.species || "?";
    if ((RANK[c.urgency] || 0) >= (RANK[sickBy.get(k)] || 0)) sickBy.set(k, c.urgency || "yellow");
  });
  const LIMIT = { poultry: 12, goat: 8, sheep: 8, pig: 5, cow: 6, buffalo: 5 };
  const herd = [];
  f.animals.forEach(a => {
    const n = Math.min(a.count || 1, LIMIT[a.species] || 5);
    const sick = sickBy.get(a.id) || (!a.name && sickBy.get(a.species));
    for (let i = 0; i < n; i++) herd.push({ species: a.species, sick: i === 0 ? sick : null });
  });
  open.forEach(c => { if (!c.animal_id && c.species && !f.animals.some(a => a.species === c.species)) herd.push({ species: c.species, sick: c.urgency || "yellow" }); });

  const walkers = [];
  herd.forEach((an, i) => {
    const m = (ANIMALS[an.species] || ANIMALS.goat)(r);
    m.scale.setScalar(big);
    // poultry stays near the house, the sick ones in the pen, the rest graze in the field
    const small = an.species === "poultry";
    const home = an.sick ? { x: -1, z: 7.5, rad: 2 } : small ? { x: 6.5, z: -5.5, rad: 2.8 } : { x: 0, z: 0, rad: 16, min: 6 };
    const rad = (m.userData.size || 1) * big * .55;
    const spot = () => {
      const ang = r() * Math.PI * 2, d = home.min ? home.min + r() * (home.rad - home.min) : r() * home.rad;
      return [home.x + Math.cos(ang) * d, home.z + Math.sin(ang) * d];
    };
    let [x0, z0] = spot();
    for (let k = 0; k < 80 && !an.sick && !free(x0, z0, rad); k++) [x0, z0] = spot();
    m.position.set(x0, 0, z0);
    m.rotation.y = r() * Math.PI * 2;
    g.add(m);
    if (an.sick) {
      const ring = groundRing(m.userData.size * .9, URGENCY[an.sick] || URGENCY.yellow, .9, .25);
      ring.position.y = .12;
      m.add(ring);
      m.userData.ring = ring;
    }
    walkers.push({ m, home, r, rad, wait: 2 + r() * 6, target: null, phase: r() * 6, sick: !!an.sick });
  });

  // the case pin above the house
  let pin = null;
  const worst = open.slice().sort((a, b) => (RANK[b.urgency] || 0) - (RANK[a.urgency] || 0))[0];
  if (worst) { pin = casePin(URGENCY[worst.urgency] || 0x9aa0ad); pin.position.y = 9; g.add(pin); }
  let zone = null;
  if (open.some(c => c.reportable_disease)) { zone = groundRing(20, 0xd24848, .55, .8); zone.position.y = .2; g.add(zone); }
  const palms = []; g.traverse(o => { if (o.userData.sway) palms.push(o.userData.sway); });

  // the farmer's day: fetch hay from the stack, carry it to the trough; fetch water from the drum, pour it in; rest
  const job = { leg: 0, dir: 1, wait: 2 + r() * 3, carry: "hay", stage: "out" };
  const PICK = 4, TROUGH = route.length - 1;
  function work(dt, t) {
    if (job.wait > 0) {
      job.wait -= dt;
      p.position.y = 0;
      if (job.stage === "pour" && job.carry === "water") { pot.rotation.z = -Math.min(1.1, (2.4 - job.wait) * 1.5); troughWater.scale.y = Math.min(6, troughWater.scale.y + dt * 3); troughWater.position.y = .36 + troughWater.scale.y * .025; }
      if (job.stage === "pour" && job.carry === "hay") p.rotation.z = Math.sin(t * 3) * .08;    // tipping the bundle in
      if (job.stage === "pick") p.rotation.z = .12;                                             // bending to the stack or the drum
      if (job.wait > 0) return;
      p.rotation.z = 0;
      if (job.stage === "pick") { (job.carry === "hay" ? hay : pot).visible = true; job.stage = "out"; job.dir = 1; }
      else if (job.stage === "pour") {
        if (job.carry === "hay") { hay.visible = false; troughHay.visible = true; }
        else { pot.visible = false; pot.rotation.z = 0; }
        job.stage = "back"; job.dir = -1;
      }
    }
    const at = job.leg, next = at + job.dir, goal = route[next];
    if (!goal) return;
    const dx = goal.x - p.position.x, dz = goal.z - p.position.z, d = Math.hypot(dx, dz);
    const want = Math.atan2(-dz, dx);
    let diff = want - p.rotation.y; diff = Math.atan2(Math.sin(diff), Math.cos(diff));
    if (Math.abs(diff) > .05) { p.rotation.y += Math.sign(diff) * Math.min(Math.abs(diff), dt * 4); return; }   // turn, then walk
    p.rotation.y = want;
    const step = Math.min(d, 1.25 * pace * dt);
    p.position.x += dx / d * step; p.position.z += dz / d * step;
    p.position.y = Math.abs(Math.sin(t * 9)) * .06;
    if (d - step > .01) return;
    job.leg = next;
    if (next === PICK && job.stage === "out" && !(hay.visible || pot.visible)) { job.stage = "pick"; job.wait = 1.6; }
    else if (next === TROUGH) { job.stage = "pour"; job.wait = 2.4; }
    else if (next === 0) {                                          // home: rest a little, then the other chore
      job.stage = "out"; job.dir = 1; job.wait = 3 + r() * 3;
      job.carry = job.carry === "hay" ? "water" : "hay";
      if (job.carry === "hay") troughHay.visible = false;           // the animals have eaten it
    }
  }

  const tmp = new THREE.Vector3();
  function tick(dt, t) {
    if (pin) { pin.position.y = 9 + Math.sin(t * 2) * .5; pin.rotation.y = t; if (worst.urgency === "red") pin.scale.setScalar(1 + Math.max(0, Math.sin(t * 5)) * .15); }
    if (zone) { const s = 1 + (t * .5 % 1) * .15; zone.scale.set(s, s, 1); zone.material.opacity = .6 - (t * .5 % 1) * .4; }
    palms.forEach((p, i) => { p.rotation.z = Math.sin(t * .8 + i) * .04; });
    if (reduced) return;
    work(dt, t);
    for (const w of walkers) {
      const m = w.m, legs = m.userData.legs, head = m.userData.head;
      if (m.userData.ring) m.userData.ring.material.opacity = .55 + Math.sin(t * 4) * .35;
      if (w.sick) { if (head) head.rotation.z = -.25; continue; }            // sick animals stand still, head low
      if (!w.target) {
        w.wait -= dt;
        // grazing: head down, now and then up
        if (head) head.rotation.z = -Math.max(0, Math.sin(t * .9 + w.phase)) * .7;
        if (m.userData.hops && head) head.rotation.z = -Math.abs(Math.sin(t * 6 + w.phase)) * .6;   // hens peck
        if (w.wait <= 0) {
          w.wait = 2 + w.r() * 4;                 // if no good spot is found, try again later
          for (let k = 0; k < 10; k++) {
            const a = w.r() * Math.PI * 2, d = w.home.min ? w.home.min + w.r() * (w.home.rad - w.home.min) : w.r() * w.home.rad;
            const x = w.home.x + Math.cos(a) * d, z = w.home.z + Math.sin(a) * d;
            if (Math.hypot(x - m.position.x, z - m.position.z) > 7) continue;      // short walks only
            let ok = true;
            for (let j = 1; j <= 8 && ok; j++) {
              const q = j / 8;
              ok = free(m.position.x + (x - m.position.x) * q, m.position.z + (z - m.position.z) * q, w.rad);
            }
            if (ok) { w.target = new THREE.Vector3(x, 0, z); break; }
          }
        }
        if (legs) legs.forEach(l => { l.rotation.z *= .8; });
        continue;
      }
      tmp.copy(w.target).sub(m.position);
      const dist = tmp.length();
      if (dist < .25) { w.target = null; w.wait = 2 + w.r() * 4; continue; }
      // turn towards the target, then walk
      const want = Math.atan2(-tmp.z, tmp.x);
      let diff = want - m.rotation.y; diff = Math.atan2(Math.sin(diff), Math.cos(diff));
      m.rotation.y += Math.sign(diff) * Math.min(Math.abs(diff), dt * 2.2 * Math.sqrt(pace));
      if (Math.abs(diff) < .08) {             // turn first, then walk straight, so the path stays clear
        m.rotation.y = want;
        const step = Math.min(dist, m.userData.speed * pace * dt);
        m.position.x += Math.cos(m.rotation.y) * step;
        m.position.z -= Math.sin(m.rotation.y) * step;
        const swing = Math.sin(t * 9 * m.userData.speed * Math.sqrt(pace) + w.phase) * .5;
        if (legs) legs.forEach((l, i) => { l.rotation.z = (i === 0 || i === 3 ? swing : -swing); });
        if (m.userData.hops) m.position.y = Math.abs(Math.sin(t * 14 + w.phase)) * .08;
        if (head) head.rotation.z = Math.sin(t * 4) * .05;
      }
    }
  }
  return { group: g, tick, worst };
}
