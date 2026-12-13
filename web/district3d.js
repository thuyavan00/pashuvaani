/* PashuVaani: the district official's 3D view of their district (Kanchipuram).
 *
 * The whole district as a model: fields, the Palar river, village tanks, roads and villages, the temple town.
 * Every farm that shared a location sits where it is; flying close turns it into a homestead with its herd
 * grazing and walking, sick animals in the pen. A quiet blue line along the roads links each clinic to the farms
 * its doctor attends, and outbreak zones (10 km) glow red where the cases are.
 *
 * Where everything stands is decided first by layout3d.js, so no two things ever overlap; this file only draws that plan.
 * Nothing comes from a map service: the scenery is drawn here from a few village positions.
 * One scene unit is 25 m on the ground, so the district (about 50 km) is about 2000 units across.
 * The 3D models are drawn bigger than life (one model metre is 1.5 units) so they can be seen.
 */
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { CSS2DRenderer, CSS2DObject } from "three/addons/renderers/CSS2DRenderer.js";
import { URGENCY, RANK, rng, hash, mat, mesh, hut, clinic, person, homestead } from "/static/models3d.js?v=81";
import { makeTextures } from "/static/textures3d.js?v=81";
import { planDistrict, audit, SIZES } from "/static/layout3d.js?v=81";

const M = 1 / 25;              // scene units per metre on the ground
const MODEL = 1.5;             // scene units per model metre
const MAX_ZOOM_OUT = 700;     // the farthest the camera goes: a part of the district, never the whole board
const NEAR = 520;              // closer than this, a farm is drawn as a full homestead with its animals

// Villages and towns of the district, for the roads and the scenery (approximate positions).
const VILLAGES = [
  ["Kanchipuram", 12.834, 79.703, "town"], ["Walajabad", 12.790, 79.823], ["Uthiramerur", 12.614, 79.756],
  ["Sriperumbudur", 12.967, 79.946], ["Sunguvarchatram", 12.938, 79.857], ["Damal", 12.876, 79.592],
  ["Ayyampettai", 12.801, 79.652], ["Magaral", 12.736, 79.678], ["Salavakkam", 12.541, 79.829],
  ["Oragadam", 12.836, 79.951], ["Padappai", 12.881, 80.021], ["Avalur", 12.815, 79.803],
  ["Thimmarajampettai", 12.772, 79.852], ["Manampathy", 12.641, 79.734], ["Thirupulivanam", 12.596, 79.788],
  ["Mambakkam", 12.986, 79.918], ["Irungattukottai", 12.984, 79.976], ["Kalavai", 12.700, 79.800],
];
const ROADS = [
  ["Kanchipuram", "Walajabad", 1], ["Kanchipuram", "Ayyampettai", 1], ["Ayyampettai", "Damal"], ["Kanchipuram", "Magaral"],
  ["Magaral", "Uthiramerur"], ["Kanchipuram", "Sunguvarchatram", 1], ["Sunguvarchatram", "Sriperumbudur", 1],
  ["Sriperumbudur", "Mambakkam"], ["Sriperumbudur", "Irungattukottai", 1], ["Walajabad", "Oragadam", 1],
  ["Oragadam", "Padappai", 1], ["Oragadam", "Sriperumbudur"], ["Walajabad", "Avalur"], ["Walajabad", "Thimmarajampettai"],
  ["Walajabad", "Kalavai"], ["Kalavai", "Uthiramerur", 1], ["Uthiramerur", "Manampathy"], ["Uthiramerur", "Thirupulivanam"],
  ["Uthiramerur", "Salavakkam"], ["Avalur", "Sunguvarchatram"],
];
// The Palar, a wide sandy river with a thin stream, crossing the district from west to east.
const PALAR = [[12.905, 79.48], [12.865, 79.58], [12.828, 79.66], [12.806, 79.74], [12.783, 79.80], [12.768, 79.87],
  [12.735, 79.94], [12.690, 80.02], [12.640, 80.10]];
const TANKS = [[12.845, 79.735, 1.3], [12.628, 79.775, 1.6], [12.955, 79.905, 1.2], [12.805, 79.62, 1], [12.70, 79.74, .9], [12.90, 79.99, 1.1]];

export async function mountDistrict(container, data, opts = {}) {
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const esc = opts.esc || (s => s);
  const L = opts.labels || {};

  // ---- where things are
  const pts = [...data.farmers, ...data.doctors.filter(d => d.lat != null)].concat(VILLAGES.map(([, lat, lon]) => ({ lat, lon })));
  const lat0 = (Math.min(...pts.map(p => p.lat)) + Math.max(...pts.map(p => p.lat))) / 2;
  const lon0 = (Math.min(...pts.map(p => p.lon)) + Math.max(...pts.map(p => p.lon))) / 2;
  const kx = 111320 * Math.cos(lat0 * Math.PI / 180) * M, kz = 110540 * M;
  const at = (lat, lon) => new THREE.Vector3((lon - lon0) * kx, 0, -(lat - lat0) * kz);

  // ---- renderer, camera, controls
  const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  container.appendChild(renderer.domElement);
  const TX = makeTextures();
  const labels = new CSS2DRenderer();
  labels.domElement.className = "d3-labels";
  container.appendChild(labels.domElement);

  const scene = new THREE.Scene();
  const SKY = 0xcfe0ee;
  scene.background = new THREE.Color(SKY);
  scene.fog = new THREE.Fog(SKY, 800, 1900);    // far land melts into haze: no edge, no flat board
  scene.add(new THREE.HemisphereLight(0xf4f7ff, 0x6b7a4a, 1.25));
  const sun = new THREE.DirectionalLight(0xfff1d6, 1.6);
  sun.position.set(-600, 1200, 500);
  // shadows only close up, from a small box around what the camera looks at
  const SUN_OFF = new THREE.Vector3(-260, 520, 220);
  sun.shadow.mapSize.set(1024, 1024);
  sun.shadow.camera.left = sun.shadow.camera.bottom = -160;
  sun.shadow.camera.right = sun.shadow.camera.top = 160;
  sun.shadow.camera.near = 50; sun.shadow.camera.far = 1400;
  sun.shadow.bias = -.0008; sun.shadow.radius = 4;
  scene.add(sun, sun.target);

  const camera = new THREE.PerspectiveCamera(42, 1, 2, 9000);
  const controls = new OrbitControls(camera, labels.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = .08;
  controls.maxPolarAngle = 1.25;
  controls.minPolarAngle = .45;            // always a tilted view of the land, never straight down on a flat map
  controls.minDistance = 30;
  controls.maxDistance = MAX_ZOOM_OUT;
  controls.screenSpacePanning = false;
  controls.zoomToCursor = true;

  // ---- heights of the ground layers, so nothing flickers through anything else
  const H = { field: .4, river: .9, water: 1.0, track: 1.15, road: 1.2, yard: 1.2, zone: 1.6, route: 1.5 };

  // ---- the river line (needed by the plan)
  const smooth = (p, k = 6) => new THREE.CatmullRomCurve3(p).getPoints(p.length * k);
  const palar = smooth(PALAR.map(([la, lo]) => at(la, lo)));
  const town = at(VILLAGES[0][1], VILLAGES[0][2]);
  const SIZE = 3400, CELL = 58;

  // ---- the plan: where every lot, road, track, house and tree goes, with no two things on top of each other
  const plan = planDistrict({
    villages: VILLAGES.map(([name, la, lo, kind]) => { const p = at(la, lo); return { name, kind, x: p.x, z: p.z }; }),
    roads: ROADS,
    river: palar.map(p => ({ x: p.x, z: p.z })),
    tanks: TANKS.map(([la, lo, s]) => { const p = at(la, lo); return { x: p.x, z: p.z, s }; }),
    farms: data.farmers.map(f => { const p = at(f.lat, f.lon); return { id: f.id, x: p.x, z: p.z }; }),
    clinics: data.doctors.filter(d => d.lat != null).map(d => { const p = at(d.lat, d.lon); return { id: d.id, x: p.x, z: p.z }; }),
    town: { x: town.x, z: town.z }, size: SIZE,
  });
  const lotOf = (kind, id) => plan.lots.find(L => L.kind === kind && L.id === id);

  // ---- the ground: a patchwork of fields
  TX.grass.repeat.set(330, 330);
  const ground = mesh(new THREE.PlaneGeometry(30000, 30000), new THREE.MeshLambertMaterial({ color: 0xd4dcc0, map: TX.grass }), { rx: -Math.PI / 2, y: -.5 });
  ground.receiveShadow = true;
  scene.add(ground);
  const r = rng(7);
  // neighbouring fields share a crop, so the land reads as patches: young paddy, ripe paddy, sugarcane, dry land
  const CROPS = [[0x93c460, 0x9ccb68, 0x8bbd59], [0x7fb352, 0x86b958, 0x78ab4c], [0xb9c46a, 0xc2ca72, 0xb1bd63], [0xcdb98a, 0xd4c193, 0xc5b080]];
  const crop = (x, z) => {
    const v = Math.sin(x * .0031 + 1.3) * Math.cos(z * .0027 - .4) + Math.sin((x + z) * .0019) * .6 + Math.sin(x * .011 - z * .009) * .25;
    return v > .55 ? 3 : v > .05 ? 0 : v > -.6 ? 1 : 2;
  };
  // the fields reach well past the district, so the land never ends inside the view (the haze swallows the rest)
  const FIELDS = SIZE + 2600;
  const n = Math.ceil(FIELDS / CELL);
  const fields = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshLambertMaterial({ map: TX.fieldRows }), n * n);
  fields.receiveShadow = true;
  const dummy = new THREE.Object3D(), col = new THREE.Color();
  let fi = 0;
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
    const x = -FIELDS / 2 + (i + .5) * CELL, z = -FIELDS / 2 + (j + .5) * CELL;
    if (Math.hypot(x - town.x, z - town.z) < 200) continue;           // the town itself
    const w = CELL * (.9 + r() * .07), d = CELL * (.9 + r() * .07);
    dummy.position.set(x, H.field - .3, z);                             // a flat slab, its top at the field level
    dummy.rotation.set(0, 0, 0);
    dummy.scale.set(w, .6, d);
    dummy.updateMatrix();
    fields.setMatrixAt(fi, dummy.matrix);
    const shades = CROPS[crop(x, z)];
    fields.setColorAt(fi, col.setHex(shades[Math.floor(r() * shades.length)]));
    fi++;
  }
  fields.count = fi;
  scene.add(fields);
  // the town: a paved ground around the temple, under the town's houses
  scene.add(mesh(new THREE.CylinderGeometry(200, 200, .6, 48), mat(0xd9cdb5), { x: town.x, z: town.z, y: H.field - .25 }));

  // ---- the river, the tanks
  const ribbon = (path, width, color, y, map) => {
    const pos = [], idx = [], uv = [];
    let run = 0;
    path.forEach((p, i) => {
      if (i) run += p.distanceTo(path[i - 1]);
      uv.push(run / width, 0, run / width, 1);
      const a = path[Math.max(0, i - 1)], b = path[Math.min(path.length - 1, i + 1)];
      const dx = b.x - a.x, dz = b.z - a.z, len = Math.hypot(dx, dz) || 1;
      const nx = -dz / len * width / 2, nz = dx / len * width / 2;
      pos.push(p.x + nx, y, p.z + nz, p.x - nx, y, p.z - nz);
      if (i) idx.push(2 * i - 2, 2 * i - 1, 2 * i, 2 * i - 1, 2 * i + 1, 2 * i);
    });
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    g.setIndex(idx);
    g.computeVertexNormals();
    const m = new THREE.Mesh(g, new THREE.MeshLambertMaterial({ color, map, side: THREE.DoubleSide }));
    m.receiveShadow = true;
    return m;
  };
  TX.sand.repeat.set(1, 1); TX.water.repeat.set(1, 1);
  scene.add(ribbon(palar, SIZES.river, 0xffffff, H.river, TX.sand));
  scene.add(ribbon(palar, 16, 0xffffff, H.water, TX.water));
  plan.tanks.forEach(({ x, z, s }) => {
    const t = mesh(new THREE.CircleGeometry(38 * s, 32), new THREE.MeshLambertMaterial({ color: 0xe8f2f8, map: TX.water }), { x, y: H.water, z, rx: -Math.PI / 2 });
    t.scale.set(1.5, 1, 1);
    scene.add(t);
    const bund = mesh(new THREE.TorusGeometry(38 * s, 2.5, 4, 40), mat(0xb59f6c), { x, y: H.water - .3, z, rx: Math.PI / 2 });
    bund.scale.set(1.5, 1, 1);
    scene.add(bund);
  });

  // ---- roads, tracks and bridges, exactly as planned
  const roadMat = [new THREE.MeshLambertMaterial({ map: TX.road }), new THREE.MeshLambertMaterial({ map: TX.tar })];
  const strip = (a, b, w, material, top) => {
    const len = Math.hypot(b.x - a.x, b.z - a.z);
    const geo = new THREE.BoxGeometry(len, .5, w), uvs = geo.attributes.uv;
    for (let k = 0; k < uvs.count; k++) uvs.setX(k, uvs.getX(k) * len / (w * 2.5));
    const m = mesh(geo, material, { x: (a.x + b.x) / 2, y: top - .25, z: (a.z + b.z) / 2 });
    m.rotation.y = -Math.atan2(b.z - a.z, b.x - a.x);
    m.receiveShadow = true;
    scene.add(m);
  };
  plan.roads.forEach(R => strip(R.a, R.b, R.r * 2, roadMat[R.main ? 1 : 0], H.road));
  plan.tracks.forEach(T => strip(T.a, T.b, T.r * 2, roadMat[0], H.track));
  const railMat = mat(0xd8d2c4);
  plan.bridges.forEach(B => {        // low walls on both sides of the road where it crosses the riverbed
    const dx = B.road.b.x - B.road.a.x, dz = B.road.b.z - B.road.a.z, len = Math.hypot(dx, dz);
    const ux = dx / len, uz = dz / len, side = B.road.r + .6, span = SIZES.river + 6;
    [-1, 1].forEach(sg => {
      const m = mesh(new THREE.BoxGeometry(span, 1.4, .8), railMat, { x: B.x - uz * side * sg, y: H.road + .7, z: B.z + ux * side * sg });
      m.rotation.y = -Math.atan2(dz, dx);
      m.castShadow = true;
      scene.add(m);
    });
  });

  // ---- the road network, for the doctors' lines: villages, the points where tracks join, and the lots' gates
  const node = new Map(VILLAGES.map(([name, la, lo, kind]) => [name, { name, p: at(la, lo), kind, edges: [] }]));
  const linkNodes = (a, b) => { a.edges.push(b); b.edges.push(a); };
  plan.roads.forEach(R => linkNodes(node.get(R.from), node.get(R.to)));
  const gateNode = L => {
    const join = { name: `join:${L.kind}:${L.id}`, p: new THREE.Vector3(L.join.x, 0, L.join.z), edges: [] };
    linkNodes(join, node.get(L.road.from)); linkNodes(join, node.get(L.road.to));
    const gate = { name: `gate:${L.kind}:${L.id}`, p: new THREE.Vector3(L.gate.x, 0, L.gate.z), edges: [] };
    linkNodes(gate, join);
    return gate;
  };

  // ---- village houses (instanced), facing their road
  const walls = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshLambertMaterial({ map: TX.plaster }), plan.houses.length);
  const roofGeo = new THREE.ConeGeometry(.78, .6, 4); roofGeo.rotateY(Math.PI / 4);
  const roofs = new THREE.InstancedMesh(roofGeo, new THREE.MeshLambertMaterial({ flatShading: true, map: TX.tiles }), plan.houses.length);
  plan.houses.forEach((h, i) => {
    const s = h.s;
    dummy.position.set(h.x, s * .35, h.z);
    dummy.rotation.set(0, h.yaw, 0);
    dummy.scale.set(s * .8, s * .7, s);
    dummy.updateMatrix();
    walls.setMatrixAt(i, dummy.matrix);
    walls.setColorAt(i, col.setHex([0xf1e6cf, 0xe8d3b0, 0xf6f1e6, 0xe9c9a6, 0xd9e4ea][Math.floor(h.tone * 5)]));
    dummy.position.y = s * .7 + s * .2;
    dummy.scale.set(s * .95, s * .9, s * 1.1);       // the roof overhangs a little but stays inside the house's plot
    dummy.updateMatrix();
    roofs.setMatrixAt(i, dummy.matrix);
    roofs.setColorAt(i, col.setHex([0xb5583a, 0xa94f33, 0xc9a15a, 0x9a6a4a][Math.floor(h.roof * 4)]));
  });
  walls.castShadow = roofs.castShadow = walls.receiveShadow = true;
  scene.add(walls, roofs);

  // ---- trees, each on its own free spot
  const trunks = new THREE.InstancedMesh(new THREE.CylinderGeometry(.18, .26, 1, 5), mat(0x7a5a3c), plan.trees.length);
  const crowns = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 0), new THREE.MeshLambertMaterial({ flatShading: true, map: TX.leaves }), plan.trees.length);
  plan.trees.forEach((t, i) => {
    const s = t.s, h = s * (t.palm ? 2.4 : 1.4);
    dummy.position.set(t.x, h / 2, t.z); dummy.rotation.set(0, 0, 0); dummy.scale.set(s * .9, h, s * .9); dummy.updateMatrix();
    trunks.setMatrixAt(i, dummy.matrix);
    dummy.position.set(t.x, h + s * .2, t.z); dummy.scale.set(s * (t.palm ? 1.1 : .95), s * (t.palm ? .5 : .85), s * (t.palm ? 1.1 : .95)); dummy.updateMatrix();
    crowns.setMatrixAt(i, dummy.matrix);
    crowns.setColorAt(i, col.setHex(t.palm ? [0x4f8a3c, 0x5c9645][i % 2] : [0x5f9a48, 0x4e8a3e, 0x6aa653][i % 3]));
  });
  trunks.castShadow = crowns.castShadow = true;
  scene.add(trunks, crowns);

  // ---- the temple tower (gopuram) of the temple town, on its planned plot
  const gopuram = new THREE.Group();
  for (let i = 0; i < 7; i++) {
    const w = 40 - i * 4.6, d = 24 - i * 2.4;
    gopuram.add(mesh(new THREE.BoxGeometry(w, 9, d), mat(i % 2 ? 0xe9d6a8 : 0xd9bf86), { y: 4.5 + i * 9, z: -25 }));
  }
  gopuram.add(mesh(new THREE.CylinderGeometry(4, 4, 12, 8, 1, false, 0, Math.PI), mat(0xc79a4a), { y: 69, z: -25, rz: Math.PI / 2 }));
  gopuram.add(mesh(new THREE.BoxGeometry(56, 6, 56), mat(0xcdb98c), { y: 3, z: 9 }));
  gopuram.position.set(plan.gopuram.x, 0, plan.gopuram.z);
  scene.add(gopuram);

  // ---- labels
  const tags = [];
  const label = (html, cls, pos, { min = 0, max = Infinity, click } = {}) => {
    const el = document.createElement(click ? "button" : "div");
    if (click) { el.type = "button"; el.addEventListener("click", e => { e.stopPropagation(); click(); }); el.addEventListener("pointerdown", e => e.stopPropagation()); }
    el.className = cls;
    el.innerHTML = html;
    const o = new CSS2DObject(el);
    o.position.copy(pos);
    scene.add(o);
    tags.push({ o, el, min, max });
    return { o, el };
  };
  VILLAGES.forEach(([name, , , kind]) => {
    const p = node.get(name).p;
    label(esc(name), kind === "town" ? "d3-place town" : "d3-place", new THREE.Vector3(p.x, kind === "town" ? 95 : 30, p.z), { max: kind === "town" ? Infinity : 1900 });
  });

  // ---- outbreak zones (10 km)
  const zones = {};
  data.alerts.forEach(a => {
    const p = at(a.center_lat, a.center_lon), R = 10000 * M;
    const g = new THREE.Group();
    g.position.copy(p);
    const red = 0xd24848;
    g.add(mesh(new THREE.CircleGeometry(R, 72), new THREE.MeshBasicMaterial({ color: red, transparent: true, opacity: .13, depthWrite: false }), { y: H.zone, rx: -Math.PI / 2 }));
    g.add(mesh(new THREE.RingGeometry(R - 5, R, 96), new THREE.MeshBasicMaterial({ color: red, transparent: true, opacity: .85, side: THREE.DoubleSide, depthWrite: false }), { y: H.zone + .1, rx: -Math.PI / 2 }));
    g.add(mesh(new THREE.CylinderGeometry(R, R, 40, 72, 1, true), new THREE.MeshBasicMaterial({ color: red, transparent: true, opacity: .07, side: THREE.DoubleSide, depthWrite: false }), { y: 20 }));
    const pulse = mesh(new THREE.RingGeometry(R * .96, R, 96), new THREE.MeshBasicMaterial({ color: red, transparent: true, opacity: .6, side: THREE.DoubleSide, depthWrite: false }), { y: H.zone + .2, rx: -Math.PI / 2 });
    g.add(pulse);
    scene.add(g);
    zones[a.id] = { a, p, R, pulse };
    label(`<b>⚠ ${esc(a.disease_name)}</b><span>${esc(L.zone ? L.zone(a.case_ids.length) : `${a.case_ids.length} cases · 10 km`)}</span>`, "d3-zone",
      new THREE.Vector3(p.x, 30, p.z - R), { click: () => focusAlert(a.id) });
  });

  // ---- doctors: the clinic, and a line along the roads to the farms they attend
  const docs = {};
  const compoundMat = new THREE.MeshLambertMaterial({ color: 0xe4ddcf, map: TX.yard });
  data.doctors.filter(d => d.lat != null).forEach(d => {
    const L = lotOf("clinic", d.id), p = new THREE.Vector3(L.x, 0, L.z);
    scene.add(mesh(new THREE.CylinderGeometry(L.r, L.r, .8, 32), compoundMat, { x: p.x, y: H.yard - .4, z: p.z }));
    const c = clinic(); c.scale.setScalar(MODEL); c.position.set(p.x, H.yard, p.z); c.userData.doc = d.id;
    c.rotation.y = Math.atan2(L.gate.x - p.x, L.gate.z - p.z);        // the door faces the gate
    c.children.filter(o => o.children.length === 6).forEach(v => { v.parent.remove(v); });   // no ambulance: farmers bring the animals
    scene.add(c);
    const s = gateNode(L);
    const tag = label(`<span class="ic">🩺</span><b>${esc(d.doctor_name || d.name)}</b>`, "d3-doc", new THREE.Vector3(p.x, 24, p.z), { click: () => opts.onSelect?.({ kind: "doctor", id: d.id }) });
    docs[d.id] = { d, p, node: s, clinic: c, tag };
  });

  // ---- farms: a small token far away, the full homestead with its animals close up
  const farms = {};
  const yardMat = new THREE.MeshLambertMaterial({ color: 0xffffff, map: TX.yard });
  const pinGeo = new THREE.SphereGeometry(1, 14, 10), coneGeo = new THREE.ConeGeometry(.62, 1.5, 14);
  data.farmers.forEach(f => {
    const L = lotOf("farm", f.id), p = new THREE.Vector3(L.x, 0, L.z);
    const open = f.cases.filter(c => c.open);
    const worst = open.slice().sort((a, b) => (RANK[b.urgency] || 0) - (RANK[a.urgency] || 0))[0];
    const color = worst ? URGENCY[worst.urgency] || 0x9aa0ad : 0x9aa0ad;
    const token = new THREE.Group();
    token.position.copy(p);
    scene.add(mesh(new THREE.CylinderGeometry(L.r, L.r, .8, 40), yardMat, { x: p.x, y: H.yard - .4, z: p.z }));   // the yard, always there
    const h = hut(rng(hash(f.id + "home"))); h.scale.setScalar(MODEL); h.position.y = H.yard; token.add(h);
    const pm = new THREE.MeshLambertMaterial({ color, emissive: color, emissiveIntensity: .35 });
    const pin = new THREE.Group();
    pin.add(mesh(pinGeo, pm, { y: 1.6 }), mesh(coneGeo, pm, { y: .35, rx: Math.PI }));
    pin.scale.setScalar(9); pin.position.y = 30;
    token.add(pin);
    token.userData.farm = f.id;
    scene.add(token);
    const s = gateNode(L);
    const herd = {};
    f.animals.forEach(a => { herd[a.species] = (herd[a.species] || 0) + (a.count || 1); });
    const tag = label(`<i class="dot ${worst?.urgency || ""}"></i><b>${esc(f.name)}</b><span>${esc(worst ? (L.condition?.(worst) || worst.condition_en || "") : L.noCase || "")}</span>`,
      `d3-farm u-${worst?.urgency || "none"}`, new THREE.Vector3(p.x, 62, p.z), { click: () => opts.onSelect?.({ kind: "farmer", id: f.id }) });
    farms[f.id] = { f, p, token, pin, node: s, home: null, tag, worst, open };
  });

  // homesteads are built the first time the camera comes close
  const buildHome = F => {
    const hs = homestead(F.f, { reduced, big: 1.7, pace: 1.4 });
    hs.group.scale.setScalar(MODEL);
    hs.group.position.set(F.p.x, H.yard, F.p.z);
    hs.group.userData.farm = F.f.id;
    hs.group.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
    scene.add(hs.group);
    F.home = hs;
  };

  // ---- the shortest way along the roads
  const path = (from, to) => {      // the shortest way along the roads (Dijkstra over a few dozen places)
    const dist = new Map([[from, 0]]), prev = new Map(), todo = new Set([from]);
    while (todo.size) {
      const u = [...todo].reduce((a, b) => (dist.get(a) <= dist.get(b) ? a : b));
      todo.delete(u);
      if (u === to) break;
      u.edges.forEach(v => {
        const nd = dist.get(u) + u.p.distanceTo(v.p);
        if (nd < (dist.get(v) ?? Infinity)) { dist.set(v, nd); prev.set(v, u); todo.add(v); }
      });
    }
    const out = [to];
    while (out[0] !== from && prev.has(out[0])) out.unshift(prev.get(out[0]));
    return out.map(v => v.p.clone());
  };
  // each doctor's farms: a soft blue line along the roads from the clinic, so it is clear who looks after whom
  const routeMat = new THREE.MeshBasicMaterial({ color: 0x3d6fd9, transparent: true, opacity: .55, depthWrite: false, side: THREE.DoubleSide });
  Object.values(docs).forEach(D => {
    D.d.farmer_ids.map(id => farms[id]).filter(Boolean).forEach(F => {
      const pts = path(D.node, F.node);
      if (pts.length < 2) return;
      const line = ribbon(pts.map(q => new THREE.Vector3(q.x, 0, q.z)), 2.4, 0x3d6fd9, H.route);
      line.material = routeMat;
      line.receiveShadow = false;
      scene.add(line);
    });
  });
  // people walking along the roads between villages
  const walkers = [];
  for (let i = 0; i < 26; i++) {
    const pr = rng(i * 97 + 3);
    const m = person(pr); m.scale.setScalar(MODEL);
    const R = plan.roads[i % plan.roads.length];
    const a = new THREE.Vector3(R.a.x, H.road, R.a.z), b = new THREE.Vector3(R.b.x, H.road, R.b.z);
    const len = a.distanceTo(b), side = (R.r - 1.2) * (pr() < .5 ? 1 : -1);
    const off = new THREE.Vector3(-(b.z - a.z) / len * side, 0, (b.x - a.x) / len * side);
    walkers.push({ f: pr() * 6, m, a: a.add(off), b: b.add(off), t: pr(), dir: pr() < .5 ? 1 : -1, speed: (1.1 + pr() * .5) / len });   // about 1.3 units a second
    scene.add(m);
  }

  // ---- picking: click a farm or a clinic
  const ray = new THREE.Raycaster(), mouse = new THREE.Vector2();
  let downAt = null;
  labels.domElement.addEventListener("pointerdown", e => { downAt = [e.clientX, e.clientY]; });
  labels.domElement.addEventListener("pointerup", e => {
    if (!downAt || Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 6) return;
    const rect = renderer.domElement.getBoundingClientRect();
    mouse.set((e.clientX - rect.left) / rect.width * 2 - 1, -(e.clientY - rect.top) / rect.height * 2 + 1);
    ray.setFromCamera(mouse, camera);
    const pick = [...Object.values(farms).flatMap(F => [F.token, F.home?.group].filter(o => o?.visible)), ...Object.values(docs).map(D => D.clinic)];
    const hit = ray.intersectObjects(pick, true)[0];
    if (!hit) return;
    let o = hit.object;
    while (o && o.userData.farm == null && o.userData.doc == null) o = o.parent;
    if (o?.userData.farm != null) opts.onSelect?.({ kind: "farmer", id: o.userData.farm });
    else if (o?.userData.doc != null) opts.onSelect?.({ kind: "doctor", id: o.userData.doc });
  });

  // ---- camera moves
  const box = new THREE.Box3();
  Object.values(farms).forEach(F => box.expandByPoint(F.p));
  Object.values(docs).forEach(D => box.expandByPoint(D.p));
  VILLAGES.forEach(([n]) => box.expandByPoint(node.get(n).p));
  const centre = box.getCenter(new THREE.Vector3());
  const span = Math.max(box.max.x - box.min.x, box.max.z - box.min.z);
  // where the camera may look: the farms, clinics and villages, plus a little margin, and never near the end of the land
  const roam = box.clone().expandByScalar(150);
  roam.min.x = Math.max(roam.min.x, -SIZE / 2); roam.min.z = Math.max(roam.min.z, -SIZE / 2);
  roam.max.x = Math.min(roam.max.x, SIZE / 2); roam.max.z = Math.min(roam.max.z, SIZE / 2);
  let fly = null;
  const flyTo = (target, dist, polar = .95, ms = 1300) => {
    dist = Math.min(dist, MAX_ZOOM_OUT); polar = Math.max(polar, controls.minPolarAngle);
    const az = Math.atan2(camera.position.x - controls.target.x, camera.position.z - controls.target.z);
    const end = new THREE.Vector3(target.x + Math.sin(az) * Math.sin(polar) * dist, target.y + Math.cos(polar) * dist, target.z + Math.cos(az) * Math.sin(polar) * dist);
    fly = { t0: performance.now(), ms: reduced ? 1 : ms, fromP: camera.position.clone(), fromT: controls.target.clone(), toP: end, toT: target.clone() };
  };
  const overview = () => flyTo(new THREE.Vector3(centre.x, 0, centre.z), MAX_ZOOM_OUT, .9, 1500);
  camera.position.set(centre.x, Math.cos(.9) * MAX_ZOOM_OUT, centre.z + Math.sin(.9) * MAX_ZOOM_OUT);
  controls.target.copy(centre);
  const focusFarm = id => { const F = farms[id]; if (F) flyTo(F.p, 78, .95); };
  const focusDoctor = id => {
    const D = docs[id];
    if (!D) return;
    const b = new THREE.Box3().expandByPoint(D.p);
    D.d.farmer_ids.forEach(fid => farms[fid] && b.expandByPoint(farms[fid].p));
    const s = b.getSize(new THREE.Vector3());
    flyTo(b.getCenter(new THREE.Vector3()), Math.max(260, Math.max(s.x, s.z) * 1.6), .85);
  };
  function focusAlert(id) { const Z = zones[id]; if (Z) flyTo(Z.p, Z.R * 2.6, .8); }

  // ---- filter: which farms to show
  let keep = () => true;
  // (labels are shown and hidden through their object: the label renderer sets each element's display itself)
  const applyFilter = () => Object.values(farms).forEach(F => { F.shown = keep(F.f); F.tag.o.visible = F.shown; });
  applyFilter();
  let selected = null;
  const select = id => {
    Object.values(farms).forEach(F => F.tag.el.classList.toggle("on", F.f.id === id));
    selected = id;
  };

  // ---- the loop
  const clock = new THREE.Clock();
  const tmp = new THREE.Vector3();
  const resize = () => {
    const w = container.clientWidth, h = container.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    renderer.domElement.style.width = w + "px"; renderer.domElement.style.height = h + "px";
    labels.setSize(w, h);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  };
  const ro = new ResizeObserver(resize);
  ro.observe(container);
  resize();

  let alive = true;
  const frame = () => {
    if (!alive) return;
    if (document.hidden) return;
    const dt = Math.min(clock.getDelta(), .05), t = clock.elapsedTime;
    if (fly) {
      const k = Math.min(1, (performance.now() - fly.t0) / fly.ms), e = k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
      camera.position.lerpVectors(fly.fromP, fly.toP, e);
      controls.target.lerpVectors(fly.fromT, fly.toT, e);
      if (k >= 1) fly = null;
    }
    controls.update();
    // keep the view over the district
    // the camera may only look at the part of the district where things are
    controls.target.x = THREE.MathUtils.clamp(controls.target.x, roam.min.x, roam.max.x);
    controls.target.z = THREE.MathUtils.clamp(controls.target.z, roam.min.z, roam.max.z);
    controls.target.y = 0;

    const camDist = camera.position.distanceTo(controls.target);
    TX.water.offset.x -= dt * .05;
    // soft shadows only when close: the sun's shadow box follows what the camera looks at
    sun.castShadow = camDist < 420;
    if (sun.castShadow) { sun.target.position.copy(controls.target); sun.position.copy(controls.target).add(SUN_OFF); }
    // farms: a token from far away, the homestead and its animals close up
    Object.values(farms).forEach(F => {
      const d = camera.position.distanceTo(F.p);
      const near = F.shown && d < NEAR;
      if (near && !F.home) buildHome(F);
      if (F.home) { F.home.group.visible = near; if (near) F.home.tick(dt, t); }
      F.token.visible = F.shown && !near;
      if (F.token.visible) {
        F.pin.position.y = 30 + Math.sin(t * 2 + F.f.id) * 3;
        F.pin.rotation.y = t;
        F.pin.scale.setScalar(Math.max(9, d / 70) * (F.worst?.urgency === "red" ? 1 + Math.max(0, Math.sin(t * 5)) * .15 : 1));
      }
      F.tag.o.position.y = near ? 26 : 30 + Math.max(9, d / 70) * 3.2;
      F.tag.el.classList.toggle("far", d > 900);
    });
    Object.values(zones).forEach(Z => {
      const k = (t * .35) % 1;
      Z.pulse.scale.setScalar(.15 + k * .85);
      Z.pulse.material.opacity = .7 * (1 - k);
    });
    Object.values(docs).forEach(D => D.clinic.userData.sign && (D.clinic.userData.sign.rotation.y = t * .3));
    walkers.forEach(W => {
      if (reduced) return;
      W.t += W.dir * W.speed * dt;
      if (W.t > 1 || W.t < 0) { W.dir *= -1; W.t = THREE.MathUtils.clamp(W.t, 0, 1); }
      W.m.position.lerpVectors(W.a, W.b, W.t);
      W.m.position.y = H.road + Math.abs(Math.sin(t * 4 + W.f)) * .15;
      tmp.subVectors(W.b, W.a).multiplyScalar(W.dir);
      W.m.rotation.y = Math.atan2(-tmp.z, tmp.x);
      W.m.visible = camera.position.distanceTo(W.m.position) < 700;
    });
    tags.forEach(T => {
      if (T.max === Infinity && !T.min) return;
      const d = camera.position.distanceTo(T.o.position);
      T.o.visible = d >= T.min && d <= T.max;
    });
    renderer.render(scene, camera);
    labels.render(scene, camera);
    opts.onFrame?.(camDist);
  };
  renderer.setAnimationLoop(frame);

  return {
    overview, focusFarm, focusDoctor, focusAlert, select,
    plan, audit: () => audit(plan),
    // every built homestead and clinic must fit inside its lot (measured from the real 3D models)
    fits: () => [...Object.values(farms).filter(F => F.home).map(F => [F.home.group, lotOf("farm", F.f.id)]),
      ...Object.values(docs).map(D => [D.clinic, lotOf("clinic", D.d.id)])].map(([g, L]) => {
        let worst = 0; const v = new THREE.Vector3();
        g.updateMatrixWorld(true);
        g.traverse(o => { if (!o.isMesh) return; const pos = o.geometry.attributes.position;
          for (let i = 0; i < pos.count; i++) { v.fromBufferAttribute(pos, i).applyMatrix4(o.matrixWorld); worst = Math.max(worst, Math.hypot(v.x - L.x, v.z - L.z)); } });
        return { lot: L.kind + ":" + L.id, reach: +worst.toFixed(1), r: L.r };
      }),
    walkersAt: () => walkers.map(W => ({ x: W.m.position.x, z: W.m.position.z })),
    stats: () => ({ ...renderer.info.render, homes: Object.values(farms).filter(F => F.home?.group.visible).length }),
    // how long the GPU takes to draw one frame here (reads a pixel back, so it waits for the drawing to finish)
    bench: (n = 20, shadows = sun.castShadow) => {
      const was = sun.castShadow, px = new Uint8Array(4), gl = renderer.getContext();
      sun.castShadow = shadows;
      renderer.render(scene, camera); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
      const t0 = performance.now();
      for (let i = 0; i < n; i++) { renderer.render(scene, camera); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px); }
      sun.castShadow = was;
      return +((performance.now() - t0) / n).toFixed(1);
    },
    setFilter(fn) { keep = fn; applyFilter(); },
    dispose() {
      alive = false;
      renderer.setAnimationLoop(null);
      ro.disconnect();
      controls.dispose();
      scene.traverse(o => { o.geometry?.dispose(); if (o.material && !o.material.userData?.shared) o.material.dispose?.(); });
      renderer.dispose();
      renderer.forceContextLoss();
      container.innerHTML = "";
    },
  };
}
