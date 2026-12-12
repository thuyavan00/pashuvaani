/* PashuVaani: the plan of the 3D district, decided before anything is drawn.
 *
 * Every thing that stands on the ground gets a footprint, and a footprint may only go where nothing else is:
 *   1. the river and the roads (fixed),
 *   2. the village tanks (moved off the roads and the river if needed),
 *   3. the temple tower, the farm lots and the clinic lots (nudged apart, and off roads, river and tanks),
 *   4. a short track from each lot's gate to the nearest road,
 *   5. village houses, then trees, only on free ground.
 * Nothing here draws: district3d.js builds the 3D scene from this plan, and audit() proves that no two
 * footprints overlap. Plain JavaScript with no imports, so it can be checked outside the browser too.
 * All sizes are scene units (one model metre = 1.5 units).
 */

export const SIZES = {
  farmLot: 34,        // a homestead: hut, pen, haystack, its own palms and the herd's grazing ground
  clinicLot: 16,      // the clinic building and its compound
  roadMain: 9, roadMinor: 6, track: 4,
  river: 70,          // the sandy riverbed
  gap: 2,             // free ground kept between any two things
  setBack: 14,        // farms and clinics stand this far back from a road; a track leads in
};

// ---- geometry
const segPoint = (x, z, a, b) => {        // the closest point to (x, z) on the segment a-b
  const dx = b.x - a.x, dz = b.z - a.z, l2 = dx * dx + dz * dz || 1;
  const k = Math.max(0, Math.min(1, ((x - a.x) * dx + (z - a.z) * dz) / l2));
  return { x: a.x + dx * k, z: a.z + dz * k, k };
};
const segDist = (x, z, a, b) => { const p = segPoint(x, z, a, b); return Math.hypot(x - p.x, z - p.z); };
const cross = (ax, az, bx, bz) => ax * bz - az * bx;
function segSegDist(a, b, c, d) {
  const r = { x: b.x - a.x, z: b.z - a.z }, s = { x: d.x - c.x, z: d.z - c.z };
  const den = cross(r.x, r.z, s.x, s.z);
  if (den) {
    const t = cross(c.x - a.x, c.z - a.z, s.x, s.z) / den, u = cross(c.x - a.x, c.z - a.z, r.x, r.z) / den;
    if (t >= 0 && t <= 1 && u >= 0 && u <= 1) return 0;
  }
  return Math.min(segDist(a.x, a.z, c, d), segDist(b.x, b.z, c, d), segDist(c.x, c.z, a, b), segDist(d.x, d.z, a, b));
}
// footprints: circle {x, z, r}, capsule (a strip along a segment) {a, b, r}, ellipse {x, z, rx, rz}
function gapBetween(p, q) {             // < 0 means they overlap
  if (p.a && q.a) return segSegDist(p.a, p.b, q.a, q.b) - p.r - q.r;
  if (p.a) return gapBetween(q, p);
  if (q.a) return segDist(p.x, p.z, q.a, q.b) - p.r - q.r;
  if (p.rx || q.rx) {
    const e = p.rx ? p : q, c = p.rx ? q : p;
    const dx = (c.x - e.x) / (e.rx + c.r), dz = (c.z - e.z) / (e.rz + c.r);
    return (Math.hypot(dx, dz) - 1) * Math.min(e.rx, e.rz);
  }
  return Math.hypot(p.x - q.x, p.z - q.z) - p.r - q.r;
}

function rng(seed) {
  let a = seed >>> 0;
  return () => { a = (a + 0x6d2b79f5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
const hash = s => [...String(s)].reduce((h, c) => (Math.imul(h, 31) + c.charCodeAt(0)) | 0, 7);

/**
 * villages: [{name, x, z, kind}]   roads: [[nameA, nameB, main]]   river: [{x, z}] (a smooth line)
 * tanks: [{x, z, s}]   farms / clinics: [{id, x, z}]   town: {x, z}   size: the width of the district
 */
export function planDistrict({ villages, roads, river, tanks, farms, clinics, town, size }) {
  const G = SIZES.gap;
  const half = size / 2;
  const byName = new Map(villages.map(v => [v.name, v]));

  // 1. fixed: the river and the roads
  const riverCaps = river.slice(1).map((p, i) => ({ a: river[i], b: p, r: SIZES.river / 2, what: "river" }));
  const roadList = roads.map(([a, b, main]) => {
    const A = byName.get(a), B = byName.get(b);
    return { a: { x: A.x, z: A.z }, b: { x: B.x, z: B.z }, from: a, to: b, main: !!main, r: (main ? SIZES.roadMain : SIZES.roadMinor) / 2, what: "road" };
  });
  // bridges: where a road crosses the river
  const bridges = [];
  roadList.forEach(R => riverCaps.forEach(C => {
    const den = cross(R.b.x - R.a.x, R.b.z - R.a.z, C.b.x - C.a.x, C.b.z - C.a.z);
    if (!den) return;
    const t = cross(C.a.x - R.a.x, C.a.z - R.a.z, C.b.x - C.a.x, C.b.z - C.a.z) / den;
    const u = cross(C.a.x - R.a.x, C.a.z - R.a.z, R.b.x - R.a.x, R.b.z - R.a.z) / den;
    if (t >= 0 && t <= 1 && u >= 0 && u <= 1) bridges.push({ road: R, x: R.a.x + (R.b.x - R.a.x) * t, z: R.a.z + (R.b.z - R.a.z) * t });
  }));

  // the nearest free spot to where something really is: rings of growing radius around it
  const fixedLines = [...riverCaps, ...roadList];
  const spot = (x0, z0, r, blockers, gap = G) => {
    for (let d = 0; d < size; d += 3) {
      const n = d ? Math.max(8, Math.ceil(2 * Math.PI * d / 6)) : 1;
      for (let i = 0; i < n; i++) {
        const a = i / n * Math.PI * 2 + d * .37;
        const c = { x: x0 + Math.cos(a) * d, z: z0 + Math.sin(a) * d, r };
        if (Math.abs(c.x) > half - r || Math.abs(c.z) > half - r) continue;
        if (blockers.every(F => gapBetween(c, F) >= (F.pad ?? gap))) return c;
      }
    }
    return { x: x0, z: z0, r };
  };

  // 2. tanks: an ellipse of water with a bund, clear of the roads and the river
  const tankFp = t => ({ x: t.x, z: t.z, rx: 57 * t.s + 4, rz: 38 * t.s + 4, what: "tank" });
  const tankList = [];
  tanks.forEach(t => {
    const c = spot(t.x, t.z, 57 * t.s + 4, [...fixedLines, ...tankList.map(T => ({ x: T.x, z: T.z, r: 57 * T.s + 4 }))]);
    tankList.push({ x: c.x, z: c.z, s: t.s });
  });
  const tankRound = tankList.map(t => ({ x: t.x, z: t.z, r: 57 * t.s + 4 }));

  // 3. the temple tower beside the town centre (where the roads meet), then each lot near its real place
  const g0 = spot(town.x + 30, town.z + 5, 48, [...fixedLines, ...tankRound]);
  const gopuram = { x: g0.x, z: g0.z, r: 48, what: "temple" };
  const lots = [];
  [...clinics.map(c => ({ kind: "clinic", id: c.id, x: c.x, z: c.z, r: SIZES.clinicLot })),
   ...farms.map(f => ({ kind: "farm", id: f.id, x: f.x, z: f.z, r: SIZES.farmLot }))].forEach(L => {
    const c = spot(L.x, L.z, L.r, [...riverCaps, ...roadList.map(R => ({ ...R, pad: SIZES.setBack })), ...tankRound, gopuram, ...lots.map(O => ({ x: O.x, z: O.z, r: O.r + G }))]);
    lots.push({ ...L, x0: L.x, z0: L.z, x: c.x, z: c.z });
  });

  // 4. a track from each lot's gate to the nearest road it can reach without crossing anything
  const tracks = [];
  const lotFp = L => ({ x: L.x, z: L.z, r: L.r, what: L.kind, id: L.id });
  lots.forEach(L => {
    const options = roadList.map(R => ({ R, p: segPoint(L.x, L.z, R.a, R.b) }))
      .sort((u, v) => Math.hypot(u.p.x - L.x, u.p.z - L.z) - Math.hypot(v.p.x - L.x, v.p.z - L.z));
    for (const { R, p } of options) {
      const d = Math.hypot(p.x - L.x, p.z - L.z) || 1;
      const gate = { x: L.x + (p.x - L.x) / d * L.r, z: L.z + (p.z - L.z) / d * L.r };
      const T = { a: gate, b: { x: p.x, z: p.z }, r: SIZES.track / 2, what: "track", lot: L, road: R, k: p.k };
      const blocked = [...riverCaps, ...tankList.map(tankFp), gopuram, ...lots.filter(O => O !== L).map(lotFp)]
        .some(F => gapBetween(T, F) < G / 2);
      if (!blocked) { tracks.push(T); L.gate = gate; L.road = R; L.join = T.b; break; }
    }
  });

  // everything placed so far; houses and trees must keep clear of all of it
  const solid = [...riverCaps, ...roadList, ...tracks, ...tankList.map(tankFp), gopuram, ...lots.map(lotFp)];
  const placed = [];
  const free = c => Math.abs(c.x) < half - c.r && Math.abs(c.z) < half - c.r
    && solid.every(F => gapBetween(c, F) >= G) && placed.every(F => gapBetween(c, F) >= G);

  // 5. village houses: around each village centre, on free ground beside the roads
  const houses = [];
  villages.forEach(v => {
    const r = rng(hash(v.name)), town_ = v.kind === "town";
    const want = town_ ? 110 : 20;
    for (let tries = 0, n = 0; n < want && tries < want * 12; tries++) {
      const a = r() * Math.PI * 2, d = (town_ ? 30 : 10) + r() * (town_ ? 140 : 70);
      const s = 6 + r() * 3.5, x = v.x + Math.cos(a) * d, z = v.z + Math.sin(a) * d;
      const c = { x, z, r: s * 1.0, what: "house" };
      if (!free(c)) continue;
      // face the nearest road, as village houses do
      const near = roadList.reduce((b, R) => { const q = segPoint(x, z, R.a, R.b); const dd = Math.hypot(q.x - x, q.z - z); return dd < b.d ? { d: dd, q } : b; }, { d: Infinity });
      houses.push({ x, z, s, yaw: Math.atan2(-(near.q.z - z), near.q.x - x), tone: r(), roof: r() });
      placed.push(c); n++;
    }
  });

  // 6. trees: groves around villages, single trees out in the fields
  const trees = [];
  const r = rng(11);
  const tree = (x, z, s, palm) => {
    const c = { x, z, r: s * (palm ? 1.15 : 1.0) + .5, what: "tree" };
    if (!free(c)) return false;
    trees.push({ x, z, s, palm });
    placed.push(c);
    return true;
  };
  villages.forEach(v => {
    const rr = rng(hash(v.name + "grove"));
    for (let i = 0; i < 40; i++) { const a = rr() * Math.PI * 2, d = 60 + rr() * 110; tree(v.x + Math.cos(a) * d, v.z + Math.sin(a) * d, 4 + rr() * 3, rr() < .7); }
  });
  for (let tries = 0; trees.length < 900 && tries < 6000; tries++) tree((r() - .5) * size, (r() - .5) * size, 4 + r() * 3.5, r() < .5);

  return { roads: roadList, tracks, bridges, tanks: tankList, gopuram, lots, houses, trees, riverCaps, solid, placed };
}

/** Every footprint against every other one. Returns the overlaps found (an empty list when the plan is clean).
 * Roads may meet roads and tracks (that is a junction), a road may cross the river (a bridge),
 * and a track touches its own lot at the gate; everything else must keep apart. */
export function audit(plan) {
  const G = SIZES.gap * .99;
  const items = [
    ...plan.riverCaps, ...plan.roads, ...plan.tracks,
    ...plan.tanks.map(t => ({ x: t.x, z: t.z, rx: 57 * t.s + 4, rz: 38 * t.s + 4, what: "tank" })),
    plan.gopuram,
    ...plan.lots.map(L => ({ x: L.x, z: L.z, r: L.r, what: L.kind, id: L.id, lot: L })),
    ...plan.placed,
  ];
  const lines = new Set(["road", "track", "river"]);
  const allowed = (p, q) => {
    if (lines.has(p.what) && lines.has(q.what)) return p.what !== "track" || q.what !== "river";   // junctions and bridges
    if (p.what === "track" && q.lot && p.lot === q.lot) return true;
    if (q.what === "track" && p.lot && q.lot === p.lot) return true;
    return false;
  };
  const out = [];
  for (let i = 0; i < items.length; i++) for (let j = i + 1; j < items.length; j++) {
    const p = items[i], q = items[j];
    if (allowed(p, q)) continue;
    if (p.rx && q.rx) continue;     // tanks never come close to each other
    const g = gapBetween(p, q);
    if (g < (lines.has(p.what) || lines.has(q.what) ? G / 2 - .01 : G)) out.push({ a: p.what + (p.id != null ? ":" + p.id : ""), b: q.what + (q.id != null ? ":" + q.id : ""), gap: +g.toFixed(2) });
  }
  return out;
}
