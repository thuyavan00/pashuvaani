/* PashuVaani: textures for the 3D district, painted in code on a canvas (no image files).
 * Most are light and grey, so a material's colour (or an instance's colour) tints them: one crop-row texture
 * serves paddy, sugarcane and dry fields alike. */
import * as THREE from "three";

function rng(seed) {
  let a = seed >>> 0;
  return () => { a = (a + 0x6d2b79f5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

function paint(size, draw, { repeat = [1, 1], grey = false } = {}) {
  const c = document.createElement("canvas");
  c.width = c.height = size;
  const g = c.getContext("2d");
  draw(g, size, rng(size * 31 + draw.length));
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.repeat.set(...repeat);
  t.colorSpace = grey ? THREE.NoColorSpace : THREE.SRGBColorSpace;
  t.anisotropy = 4;
  return t;
}
// speckle: many small dots in shades around a base value (0-255 grey)
function speckle(g, s, r, n, lo, hi, size = [1, 3]) {
  for (let i = 0; i < n; i++) {
    const v = Math.round(lo + r() * (hi - lo));
    g.fillStyle = `rgb(${v},${v},${v})`;
    const w = size[0] + r() * (size[1] - size[0]);
    g.fillRect(r() * s, r() * s, w, w);
  }
}

export function makeTextures() {
  return {
    // rows of crops across a field, with soft gaps of soil between them
    fieldRows: paint(256, (g, s, r) => {
      g.fillStyle = "#d8d8d8"; g.fillRect(0, 0, s, s);
      for (let y = 0; y < s; y += 16) {
        g.fillStyle = "#f4f4f4"; g.fillRect(0, y + 3, s, 9);
        for (let x = 0; x < s; x += 4) {
          const v = 225 + Math.round(r() * 30);
          g.fillStyle = `rgb(${v},${v},${v})`;
          g.beginPath(); g.arc(x + r() * 3, y + 7 + r() * 3, 2 + r() * 2, 0, Math.PI * 2); g.fill();
        }
      }
      speckle(g, s, r, 1800, 190, 255);
    }, { grey: true }),
    // grass and bare earth between the fields
    grass: paint(256, (g, s, r) => {
      g.fillStyle = "#7f9150"; g.fillRect(0, 0, s, s);
      for (let i = 0; i < 2600; i++) {
        const x = r() * s, y = r() * s, l = 3 + r() * 5;
        g.strokeStyle = r() < .5 ? "#8ea35b" : r() < .5 ? "#6f8243" : "#9aaa66";
        g.beginPath(); g.moveTo(x, y); g.lineTo(x + (r() - .5) * 3, y - l); g.stroke();
      }
    }, { repeat: [60, 60] }),
    // a mud road: lighter middle, two wheel ruts, stones
    road: paint(128, (g, s, r) => {
      g.fillStyle = "#c9b088"; g.fillRect(0, 0, s, s);
      speckle(g, s, r, 900, 150, 230);
      g.globalAlpha = .55;
      g.fillStyle = "#9c8460"; g.fillRect(0, s * .26, s, s * .1); g.fillRect(0, s * .64, s, s * .1);
      g.globalAlpha = 1;
      for (let i = 0; i < 40; i++) { g.fillStyle = r() < .5 ? "#e4d6bb" : "#8f7a58"; g.fillRect(r() * s, r() * s, 2, 2); }
      g.fillStyle = "rgba(110,140,70,.6)"; g.fillRect(0, 0, s, 6); g.fillRect(0, s - 6, s, 6);   // grass verges
    }),
    // a tarred main road with a dashed centre line
    tar: paint(128, (g, s, r) => {
      g.fillStyle = "#7d7f84"; g.fillRect(0, 0, s, s);
      speckle(g, s, r, 1200, 95, 150);
      g.fillStyle = "#f1ead2"; for (let x = 0; x < s; x += 32) g.fillRect(x, s / 2 - 2, 18, 4);
      g.fillStyle = "#c9b088"; g.fillRect(0, 0, s, 7); g.fillRect(0, s - 7, s, 7);
    }),
    // the dry sandy riverbed, with ripples left by the water
    sand: paint(256, (g, s, r) => {
      g.fillStyle = "#e3d2a6"; g.fillRect(0, 0, s, s);
      speckle(g, s, r, 3000, 190, 250);
      g.strokeStyle = "rgba(170,140,90,.35)";
      for (let y = 0; y < s; y += 10) { g.beginPath(); for (let x = 0; x <= s; x += 8) g.lineTo(x, y + Math.sin(x * .08 + y) * 3); g.stroke(); }
    }, { repeat: [40, 1] }),
    // water: streaks of light on blue; it is moved along in the render loop
    water: paint(256, (g, s, r) => {
      const grd = g.createLinearGradient(0, 0, 0, s); grd.addColorStop(0, "#4f97c4"); grd.addColorStop(.5, "#66acd4"); grd.addColorStop(1, "#4f97c4");
      g.fillStyle = grd; g.fillRect(0, 0, s, s);
      for (let i = 0; i < 160; i++) {
        g.strokeStyle = `rgba(255,255,255,${.15 + r() * .35})`; g.lineWidth = 1 + r() * 1.5;
        const x = r() * s, y = r() * s; g.beginPath(); g.moveTo(x, y); g.lineTo(x + 10 + r() * 24, y + (r() - .5) * 2); g.stroke();
      }
    }, { repeat: [30, 1] }),
    // clay roof tiles in rows
    tiles: paint(128, (g, s, r) => {
      g.fillStyle = "#c8c8c8"; g.fillRect(0, 0, s, s);
      for (let y = 0; y < s; y += 12) for (let x = (y / 12) % 2 ? 0 : 8; x < s + 16; x += 16) {
        const v = 205 + Math.round(r() * 45);
        g.fillStyle = `rgb(${v},${v},${v})`;
        g.beginPath(); g.ellipse(x, y + 10, 8, 10, 0, Math.PI, 0); g.fill();
        g.strokeStyle = "rgba(0,0,0,.22)"; g.stroke();
      }
    }, { repeat: [3, 3], grey: true }),
    // thatch: straw strokes running down the roof
    thatch: paint(128, (g, s, r) => {
      g.fillStyle = "#c39a55"; g.fillRect(0, 0, s, s);
      for (let i = 0; i < 1400; i++) {
        const x = r() * s, y = r() * s;
        g.strokeStyle = r() < .4 ? "#e2bf78" : r() < .5 ? "#9e7a3e" : "#d0a965";
        g.beginPath(); g.moveTo(x, y); g.lineTo(x + (r() - .5) * 2, y + 6 + r() * 10); g.stroke();
      }
    }, { repeat: [4, 2] }),
    // plaster on mud walls
    plaster: paint(128, (g, s, r) => {
      g.fillStyle = "#e6e6e6"; g.fillRect(0, 0, s, s);
      speckle(g, s, r, 1400, 200, 255, [1, 4]);
      g.fillStyle = "rgba(120,100,80,.18)"; g.fillRect(0, s * .82, s, s * .18);   // dust at the bottom
    }, { grey: true }),
    // leaves for the tree crowns
    leaves: paint(128, (g, s, r) => {
      g.fillStyle = "#cfcfcf"; g.fillRect(0, 0, s, s);
      for (let i = 0; i < 500; i++) {
        const v = 150 + Math.round(r() * 105);
        g.fillStyle = `rgb(${v},${v},${v})`;
        g.beginPath(); g.ellipse(r() * s, r() * s, 3 + r() * 4, 2 + r() * 2, r() * Math.PI, 0, Math.PI * 2); g.fill();
      }
    }, { grey: true }),
    // animal hide: a little mottling so the herd is not flat plastic
    hide: paint(64, (g, s, r) => {
      g.fillStyle = "#ededed"; g.fillRect(0, 0, s, s);
      speckle(g, s, r, 500, 205, 255, [1, 3]);
    }, { grey: true }),
    // bare earth of a farmyard
    yard: paint(128, (g, s, r) => {
      g.fillStyle = "#cdb28a"; g.fillRect(0, 0, s, s);
      speckle(g, s, r, 1800, 160, 235, [1, 3]);
      for (let i = 0; i < 30; i++) { g.fillStyle = "rgba(110,140,70,.5)"; g.beginPath(); g.arc(r() * s, r() * s, 3 + r() * 6, 0, Math.PI * 2); g.fill(); }
    }, { repeat: [9, 9] }),
  };
}
