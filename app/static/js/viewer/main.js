/* ============================================================
 * 粮仓输送装卸设备运行状态三维可视化场景（优化版）
 * Three.js r160 + GLTFLoader + OrbitControls + CSS2DRenderer
 * + EffectComposer(UnrealBloomPass) + ECharts + SSE 实时推送
 * 功能：设备动画 / 状态色与光柱 / 悬停提示 / 信息面板多标签
 *      镜头预设 / 一键巡检 / 透视厂房 / 键盘快捷键
 * ============================================================ */
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { CSS2DObject, CSS2DRenderer } from 'three/addons/renderers/CSS2DRenderer.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

// 未登录直接跳登录页（Auth 由 common.js 挂在 window 上）
if (!window.Auth || !Auth.isLogin) location.href = '/login';

// 仓库外立面方案：?facade=A|B|C 预览，默认 BASE（现状）
const FACADE_STYLE = (() => {
  const v = (new URLSearchParams(location.search).get('facade') || '').toUpperCase();
  return ['A', 'B', 'C', 'T', 'BASE'].includes(v) ? v : 'T';
})();

const STATUS_COLOR = { normal: 0x22c55e, warning: 0xeab308, fault: 0xef4444, stopped: 0x94a3b8 };
const STATUS_HEX = { normal: '#22c55e', warning: '#eab308', fault: '#ef4444', stopped: '#94a3b8' };
const STATUS_NAME = { normal: '正常', warning: '预警', fault: '故障', stopped: '停机' };
const DEV_ICON = { belt_conveyor: 'move', bucket_elevator: 'arrow-up', unloader: 'truck' };
const RING_RADIUS = { belt_conveyor: 3.4, bucket_elevator: 1.7, unloader: 1.9 };

/* ---------------- 渲染器 / 场景 / 相机 ---------------- */
const canvas = document.getElementById('three-canvas');
const wrap = canvas.parentElement;
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setSize(wrap.clientWidth, wrap.clientHeight);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
// 显式关闭色调映射，保证状态语义色（绿/黄/红）不被改变
renderer.toneMapping = THREE.NoToneMapping;
renderer.outputColorSpace = THREE.SRGBColorSpace;

const scene = new THREE.Scene();
scene.fog = new THREE.Fog(0x8a6a44, 70, 175);

const camera = new THREE.PerspectiveCamera(50, wrap.clientWidth / wrap.clientHeight, 0.1, 600);
const VIEWS = [
  { name: '全景', pos: new THREE.Vector3(27, 21, 25), target: new THREE.Vector3(0, 2, 0) },
  { name: '俯视', pos: new THREE.Vector3(0.01, 48, 0.01), target: new THREE.Vector3(0, 0, 0) },
  { name: '皮带线', pos: new THREE.Vector3(0, 11, 22), target: new THREE.Vector3(-6, 1.3, 8.0) },
  { name: '提升机', pos: new THREE.Vector3(23, 12, 17), target: new THREE.Vector3(4, 3, 4.5) },
  { name: '外观', pos: new THREE.Vector3(28, 14, 34), target: new THREE.Vector3(0, 5.3, 0) }
];
const START_VIEW = FACADE_STYLE === 'BASE' ? 0 : 4;
const HOME_POS = VIEWS[START_VIEW].pos.clone();
camera.position.copy(HOME_POS);

const controls = new OrbitControls(camera, renderer.domElement);
controls.target.copy(VIEWS[START_VIEW].target);
controls.enableDamping = true;
controls.dampingFactor = 0.08;
controls.minDistance = 5;
controls.maxDistance = 90;
controls.maxPolarAngle = Math.PI * 0.49;

// CSS2D 标签渲染器（设备编号标牌）
const labelRenderer = new CSS2DRenderer();
labelRenderer.setSize(wrap.clientWidth, wrap.clientHeight);
labelRenderer.domElement.style.position = 'absolute';
labelRenderer.domElement.style.top = '0';
labelRenderer.domElement.style.pointerEvents = 'none';
wrap.appendChild(labelRenderer.domElement);

/* ---------------- 后期处理（可选发光） ---------------- */
let composer = null, bloomPass = null, bloomOn = true;
try {
  composer = new EffectComposer(renderer);
  composer.addPass(new RenderPass(scene, camera));
  bloomPass = new UnrealBloomPass(new THREE.Vector2(wrap.clientWidth, wrap.clientHeight), 0.32, 0.55, 0.92);
  composer.addPass(bloomPass);
  composer.addPass(new OutputPass());
} catch (e) {
  composer = null;
  bloomOn = false;
}

/* ---------------- 光照系统（日光 + 月光 + 天光 + 补光 + 轮廓光 + 室内灯具） ---------------- */
let hemi, ambient, sun, moon, fill, rim;
try {
  // 天空穹顶：根据时间插值三色渐变
  const skyUniforms = {
    top: { value: new THREE.Color('#7f93a8') },
    mid: { value: new THREE.Color('#d8c39a') },
    bottom: { value: new THREE.Color('#f2e0b8') }
  };
  const sky = new THREE.Mesh(
    new THREE.SphereGeometry(320, 48, 24),
    new THREE.ShaderMaterial({
      uniforms: skyUniforms,
      side: THREE.BackSide,
      depthWrite: false,
      fog: false,
      vertexShader: 'varying vec3 vPos; void main(){ vPos = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: [
        'uniform vec3 top; uniform vec3 mid; uniform vec3 bottom; varying vec3 vPos;',
        'void main(){',
        '  float h = normalize(vPos).y;',
        '  vec3 c = h >= 0.0 ? mix(mid, top, pow(clamp(h, 0.0, 1.0), 0.75)) : mix(mid, bottom, clamp(-h, 0.0, 1.0));',
        '  gl_FragColor = vec4(c, 1.0);',
        '}'
      ].join('\n')
    })
  );
  sky.frustumCulled = false;
  scene.add(sky);
  scene.userData.skyUniforms = skyUniforms;

  hemi = new THREE.HemisphereLight(0xcfe4ff, 0x6b6357, 0.95);
  scene.add(hemi);
  ambient = new THREE.AmbientLight(0xffffff, 0.24);
  scene.add(ambient);

  sun = new THREE.DirectionalLight(0xffffff, 1.6);
  sun.position.set(24, 36, 16);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.camera.left = -34; sun.shadow.camera.right = 34;
  sun.shadow.camera.top = 34; sun.shadow.camera.bottom = -34;
  sun.shadow.camera.far = 130;
  sun.shadow.bias = -0.0004;
  scene.add(sun);

  moon = new THREE.DirectionalLight(0xbfd4ff, 0.0);
  moon.position.set(-30, 40, -20);
  scene.add(moon);

  fill = new THREE.DirectionalLight(0xffe3b8, 0.3);
  fill.position.set(-20, 14, -18);
  scene.add(fill);

  rim = new THREE.DirectionalLight(0xe8b84b, 0.2);
  rim.position.set(0, 8, -30);
  scene.add(rim);
} catch (e) {
  // 极端情况下退回简单光照
  hemi = new THREE.HemisphereLight(0xcfe4ff, 0x6b6357, 0.95);
  ambient = new THREE.AmbientLight(0xffffff, 0.24);
  sun = new THREE.DirectionalLight(0xffffff, 1.6);
  moon = new THREE.DirectionalLight(0xbfd4ff, 0.0);
  fill = new THREE.DirectionalLight(0xffe3b8, 0.3);
  rim = new THREE.DirectionalLight(0xe8b84b, 0.2);
  scene.add(hemi, ambient, sun, moon, fill, rim);
}

// 室内暖光灯具（夜间自动点亮，4 个吊灯）
const lampLights = [];
const lampMeshes = [];
[[-12, -6], [12, -6], [-12, 6], [12, 6]].forEach(([x, z]) => {
  const pl = new THREE.PointLight(0xffb65e, 0, 42, 1.8);
  pl.position.set(x, 8.2, z);
  scene.add(pl);
  lampLights.push(pl);
  const bulb = new THREE.Mesh(
    new THREE.SphereGeometry(0.22, 12, 8),
    new THREE.MeshStandardMaterial({ color: 0xfff2cc, emissive: 0xffb65e, emissiveIntensity: 0.0, roughness: 0.4 })
  );
  bulb.position.set(x, 8.45, z);
  scene.add(bulb);
  lampMeshes.push(bulb);
  const shade = new THREE.Mesh(
    new THREE.ConeGeometry(0.5, 0.35, 12, 1, true),
    new THREE.MeshStandardMaterial({ color: 0x4a3a2c, roughness: 0.6, side: THREE.DoubleSide })
  );
  shade.position.set(x, 8.7, z);
  scene.add(shade);
});

// 太阳/月亮光晕
const sunTex = makeGlowTexture();
const sunSprite = new THREE.Sprite(new THREE.SpriteMaterial({
  map: sunTex, color: 0xffd27a, transparent: true, opacity: 0.9,
  blending: THREE.AdditiveBlending, depthWrite: false, fog: false
}));
sunSprite.scale.set(26, 26, 1);
scene.add(sunSprite);
const moonSprite = new THREE.Sprite(new THREE.SpriteMaterial({
  map: sunTex, color: 0xdfe8ff, transparent: true, opacity: 0.0,
  blending: THREE.AdditiveBlending, depthWrite: false, fog: false
}));
moonSprite.scale.set(15, 15, 1);
scene.add(moonSprite);

/* 昼夜 / 色温 / 强度状态 */
const lighting = { hour: 16.6, auto: true, speed: 24 / 240, tempK: 4200, intensity: 1.0 };

const SKY_KEYS = [
  { h: 0, top: '#0a0912', mid: '#151226', bottom: '#2a1c12' },
  { h: 4.5, top: '#12101e', mid: '#2a1e2a', bottom: '#4a2e1a' },
  { h: 6, top: '#3a3350', mid: '#9a5f3a', bottom: '#e8a05a' },
  { h: 8, top: '#7f93a8', mid: '#d8c39a', bottom: '#f2e0b8' },
  { h: 12, top: '#8aa3bb', mid: '#dcc8a0', bottom: '#f5e6c2' },
  { h: 16, top: '#7f93a8', mid: '#d9bd8c', bottom: '#f0d49a' },
  { h: 18, top: '#3a2a40', mid: '#c05a32', bottom: '#f0a05a' },
  { h: 19.5, top: '#1a1628', mid: '#4a2f2a', bottom: '#8a4a26' },
  { h: 22, top: '#0d0c18', mid: '#17142a', bottom: '#2a1c12' },
  { h: 24, top: '#0a0912', mid: '#151226', bottom: '#2a1c12' }
];

function skyAt(h) {
  let a = SKY_KEYS[0], b = SKY_KEYS[1];
  for (let i = 0; i < SKY_KEYS.length - 1; i++) {
    if (h >= SKY_KEYS[i].h && h <= SKY_KEYS[i + 1].h) { a = SKY_KEYS[i]; b = SKY_KEYS[i + 1]; break; }
  }
  const t = Math.min(1, Math.max(0, (h - a.h) / (b.h - a.h)));
  return {
    top: new THREE.Color(a.top).lerp(new THREE.Color(b.top), t),
    mid: new THREE.Color(a.mid).lerp(new THREE.Color(b.mid), t),
    bottom: new THREE.Color(a.bottom).lerp(new THREE.Color(b.bottom), t)
  };
}

function kelvinToColor(k) {
  const t = k / 100;
  let r, g, b;
  if (t <= 66) {
    r = 255;
    g = 99.4708025861 * Math.log(t) - 161.1195681661;
    b = t <= 19 ? 0 : 138.5177312231 * Math.log(t - 10) - 305.0447927307;
  } else {
    r = 329.698727446 * Math.pow(t - 60, -0.1332047592);
    g = 288.1221695283 * Math.pow(t - 60, -0.0755148492);
    b = 255;
  }
  const cl = v => Math.min(255, Math.max(0, v)) / 255;
  return new THREE.Color().setRGB(cl(r), cl(g), cl(b), THREE.SRGBColorSpace);
}

function updateLighting() {
  const h = lighting.hour;
  const skyC = skyAt(h);
  const su = scene.userData.skyUniforms;
  if (su) {
    su.top.value.copy(skyC.top);
    su.mid.value.copy(skyC.mid);
    su.bottom.value.copy(skyC.bottom);
  }
  scene.fog.color.copy(skyC.bottom).lerp(skyC.mid, 0.35);

  const ang = ((h - 6) / 12) * Math.PI;
  const elev = Math.sin(ang);
  const day = Math.max(0, Math.min(1, elev));
  const night = Math.max(0, Math.min(1, -elev));
  const kc = kelvinToColor(lighting.tempK);
  const mult = lighting.intensity;

  // 太阳：随高度角升起落下，夜间落山
  sun.position.set(Math.cos(ang) * 60, Math.max(elev, 0.02) * 55 + 2, 22);
  sun.intensity = 2.05 * day * mult;
  sun.color.copy(kc);
  sun.castShadow = day > 0.05;
  // 月亮：夜间补光（冷色）
  moon.position.set(-Math.cos(ang) * 50, Math.max(night, 0.05) * 45 + 5, -18);
  moon.intensity = 0.7 * night * mult;

  fill.intensity = 0.28 * (0.35 + 0.65 * day) * mult;
  fill.color.copy(kc);
  rim.intensity = 0.22 * (0.3 + 0.7 * night) * mult;
  hemi.intensity = (0.38 + 0.75 * day) * mult;
  hemi.color.copy(skyC.top).lerp(kc, 0.35);
  hemi.groundColor.set('#5a4632');
  ambient.intensity = (0.16 + 0.18 * day) * mult;
  ambient.color.copy(kc);

  // 室内灯具：天暗时自动点亮（three r160 物理光照单位：点光源强度为坎德拉）
  const lampOn = Math.max(0, Math.min(1, (0.22 - day) / 0.22));
  lampLights.forEach(pl => { pl.intensity = 70 * lampOn * mult; pl.color.copy(kc); });
  lampMeshes.forEach(m => { m.material.emissiveIntensity = 2.4 * lampOn; m.material.emissive.copy(kc); });

  // 太阳/月亮光晕位置
  const r = 150;
  sunSprite.position.set(Math.cos(ang) * r, Math.max(elev, -0.08) * r * 0.75, 40);
  sunSprite.material.opacity = Math.max(0, Math.min(1, (elev + 0.12) * 3));
  sunSprite.material.color.copy(kc);
  sunSprite.visible = elev > -0.1;
  moonSprite.position.set(-Math.cos(ang) * r, Math.max(night, 0.05) * r * 0.7 + 10, -50);
  moonSprite.material.opacity = Math.min(1, night * 1.6);
  moonSprite.visible = night > 0.05;
}

/* ---------------- 工具函数 ---------------- */
function makeGradientTexture(c1, c2, c3) {
  const cv = document.createElement('canvas');
  cv.width = 2; cv.height = 512;
  const ctx = cv.getContext('2d');
  const g = ctx.createLinearGradient(0, 0, 0, 512);
  g.addColorStop(0, c1); g.addColorStop(0.55, c2); g.addColorStop(1, c3);
  ctx.fillStyle = g; ctx.fillRect(0, 0, 2, 512);
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeGlowTexture() {
  const cv = document.createElement('canvas');
  cv.width = 64; cv.height = 64;
  const ctx = cv.getContext('2d');
  const g = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
  g.addColorStop(0, 'rgba(255,255,255,1)');
  g.addColorStop(0.35, 'rgba(255,255,255,0.55)');
  g.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = g; ctx.fillRect(0, 0, 64, 64);
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}
const glowTex = makeGlowTexture();

/* ---------------- 粮仓厂房（程序化简化建模，暖棕 + 麦黄配色） ---------------- */
const mats = {
  floor: new THREE.MeshStandardMaterial({ color: 0x94806a, roughness: 0.95 }),
  wall: new THREE.MeshStandardMaterial({ color: 0xe6d6ba, roughness: 0.9 }),
  steel: new THREE.MeshStandardMaterial({ color: 0x4a3a2a, roughness: 0.6, metalness: 0.45 }),
  roof: new THREE.MeshStandardMaterial({ color: 0x5a442e, roughness: 0.8 }),
  yellow: new THREE.MeshStandardMaterial({ color: 0xe8b84b, roughness: 0.8 }),
  grain: new THREE.MeshStandardMaterial({ color: 0xd9a441, roughness: 1 }),
  cabinet: new THREE.MeshStandardMaterial({ color: 0x8a5520, roughness: 0.6 })
};
// 透视厂房时需要变透明的所有围护材质（旧方案 + 各外立面方案）
const shellMats = [mats.roof, mats.wall, mats.steel];

function addBox(size, pos, material, cast = true, receive = true) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(size[0], size[1], size[2]), material);
  m.position.set(pos[0], pos[1], pos[2]);
  m.castShadow = cast; m.receiveShadow = receive;
  scene.add(m);
  return m;
}

function addBoxRot(size, pos, material, rot, cast = true, receive = true) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(size[0], size[1], size[2]), material);
  m.position.set(pos[0], pos[1], pos[2]);
  m.rotation.set(rot[0], rot[1], rot[2]);
  m.castShadow = cast; m.receiveShadow = receive;
  scene.add(m);
  return m;
}

function addGableTriangle(x, half, rise, yBase, material) {
  const shape = new THREE.Shape();
  shape.moveTo(-half, 0); shape.lineTo(half, 0); shape.lineTo(0, rise); shape.lineTo(-half, 0);
  const geo = new THREE.ShapeGeometry(shape);
  const m = new THREE.Mesh(geo, material);
  m.rotation.y = Math.PI / 2;
  m.position.set(x, yBase, 0);
  m.castShadow = true; m.receiveShadow = true;
  scene.add(m);
  return m;
}

function makeFacadeMat(color, roughness = 0.8, metalness = 0.12, extra = {}) {
  const m = new THREE.MeshStandardMaterial({ color, roughness, metalness, side: THREE.DoubleSide, ...extra });
  shellMats.push(m);
  return m;
}

function makeSignMaterial(main, sub, bg, fg) {
  const cv = document.createElement('canvas');
  cv.width = 1024; cv.height = 256;
  const ctx = cv.getContext('2d');
  ctx.fillStyle = bg; ctx.fillRect(0, 0, 1024, 256);
  ctx.strokeStyle = fg; ctx.globalAlpha = 0.55; ctx.lineWidth = 6; ctx.strokeRect(16, 16, 992, 224); ctx.globalAlpha = 1;
  ctx.fillStyle = fg; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  ctx.font = 'bold 118px "Microsoft YaHei", sans-serif';
  ctx.fillText(main, 512, 104);
  ctx.font = 'bold 40px "Microsoft YaHei", sans-serif';
  ctx.fillText(sub, 512, 206);
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
  const mat = new THREE.MeshBasicMaterial({ map: tex, side: THREE.DoubleSide });
  shellMats.push(mat);
  return mat;
}

/* ---------------- 新外立面 / 屋顶方案 ---------------- */
function buildFacadeShell(style) {
  const P = {
    A: {
      wall: '#e8edf2', plinth: '#1e5fa8', accent: '#1e5fa8', pilaster: '#1e5fa8',
      roof: '#9aa9b9', roofEdge: '#1b4f88', trim: '#ffffff', door: '#1f5fa3', doorDark: '#16406f',
      glass: '#143a61', vent: '#dce5ee', signBg: '#1b4f88', signFg: '#ffffff', roofKind: 'gable', rise: 2.6
    },
    B: {
      wall: '#f2e4c9', plinth: '#7a4a22', accent: '#8a5520', pilaster: '#8a5520',
      roof: '#946c4c', roofEdge: '#3a2414', trim: '#fff6e8', door: '#6b4423', doorDark: '#4a2e17',
      glass: '#3b2b1e', vent: '#e8d8b8', signBg: '#6b4423', signFg: '#f6e3b8', roofKind: 'gable', rise: 3.4
    },
    C: {
      wall: '#6b7480', plinth: '#454c55', accent: '#1f6ab8', pilaster: '#dbe2e9',
      roof: '#565e68', roofEdge: '#1f6ab8', trim: '#dbe2e9', door: '#1f5fa0', doorDark: '#163a63',
      glass: '#112e49', vent: '#dbe2e9', signBg: '#1f6ab8', signFg: '#ffffff', roofKind: 'flat', rise: 0
    },
    T: {
      wall: '#b9d7f2', plinth: '#1e5fa8', accent: '#1e5fa8', pilaster: '#1e5fa8',
      roof: '#a9c8e6', roofEdge: '#1b4f88', trim: '#eef5fb', door: '#a8cceb', doorDark: '#163a63',
      glass: '#1b4f7c', vent: '#dce5ee', signBg: '#1b4f88', signFg: '#ffffff', roofKind: 'gable', rise: 2.6
    }
  }[style];
  const glassShell = style === 'T';
  const glassOpts = (opacity) => glassShell
    ? { transparent: true, opacity, depthWrite: false } : {};
  const wallMat = makeFacadeMat(P.wall, glassShell ? 0.16 : 0.86, glassShell ? 0.1 : 0.06,
    glassOpts(0.16));
  const plinthMat = makeFacadeMat(P.plinth, 0.55, 0.25);
  const accentMat = makeFacadeMat(P.accent, 0.45, 0.3);
  const pilasterMat = makeFacadeMat(P.pilaster, 0.5, 0.25);
  const roofMat = makeFacadeMat(P.roof, glassShell ? 0.18 : 0.74, glassShell ? 0.08 : 0.14,
    glassOpts(0.13));
  const roofEdgeMat = makeFacadeMat(P.roofEdge, 0.45, 0.35);
  const trimMat = makeFacadeMat(P.trim, 0.5, 0.22);
  const doorMat = makeFacadeMat(P.door, glassShell ? 0.18 : 0.45, glassShell ? 0.1 : 0.35,
    glassOpts(0.2));
  const doorDarkMat = makeFacadeMat(P.doorDark, 0.55, 0.3);
  const glassMat = makeFacadeMat(P.glass, 0.16, 0.55, glassOpts(0.2));
  const ventMat = makeFacadeMat(P.vent, 0.6, 0.15);
  const solarMat = makeFacadeMat('#0e2342', 0.3, 0.45);
  const frameMat = makeFacadeMat('#3b4148', 0.5, 0.5);
  const signMat = makeSignMaterial('倍特储粮', style === 'C' ? '智慧粮仓 · 绿色低碳' : '科技储粮 · 智守粮安', P.signBg, P.signFg);

  const H = 9.2;
  const DOOR_W = 6, DOOR_H = 4.6;
  const doorHalf = DOOR_W / 2;

  // 主体墙体（前墙留 6m 大门洞）
  addBox([20 - doorHalf, H, 0.3], [-(20 + doorHalf) / 2, H / 2, 14], wallMat);
  addBox([20 - doorHalf, H, 0.3], [(20 + doorHalf) / 2, H / 2, 14], wallMat);
  addBox([DOOR_W, H - DOOR_H, 0.3], [0, DOOR_H + (H - DOOR_H) / 2, 14], wallMat);
  addBox([40, H, 0.3], [0, H / 2, -14], wallMat);
  addBox([0.3, H, 28], [-20, H / 2, 0], wallMat);
  addBox([0.3, H, 28], [20, H / 2, 0], wallMat);

  // 门洞/大门（可开启的工业大门）
  addBox([2.92, DOOR_H, 0.12], [-1.52, DOOR_H / 2, 14.13], doorMat);
  addBox([2.92, DOOR_H, 0.12], [1.52, DOOR_H / 2, 14.13], doorMat);
  addBox([0.12, DOOR_H, 0.14], [0, DOOR_H / 2, 14.16], doorDarkMat);
  for (const x of [-2.35, -1.2, 1.2, 2.35]) {
    addBox([0.055, DOOR_H - 0.25, 0.07], [x, DOOR_H / 2 - 0.05, 14.2], doorDarkMat, false, false);
  }
  addBox([DOOR_W + 0.35, 0.26, 0.16], [0, DOOR_H - 0.18, 14.2], doorDarkMat, false, false);
  // 门框
  for (const x of [-3.16, 3.16]) addBox([0.34, DOOR_H + 0.4, 0.28], [x, (DOOR_H + 0.4) / 2, 14.18], accentMat);
  addBox([6.7, 0.34, 0.3], [0, DOOR_H + 0.22, 14.18], accentMat);
  // 雨棚
  addBox([8.4, 0.22, 3.1], [0, 5.15, 15.75], roofEdgeMat);
  addBox([8.4, 0.38, 0.16], [0, 5.03, 17.26], accentMat);
  addBox([0.18, 0.6, 3.0], [-4.1, 4.85, 15.75], accentMat);
  addBox([0.18, 0.6, 3.0], [4.1, 4.85, 15.75], accentMat);

  // 标志牌（门上）
  addBox([10.0, 1.78, 0.12], [0, 7.35, 14.16], accentMat, false, false);
  const sign = new THREE.Mesh(new THREE.PlaneGeometry(9.6, 1.56), signMat);
  sign.position.set(0, 7.35, 14.24);
  scene.add(sign);

  // 墙裙 / 腰线 / 竖向壁柱
  for (const s of [-1, 1]) {
    addBox([20 - doorHalf, 1.2, 0.18], [s * (20 + doorHalf) / 2, 0.6, 14.16], plinthMat);
    addBox([20 - doorHalf, 0.34, 0.16], [s * (20 + doorHalf) / 2, 8.1, 14.16], accentMat);
    addBox([0.18, 1.2, 28], [s * 20.16, 0.6, 0], plinthMat);
    addBox([0.16, 0.34, 28], [s * 20.16, 8.1, 0], accentMat);
  }
  addBox([40, 1.2, 0.18], [0, 0.6, -14.16], plinthMat);
  addBox([40, 0.34, 0.16], [0, 8.1, -14.16], accentMat);
  for (const x of [-19.75, -8.4, 8.4, 19.75]) addBox([0.32, H, 0.16], [x, H / 2, 14.16], pilasterMat);
  for (const x of [-19.75, 0, 19.75]) addBox([0.32, H, 0.16], [x, H / 2, -14.16], pilasterMat);
  for (const sx of [-1, 1]) for (const z of [-13.75, 0, 13.75]) addBox([0.16, H, 0.32], [sx * 20.16, H / 2, z], pilasterMat);

  // 侧墙 / 后墙 / 前墙两侧长窗
  const addWindowFront = (x, w, y = 6.42, h = 1.35) => {
    addBox([w + 0.5, h + 0.5, 0.16], [x, y, 14.17], trimMat);
    addBox([w, h, 0.08], [x, y, 14.25], glassMat);
    for (let i = 1; i <= 3; i++) addBox([0.07, h, 0.1], [x - w / 2 + i * w / 4, y, 14.27], trimMat, false, false);
  };
  const addWindowBack = (x, w, y = 6.42, h = 1.35) => {
    addBox([w + 0.5, h + 0.5, 0.16], [x, y, -14.17], trimMat);
    addBox([w, h, 0.08], [x, y, -14.25], glassMat);
    for (let i = 1; i <= 3; i++) addBox([0.07, h, 0.1], [x - w / 2 + i * w / 4, y, -14.27], trimMat, false, false);
  };
  const addWindowSide = (sx, z, w, y = 6.42, h = 1.35) => {
    addBox([0.16, h + 0.5, w + 0.5], [sx * 20.17, y, z], trimMat);
    addBox([0.08, h, w], [sx * 20.25, y, z], glassMat);
    for (let i = 1; i <= 3; i++) addBox([0.1, h, 0.07], [sx * 20.27, y, z - w / 2 + i * w / 4], trimMat, false, false);
  };
  addWindowFront(-12.4, 5.8); addWindowFront(12.4, 5.8);
  addWindowBack(-11.6, 7.2); addWindowBack(11.6, 7.2);
  for (const sx of [-1, 1]) { addWindowSide(sx, -7.2, 8.4); addWindowSide(sx, 7.2, 8.4); }

  // 屋顶
  if (P.roofKind === 'gable') {
    const rise = P.rise || 2.2, over = 0.45, halfD = 14 + over;
    const slopeLen = Math.hypot(halfD, rise), ang = Math.atan2(rise, halfD);
    addBoxRot([41.0, 0.26, slopeLen], [0, H + rise / 2, halfD / 2], roofMat, [ang, 0, 0], true, false);
    addBoxRot([41.0, 0.26, slopeLen], [0, H + rise / 2, -halfD / 2], roofMat, [-ang, 0, 0], true, false);
    addBox([41.15, 0.28, 0.55], [0, H + rise + 0.12, 0], roofEdgeMat, true, false);
    // 金属屋面板纵向肋条
    for (let i = 0; i < 9; i++) {
      const x = -18.8 + i * 4.7;
      addBoxRot([0.075, 0.055, slopeLen], [x, H + rise / 2 + 0.17, halfD / 2], roofEdgeMat, [ang, 0, 0], false, false);
      addBoxRot([0.075, 0.055, slopeLen], [x, H + rise / 2 + 0.17, -halfD / 2], roofEdgeMat, [-ang, 0, 0], false, false);
    }
    for (const s of [-1, 1]) addBox([41.2, 0.16, 0.2], [0, H - 0.12, s * (14 + over)], trimMat, false, false);
    addGableTriangle(-20.02, halfD, rise, H, wallMat);
    addGableTriangle(20.02, halfD, rise, H, wallMat);
    // 山墙通风百叶
    for (const sx of [-1, 1]) {
      addBox([0.10, 1.05, 2.15], [sx * 20.10, H + rise * 0.42, 0], trimMat, false, false);
      addBox([0.12, 0.82, 1.85], [sx * 20.16, H + rise * 0.42, 0], doorDarkMat, false, false);
      for (let k = -1; k <= 1; k++) addBox([0.12, 0.07, 1.85], [sx * 20.18, H + rise * 0.42 + k * 0.19, 0], ventMat, false, false);
    }
    // 屋脊通风气楼
    addBox([18, 0.55, 1.7], [0, H + rise + 0.35, 0], ventMat);
    addBox([18.6, 0.12, 2.05], [0, H + rise + 0.68, 0], roofEdgeMat, true, false);
    for (const s of [-1, 1]) addBox([18, 0.22, 0.08], [0, H + rise + 0.35, s * 0.87], doorDarkMat, false, false);
  } else {
    // 平屋顶 + 女儿墙 + 光伏板
    addBox([41, 0.32, 29], [0, H + 0.16, 0], roofMat, true, false);
    for (const s of [-1, 1]) {
      addBox([40.8, 0.85, 0.35], [0, H + 0.62, s * 14.25], trimMat);
      addBox([0.35, 0.85, 28.6], [s * 20.3, H + 0.62, 0], trimMat);
    }
    // 屋顶设备 / 通风器
    addBox([4.2, 0.8, 2.6], [-12, H + 0.7, -5.0], trimMat);
    addBox([3.0, 0.35, 1.8], [-12, H + 1.27, -5.0], roofEdgeMat);
    addBox([3.4, 0.75, 2.2], [12, H + 0.68, 5.0], trimMat);
    addBox([2.4, 0.3, 1.6], [12, H + 1.2, 5.0], roofEdgeMat);
    // 光伏板（3 排，每排 8 块）
    for (const z of [-8.2, 0, 8.2]) {
      for (let i = 0; i < 8; i++) {
        const x = -14 + i * 4;
        addBoxRot([3.25, 0.08, 1.85], [x, H + 1.05, z], solarMat, [0.26, 0, 0], true, false);
        addBoxRot([3.38, 0.04, 0.05], [x, H + 1.11, z - 0.78], roofEdgeMat, [0.26, 0, 0], false, false);
      }
    }
  }

  // 雨水管（四角）
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
    addBox([0.16, H, 0.16], [sx * 20.28, H / 2, sz * 13.8], trimMat);
  }

  // 内部钢柱/屋架（透视厂房时可见）
  for (let z = -14; z <= 14.01; z += 7) {
    addBox([0.35, H, 0.35], [-19.6, H / 2, z], frameMat);
    addBox([0.35, H, 0.35], [19.6, H / 2, z], frameMat);
    addBox([39.6, 0.3, 0.3], [0, H, z], frameMat);
  }
  addBox([40, 0.25, 0.25], [0, H, -14], frameMat);
  addBox([40, 0.25, 0.25], [0, H, 14], frameMat);
}

function buildWarehouse() {
  addBox([40, 0.2, 28], [0, -0.1, 0], mats.floor, false, true);
  addBox([42, 0.1, 30], [0, -0.16, 0], new THREE.MeshStandardMaterial({ color: 0x6b5946, roughness: 1 }), false, true);
  const grid = new THREE.GridHelper(40, 20, 0xffffff, 0xffffff);
  grid.material.opacity = 0.10; grid.material.transparent = true;
  grid.position.y = 0.012;
  scene.add(grid);

  const solidFacade = ['A', 'B', 'C'].includes(FACADE_STYLE);
  const fullShell = ['A', 'B', 'C', 'T'].includes(FACADE_STYLE);
  document.body.classList.toggle('has-solid-facade', solidFacade);
  if (fullShell) {
    buildFacadeShell(FACADE_STYLE);
  } else {
    // 墙裙（前墙留门洞）
    addBox([40, 1.4, 0.25], [0, 0.7, -14], mats.wall, true, true);
    addBox([17, 1.4, 0.25], [-11.5, 0.7, 14], mats.wall, true, true);
    addBox([17, 1.4, 0.25], [11.5, 0.7, 14], mats.wall, true, true);
    addBox([0.25, 1.4, 28], [-20, 0.7, 0], mats.wall, true, true);
    addBox([0.25, 1.4, 28], [20, 0.7, 0], mats.wall, true, true);
    // 大门黄色门框
    addBox([0.2, 1.6, 0.3], [-3, 0.8, 14], mats.yellow, true, true);
    addBox([0.2, 1.6, 0.3], [3, 0.8, 14], mats.yellow, true, true);
    addBox([6.2, 0.2, 0.3], [0, 1.5, 14], mats.yellow, true, true);

    // 钢柱与屋架
    for (let z = -14; z <= 14.01; z += 7) {
      addBox([0.35, 9.2, 0.35], [-19.6, 4.6, z], mats.steel);
      addBox([0.35, 9.2, 0.35], [19.6, 4.6, z], mats.steel);
      addBox([39.6, 0.3, 0.3], [0, 9.2, z], mats.steel);
    }
    addBox([40, 0.25, 0.25], [0, 9.2, -14], mats.steel);
    addBox([40, 0.25, 0.25], [0, 9.2, 14], mats.steel);
    addBox([40.6, 0.25, 28.6], [0, 9.55, 0], mats.roof, true, true);
  }

  // 地面安全通道
  addBox([38, 0.02, 0.18], [0, 0.02, 9.5], mats.yellow, false, false);
  addBox([38, 0.02, 0.18], [0, 0.02, -9.5], mats.yellow, false, false);

  // 粮堆
  [[-17, 9.5], [17, 9.5], [17, -9]].forEach(([x, z]) => {
    const pile = new THREE.Mesh(new THREE.ConeGeometry(2.4, 3.6, 32), mats.grain);
    pile.position.set(x, 1.8, z);
    pile.castShadow = true; pile.receiveShadow = true;
    scene.add(pile);
  });
  // 电控柜 / 消防柜
  [-7, 7].forEach(x => addBox([1.1, 2.0, 0.5], [x, 1.0, -13.6], mats.cabinet, true, true));
  addBox([1.0, 1.4, 0.4], [19.3, 0.7, -6], new THREE.MeshStandardMaterial({ color: 0xdc2626 }), true, true);
  addBox([1.0, 1.4, 0.4], [19.3, 0.7, 6], new THREE.MeshStandardMaterial({ color: 0xdc2626 }), true, true);

  // 区域标牌
  const zones = [['1号平房仓', -10, 10.6], ['2号平房仓', 10, 10.6], ['3号平房仓', -10, -10.6], ['中转仓', 10, -10.6]];
  zones.forEach(([text, x, z]) => {
    const div = document.createElement('div');
    div.className = 'label-tag';
    div.style.cssText = 'background:rgba(255,248,232,.92);color:#4a3418;font-weight:700;font-size:13px;padding:3px 14px;border:none;';
    div.textContent = text;
    const obj = new CSS2DObject(div);
    obj.position.set(x, 5.2, z);
    scene.add(obj);
  });
}
buildWarehouse();
updateLighting();

/* 透视厂房：屋顶 / 墙裙 / 钢架材质变透明 */
let roofTransparent = false;
function interiorFxVisible() {
  return !document.body.classList.contains('has-solid-facade') || roofTransparent;
}
function setRoofTransparent(on) {
  roofTransparent = on;
  document.body.classList.toggle('roof-open', on);
  shellMats.forEach(m => {
    m.transparent = on;
    m.opacity = on ? 0.16 : 1;
    m.depthWrite = !on;
    m.needsUpdate = true;
  });
  if (typeof deviceMap !== 'undefined') deviceMap.forEach(st => applyStatus(st, 0));
}

/* ---------------- 设备加载与实例化 ---------------- */
const deviceMap = new Map();
const clickableMeshes = [];
const loader = new GLTFLoader();
const modelCache = {};

async function loadModel(type, file) {
  if (modelCache[type]) return modelCache[type];
  const gltf = await loader.loadAsync('/static/' + file);
  modelCache[type] = gltf.scene;
  return gltf.scene;
}

function instantiateModel(template) {
  const group = template.clone(true);
  group.traverse(obj => {
    if (obj.isMesh) {
      obj.castShadow = true;
      obj.receiveShadow = true;
      obj.material = obj.material.clone();
    }
  });
  return group;
}

/* 把网格包到以其几何中心为原点的枢轴组里，便于绕自身轴旋转 */
function makePivot(mesh) {
  const box = new THREE.Box3().setFromObject(mesh);
  const center = box.getCenter(new THREE.Vector3());
  const parent = mesh.parent;
  const pivot = new THREE.Group();
  pivot.position.copy(center);
  parent.remove(mesh);
  mesh.position.sub(center);
  parent.add(pivot);
  pivot.add(mesh);
  return pivot;
}

function setupAnimation(group, type) {
  const anim = { rollers: [], grains: [], buckets: [], wheels: [], plows: [], chutes: [], flow: [] };
  const nodes = [];
  group.traverse(o => { if (o.isMesh) nodes.push(o); });
  if (type === 'belt_conveyor') {
    // 由模型自身的带面几何决定输送范围：新模型带面 y≈0.97、B650，旧模型也兼容
    let beltMinX = -2.9, beltMaxX = 2.9, beltTopY = 1.04, beltHalfW = 0.2;
    const beltTop = nodes.find(o => o.name === 'belt_top');
    if (beltTop) {
      const bb = new THREE.Box3().setFromObject(beltTop);
      beltMinX = bb.min.x + 0.28;
      beltMaxX = bb.max.x - 0.28;
      beltTopY = bb.max.y;
      beltHalfW = Math.max(0.10, (bb.max.z - bb.min.z) * 0.28);
    }
    anim.beltMinX = beltMinX;
    anim.beltSpan = Math.max(0.5, beltMaxX - beltMinX);
    nodes.forEach(o => {
      if (/^(idler_|head_pulley|tail_pulley)/.test(o.name)) anim.rollers.push(makePivot(o));
      if (/^grain_/.test(o.name)) {
        // 新模型的粮粒已经贴在带面上表面（不再做旧模型的抬高补偿）
        const b = new THREE.Box3().setFromObject(o);
        anim.grains.push({ mesh: o, cx: b.getCenter(new THREE.Vector3()).x, baseX: o.position.x });
      }
    });
    // 额外增加移动的粮粒，让皮带“一直在运料”的效果更明显
    const flowGeo = new THREE.SphereGeometry(0.062, 8, 6);
    const flowMat = new THREE.MeshStandardMaterial({ color: 0xd9a441, roughness: 0.9 });
    const flowCount = 18;
    for (let i = 0; i < flowCount; i++) {
      const m = new THREE.Mesh(flowGeo, flowMat);
      m.position.set(beltMinX + (i + 0.5) * (anim.beltSpan / flowCount), beltTopY + 0.05,
        ((i % 3) - 1) * beltHalfW);
      m.castShadow = true;
      group.add(m);
      anim.flow.push(m);
    }
  } else if (type === 'bucket_elevator') {
    let bucketMinY = Infinity, bucketMaxY = -Infinity;
    nodes.forEach(o => {
      if (/^bucket_/.test(o.name)) {
        const b = new THREE.Box3().setFromObject(o);
        const cy = b.getCenter(new THREE.Vector3()).y;
        bucketMinY = Math.min(bucketMinY, cy);
        bucketMaxY = Math.max(bucketMaxY, cy);
        anim.buckets.push({ mesh: o, cy });
      }
      // 头轮/尾轮都做成可转动枢轴；新模型料斗直接可见，无需透明机壳处理
      if (/^(head_pulley|tail_pulley)/.test(o.name)) anim.rollers.push(makePivot(o));
      // 兼容带前壳/观察窗的旧模型：设为半透明以露出内部料斗
      if (/^(shell_front|window)/.test(o.name)) {
        o.material.transparent = true;
        o.material.opacity = /^window/.test(o.name) ? 0.16 : 0.42;
        o.material.depthWrite = false;
        o.material.needsUpdate = true;
      }
    });
    anim.bucketMinY = isFinite(bucketMinY) ? bucketMinY : 1.6;
    anim.bucketSpan = Math.max(0.5, (bucketMaxY - bucketMinY) || 5.2);
  } else if (type === 'unloader') {
    nodes.forEach(o => {
      if (/^wheel/.test(o.name)) anim.wheels.push(makePivot(o));
      if (o.name === 'plow_l' || o.name === 'plow_r') anim.plows.push(o);
      if (o.name === 'chute_l' || o.name === 'chute_r') anim.chutes.push(o);
    });
  }
  anim.grainShift = 0;
  anim.bucketShift = 0;
  return anim;
}

function makeLabel(text, status) {
  const div = document.createElement('div');
  div.className = 'label-tag l-' + status;
  div.innerHTML = `<i class="lbl-dot" style="background:${STATUS_HEX[status] || '#94a3b8'}"></i>${text}`;
  return new CSS2DObject(div);
}

function applyStatus(state, pulse = 0) {
  const { status, meshes, ring, label, beam, glow } = state;
  const color = STATUS_COLOR[status];
  meshes.forEach(mesh => {
    const mat = mesh.material;
    if (status === 'normal') { mat.emissive.setHex(0x000000); mat.emissiveIntensity = 0; }
    else if (status === 'warning') { mat.emissive.setHex(color); mat.emissiveIntensity = 0.22 + 0.18 * pulse; }
    else if (status === 'fault') { mat.emissive.setHex(color); mat.emissiveIntensity = 0.4 + 0.32 * pulse; }
    else { mat.emissive.setHex(0x1e293b); mat.emissiveIntensity = 0.35; }
  });
  ring.material.color.setHex(color);
  ring.material.opacity = (status === 'fault' || status === 'warning')
    ? 0.35 + 0.3 * pulse : (state.selected ? 0.9 : 0.28);
  const fx = interiorFxVisible();
  ring.visible = fx;
  label.element.className = 'label-tag l-' + status;
  if (label.element.firstChild) label.element.firstChild.style.background = STATUS_HEX[status] || '#94a3b8';
  const show = (status === 'warning' || status === 'fault') && fx;
  if (beam) {
    beam.visible = show;
    beam.material.color.setHex(color);
    if (show) beam.material.opacity = 0.18 + 0.28 * pulse;
  }
  if (glow) {
    glow.visible = show;
    glow.material.color.setHex(color);
    if (show) glow.material.opacity = 0.35 + 0.4 * pulse;
  }
}

async function buildDevices(devices) {
  [...deviceMap.values()].forEach(st => {
    scene.remove(st.group);
    scene.remove(st.label);
  });
  deviceMap.clear();
  clickableMeshes.length = 0;
  hoveredId = null;

  for (const d of devices) {
    const template = await loadModel(d.device_type, d.model_file);
    const group = instantiateModel(template);
    const anim = setupAnimation(group, d.device_type);

    const meshes = [];
    group.traverse(obj => {
      if (obj.isMesh) { meshes.push(obj); obj.userData.deviceId = d.id; clickableMeshes.push(obj); }
    });

    const ringRadius = RING_RADIUS[d.device_type] || 2;
    const ringGeo = new THREE.RingGeometry(ringRadius, ringRadius + 0.28, 64);
    ringGeo.rotateX(-Math.PI / 2);
    const ringMat = new THREE.MeshBasicMaterial({
      color: STATUS_COLOR[d.status], transparent: true, opacity: 0.35,
      side: THREE.DoubleSide, depthWrite: false
    });
    const ring = new THREE.Mesh(ringGeo, ringMat);
    ring.position.y = 0.03;
    group.add(ring);

    // 设备包围盒（用于标签高度与悬停框）
    const box3 = new THREE.Box3().setFromObject(group);
    const topY = box3.max.y;
    const label = makeLabel(`${d.device_code} ${d.device_name}`, d.status);
    label.position.set(0, topY + 0.9, 0);
    group.add(label);

    // 异常设备状态光柱 + 光晕
    const beam = new THREE.Mesh(
      new THREE.CylinderGeometry(0.16, 0.16, 5.5, 10, 1, true),
      new THREE.MeshBasicMaterial({ color: STATUS_COLOR[d.status], transparent: true, opacity: 0.25,
        blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide })
    );
    beam.position.set(0, topY + 2.75, 0);
    beam.visible = false;
    group.add(beam);
    const glow = new THREE.Sprite(new THREE.SpriteMaterial({
      map: glowTex, color: STATUS_COLOR[d.status], transparent: true, opacity: 0.4,
      blending: THREE.AdditiveBlending, depthWrite: false }));
    glow.scale.set(2.6, 2.6, 1);
    glow.position.set(0, topY + 0.4, 0);
    glow.visible = false;
    group.add(glow);

    group.position.set(d.pos_x, 0, d.pos_z);
    group.rotation.y = THREE.MathUtils.degToRad(d.rotation_y || 0);
    group.userData.deviceId = d.id;

    scene.add(group);
    const state = { data: d, group, meshes, ring, label, beam, glow, anim,
                    status: d.status, selected: false };
    applyStatus(state, 0);
    deviceMap.set(d.id, state);
  }
  renderDeviceList(devices);
}

/* ---------------- 右侧设备列表（搜索 + 状态筛选） ---------------- */
let devicesCache = [];
function renderDeviceList(devices) {
  devicesCache = devices;
  const q = (document.getElementById('dev-search').value || '').trim().toLowerCase();
  const f = document.getElementById('dev-status-filter').value;
  const list = devices.filter(d => {
    if (f && d.status !== f) return false;
    if (q && !(d.device_code + ' ' + d.device_name + ' ' + d.warehouse).toLowerCase().includes(q)) return false;
    return true;
  });
  const el = document.getElementById('device-list');
  el.innerHTML = list.length ? list.map(d => `
    <div class="dev-item" data-id="${d.id}">
      <span class="dev-dot" style="background:${STATUS_HEX[d.status]};box-shadow:0 0 8px ${STATUS_HEX[d.status]};"></span>
      <span class="dev-type" title="${escapeHtml(d.device_type_name)}"><i data-ico="${DEV_ICON[d.device_type] || 'box'}"></i></span>
      <span class="dev-name" title="${escapeHtml(d.device_name)} · ${escapeHtml(d.warehouse)} · ${STATUS_NAME[d.status]}">${escapeHtml(d.device_name)}<br><span class="dev-code">${d.device_code}</span></span>
    </div>`).join('') : '<div class="dev-empty">没有匹配的设备</div>';
  if (window.applyIcons) window.applyIcons(el);
  el.querySelectorAll('.dev-item').forEach(item => {
    item.onclick = () => selectDevice(parseInt(item.dataset.id), true);
  });
  document.querySelectorAll('.dev-item').forEach(el2 =>
    el2.classList.toggle('active', parseInt(el2.dataset.id) === selectedId));
}
function escapeHtml(s) {
  return String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
}
document.getElementById('dev-search').addEventListener('input', () => renderDeviceList(devicesCache));
document.getElementById('dev-status-filter').addEventListener('change', () => renderDeviceList(devicesCache));

/* ---------------- Raycaster 拾取交互 ---------------- */
const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();
let downXY = null;

function pickDevice(event) {
  const rect = renderer.domElement.getBoundingClientRect();
  pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
  pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
  raycaster.setFromCamera(pointer, camera);
  const hits = raycaster.intersectObjects(clickableMeshes, false);
  return hits.length ? hits[0].object.userData.deviceId : null;
}

/* 悬停高亮框 */
let hoveredId = null;
let hoverHelper = null;
function setHover(id) {
  if (id === hoveredId) return;
  hoveredId = id;
  if (hoverHelper) { scene.remove(hoverHelper); hoverHelper.geometry.dispose(); hoverHelper = null; }
  if (id && deviceMap.has(id)) {
    const st = deviceMap.get(id);
    const box = new THREE.Box3().setFromObject(st.group);
    hoverHelper = new THREE.Box3Helper(box, 0x93c5fd);
    hoverHelper.material.depthTest = false;
    scene.add(hoverHelper);
  }
}

const tooltipEl = document.getElementById('tooltip');
renderer.domElement.addEventListener('pointerdown', e => { downXY = [e.clientX, e.clientY]; });
renderer.domElement.addEventListener('pointerup', e => {
  if (!downXY) return;
  const moved = Math.hypot(e.clientX - downXY[0], e.clientY - downXY[1]);
  downXY = null;
  if (moved < 6) { const id = pickDevice(e); if (id) selectDevice(id, true); }
});
renderer.domElement.addEventListener('pointermove', e => {
  if (e.buttons) { tooltipEl.style.display = 'none'; return; }
  const id = pickDevice(e);
  renderer.domElement.style.cursor = id ? 'pointer' : 'default';
  setHover(id);
  if (id && deviceMap.has(id)) {
    const d = deviceMap.get(id).data;
    const r = d.latest_record;
    tooltipEl.innerHTML = `<b>${escapeHtml(d.device_code)} ${escapeHtml(d.device_name)}</b><br>
      <span style="color:${STATUS_HEX[d.status]}">● ${STATUS_NAME[d.status]}</span>
      ${r ? `　温度 ${r.temperature}℃　转速 ${r.speed}` : ''}`;
    tooltipEl.style.display = 'block';
    tooltipEl.style.left = (e.clientX + 14) + 'px';
    tooltipEl.style.top = (e.clientY + 14) + 'px';
  } else {
    tooltipEl.style.display = 'none';
  }
});
renderer.domElement.addEventListener('pointerleave', () => {
  tooltipEl.style.display = 'none';
  setHover(null);
});

/* ---------------- 设备选中 / 信息面板 ---------------- */
let selectedId = null;
let focusAnim = null;

function selectDevice(id, fly) {
  const state = deviceMap.get(id);
  if (!state) return;
  if (selectedId && deviceMap.has(selectedId)) {
    const prev = deviceMap.get(selectedId);
    prev.selected = false;
    applyStatus(prev, 0);
  }
  selectedId = id;
  state.selected = true;
  applyStatus(state, 0);

  document.querySelectorAll('.dev-item').forEach(el =>
    el.classList.toggle('active', parseInt(el.dataset.id) === id));
  fillInfoPanel(state.data);
  drawSparkline(id);
  if (fly) {
    const p = state.group.position;
    const target = new THREE.Vector3(p.x, 2.2, p.z);
    const camPos = new THREE.Vector3(p.x + 9, 7.5, p.z + 9);
    focusAnim = { t: 0, fromTarget: controls.target.clone(), toTarget: target,
                  fromPos: camera.position.clone(), toPos: camPos };
  }
}

function fillInfoPanel(d) {
  document.getElementById('info-panel').classList.add('show');
  document.getElementById('ip-title').textContent = '设备详情';
  document.getElementById('ip-code').textContent = d.device_code;
  document.getElementById('ip-name').textContent = d.device_name;
  document.getElementById('ip-type').textContent = d.device_type_name;
  document.getElementById('ip-spec').textContent = d.model_spec || '—';
  document.getElementById('ip-maker').textContent = d.manufacturer || '—';
  document.getElementById('ip-wh').textContent = d.warehouse;
  document.getElementById('ip-date').textContent = d.install_date || '—';
  document.getElementById('ip-rated').textContent = d.rated_speed + ' m/min';
  const st = document.getElementById('ip-status');
  st.textContent = STATUS_NAME[d.status];
  st.style.color = STATUS_HEX[d.status];
  const r = d.latest_record;
  document.getElementById('ip-speed').textContent = r ? r.speed : '--';
  document.getElementById('ip-temp').textContent = r ? r.temperature : '--';
  document.getElementById('ip-load').textContent = r ? r.load_rate : '--';
  document.getElementById('ip-current').textContent = r ? r.current_a : '--';
  document.getElementById('ip-time').textContent = r ? r.collected_at : '暂无数据';
  const un = document.getElementById('ip-unhandled');
  un.textContent = (d.unhandled_alerts != null) ? d.unhandled_alerts + ' 条' : '--';
  un.style.color = (d.unhandled_alerts > 0) ? '#ef4444' : '';
}

async function drawSparkline(deviceId) {
  const cvs = document.getElementById('ip-spark');
  const ctx = cvs.getContext('2d');
  ctx.clearRect(0, 0, cvs.width, cvs.height);
  let rows = [];
  try { rows = await apiGet(`/api/devices/${deviceId}/records?limit=30`); } catch (e) { return; }
  if (rows.length < 2) return;
  const temps = rows.map(r => r.temperature);
  let lo = Math.min(...temps, 40), hi = Math.max(...temps, 65);
  lo -= 2; hi += 2;
  const W = cvs.width, H = cvs.height, pad = 6;
  const x = i => pad + i * (W - 2 * pad) / (rows.length - 1);
  const y = v => H - pad - (v - lo) / (hi - lo) * (H - 2 * pad);
  ctx.setLineDash([4, 3]); ctx.strokeStyle = 'rgba(234,179,8,.7)'; ctx.beginPath();
  ctx.moveTo(pad, y(60)); ctx.lineTo(W - pad, y(60)); ctx.stroke(); ctx.setLineDash([]);
  ctx.fillStyle = '#94a3b8'; ctx.font = '10px sans-serif';
  ctx.fillText('60℃', W - 32, y(60) - 3);
  ctx.strokeStyle = '#8a5520'; ctx.lineWidth = 2; ctx.beginPath();
  temps.forEach((v, i) => i ? ctx.lineTo(x(i), y(v)) : ctx.moveTo(x(i), y(v)));
  ctx.stroke();
  ctx.fillStyle = '#ef4444';
  ctx.beginPath(); ctx.arc(x(temps.length - 1), y(temps[temps.length - 1]), 3, 0, Math.PI * 2); ctx.fill();
}

/* ---------------- 信息面板标签页 ---------------- */
let trendChart = null;
let trendHours = 6;

function switchTab(name) {
  document.querySelectorAll('.ip-tab').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
  document.querySelectorAll('.ip-pane').forEach(p => p.classList.toggle('active', p.dataset.pane === name));
  if (name === 'trend') setTimeout(loadTrendChart, 30);
  if (name === 'alerts') loadDeviceAlerts();
}

async function loadTrendChart() {
  if (!selectedId) return;
  const el = document.getElementById('ip-trend');
  if (!el) return;
  if (!trendChart) trendChart = echarts.init(el);
  let data;
  try { data = await apiGet(`/api/devices/${selectedId}/history?hours=${trendHours}`); }
  catch (e) { return; }
  const series = data.series || [];
  trendChart.setOption({
    tooltip: { trigger: 'axis', confine: true, textStyle: { fontSize: 11 } },
    legend: { top: 0, itemWidth: 10, itemHeight: 8, textStyle: { fontSize: 10 } },
    grid: { left: 40, right: 40, top: 34, bottom: 26 },
    xAxis: { type: 'time', axisLabel: { fontSize: 9, hideOverlap: true } },
    yAxis: [
      { type: 'value', name: '转速', nameTextStyle: { fontSize: 10 }, axisLabel: { fontSize: 9 } },
      { type: 'value', name: '温度℃', nameTextStyle: { fontSize: 10 }, axisLabel: { fontSize: 9 } }
    ],
    series: [
      { name: '温度(℃)', type: 'line', smooth: true, yAxisIndex: 1, symbol: 'none',
        data: series.map(x => [x.ts, x.temperature]), lineStyle: { width: 2, color: '#d9772b' }, itemStyle: { color: '#d9772b' } },
      { name: '转速', type: 'line', smooth: true, symbol: 'none',
        data: series.map(x => [x.ts, x.speed]), lineStyle: { width: 2, color: '#8a5520' }, itemStyle: { color: '#8a5520' } },
      { name: '负载(%)', type: 'line', smooth: true, symbol: 'none',
        data: series.map(x => [x.ts, x.load_rate]), lineStyle: { width: 1.5, color: '#c9a24a', type: 'dashed' }, itemStyle: { color: '#c9a24a' } }
    ]
  }, true);
  const s = data.stats || {};
  const st = document.getElementById('ip-trend-stats');
  if (st && s.temperature) {
    st.innerHTML = `<span>温度 均 ${s.temperature.avg} / 高 ${s.temperature.max} / 低 ${s.temperature.min} ℃</span>
      <span>转速 均 ${s.speed.avg} / 高 ${s.speed.max}</span>
      <span>负载 均 ${s.load_rate.avg}%</span>`;
  }
  trendChart.resize();
}

async function loadDeviceAlerts() {
  if (!selectedId) return;
  const box = document.getElementById('ip-alerts');
  box.innerHTML = '<div class="muted" style="font-size:12px;">加载中…</div>';
  let data;
  try { data = await apiGet(`/api/alerts?device_id=${selectedId}&size=6`); }
  catch (e) { box.innerHTML = '<div class="muted" style="font-size:12px;">加载失败</div>'; return; }
  const list = data.list || [];
  box.innerHTML = list.length ? list.map(a => `
    <div class="ip-alert-item ${a.handled ? 'done' : 'open'}">
      <div class="ipa-head">
        <span class="tag ${a.alert_level === 'fault' ? 'tag-fault' : 'tag-warning'}">${a.alert_level_name}</span>
        <span class="ipa-type">${escapeHtml(a.alert_type)}</span>
        <span class="ipa-time">${a.occurred_at}</span>
      </div>
      <div class="ipa-content">${escapeHtml(a.content)}</div>
      <div class="ipa-foot">${a.handled ? `已处理 ${escapeHtml(a.handled_by || '')}` : '未处理'}</div>
    </div>`).join('') : '<div class="muted" style="font-size:12px;">该设备暂无告警记录</div>';
}

document.querySelectorAll('.ip-tab').forEach(btn => btn.onclick = () => switchTab(btn.dataset.tab));
document.getElementById('ip-trend-hours').onchange = (e) => { trendHours = parseInt(e.target.value); loadTrendChart(); };
document.getElementById('ip-close').onclick = () => {
  document.getElementById('info-panel').classList.remove('show');
  if (selectedId && deviceMap.has(selectedId)) {
    const prev = deviceMap.get(selectedId);
    prev.selected = false; applyStatus(prev, 0);
  }
  selectedId = null;
  document.querySelectorAll('.dev-item').forEach(el => el.classList.remove('active'));
};

/* ---------------- 镜头预设与动画 ---------------- */
function goView(idx) {
  const v = VIEWS[idx];
  if (!v) return;
  focusAnim = { t: 0, fromTarget: controls.target.clone(), toTarget: v.target.clone(),
                fromPos: camera.position.clone(), toPos: v.pos.clone() };
}

/* ---------------- 一键巡检 ---------------- */
let tour = { active: false, list: [], idx: 0, timer: null };
const tourBtn = document.getElementById('btn-tour');
const tourBanner = document.getElementById('tour-banner');

function setTourBanner(text) {
  tourBanner.textContent = text || '';
  tourBanner.style.display = text ? 'block' : 'none';
}

function setTourBtn(active) {
  tourBtn.classList.toggle('touring', active);
  tourBtn.innerHTML = window.icon(active ? 'stop' : 'play');
  tourBtn.title = active ? '停止巡检 (I)' : '一键巡检 (I)';
}

function startTour() {
  const all = [...deviceMap.values()].map(s => s.data);
  const abnormal = all.filter(d => d.status === 'warning' || d.status === 'fault')
    .sort((a, b) => (a.status === 'fault' ? -1 : 1) - (b.status === 'fault' ? -1 : 1));
  const list = abnormal.length ? abnormal : all;
  if (!list.length) { toast('场景中暂无设备', 'error'); return; }
  tour = { active: true, list, idx: 0, timer: null };
  setTourBtn(true);
  if (!abnormal.length) toast('当前无异常设备，改为巡场全部设备', 'info', 2500);
  nextTourStep();
}

function nextTourStep() {
  if (!tour.active) return;
  if (tour.idx >= tour.list.length) { stopTour(); toast('巡检完成', 'success', 2000); return; }
  const d = tour.list[tour.idx];
  if (!deviceMap.has(d.id)) { tour.idx++; nextTourStep(); return; }
  selectDevice(d.id, true);
  setTourBanner(`巡检中 ${tour.idx + 1}/${tour.list.length}：${d.device_code} ${d.device_name}（${STATUS_NAME[d.status]}）`);
  tour.timer = setTimeout(() => { tour.idx++; nextTourStep(); }, 4200);
}

function stopTour() {
  tour.active = false;
  if (tour.timer) clearTimeout(tour.timer);
  setTourBtn(false);
  setTourBanner('');
}

/* ---------------- 工具栏 ---------------- */
document.getElementById('btn-reset').onclick = () => goView(0);
document.getElementById('btn-rotate').onclick = function () {
  controls.autoRotate = !controls.autoRotate;
  controls.autoRotateSpeed = 0.8;
  this.classList.toggle('on', controls.autoRotate);
  this.title = '自动旋转：' + (controls.autoRotate ? '开' : '关') + ' (空格)';
};
document.getElementById('btn-roof').onclick = function () {
  setRoofTransparent(!roofTransparent);
  this.classList.toggle('on', roofTransparent);
  this.title = '透视厂房：' + (roofTransparent ? '开' : '关');
};
// 透明玻璃方案默认即透视；按钮初始为“开”，点击后切换为实体模式
if (FACADE_STYLE === 'T') {
  roofTransparent = true;
  document.body.classList.add('roof-open');
  const roofBtn = document.getElementById('btn-roof');
  roofBtn.classList.add('on');
  roofBtn.title = '透视厂房：开';
}
document.getElementById('btn-bloom').onclick = function () {
  if (!composer) { toast('当前浏览器不支持后期效果', 'error'); return; }
  bloomOn = !bloomOn;
  this.classList.toggle('on', bloomOn);
  this.title = '光效：' + (bloomOn ? '开' : '关');
};
document.getElementById('btn-reload').onclick = () => { pullScene(); toast('已请求最新数据', 'info', 1200); };
document.getElementById('btn-tour').onclick = () => { tour.active ? stopTour() : startTour(); };
document.querySelectorAll('[data-view]').forEach(b => b.onclick = () => goView(parseInt(b.dataset.view)));

/* 操作说明浮层 */
const helpPop = document.getElementById('help-pop');
document.getElementById('btn-help').onclick = (e) => {
  e.stopPropagation();
  const willShow = !helpPop.classList.contains('show');
  helpPop.classList.toggle('show');
  if (willShow) lightPanel.classList.remove('show');
};
document.addEventListener('click', (e) => {
  if (helpPop.classList.contains('show') && !helpPop.contains(e.target)) helpPop.classList.remove('show');
});

/* ---------------- 环境与灯光面板 ---------------- */
const lightPanel = document.getElementById('light-panel');
const hourSlider = document.getElementById('lp-hour');
const hourText = document.getElementById('lp-hour-text');
const tempSlider = document.getElementById('lp-temp');
const tempText = document.getElementById('lp-temp-text');
const intSlider = document.getElementById('lp-int');
const intText = document.getElementById('lp-int-text');
const autoCheck = document.getElementById('lp-auto');

function fmtHour(h) {
  const hh = Math.floor(h) % 24;
  let mm = Math.round((h - Math.floor(h)) * 60);
  if (mm >= 60) mm = 59;
  return String(hh).padStart(2, '0') + ':' + String(mm).padStart(2, '0');
}
function syncLightUi() {
  hourSlider.value = lighting.hour.toFixed(1);
  hourText.textContent = fmtHour(lighting.hour);
  tempSlider.value = lighting.tempK;
  tempText.textContent = lighting.tempK + 'K';
  intSlider.value = Math.round(lighting.intensity * 100);
  intText.textContent = Math.round(lighting.intensity * 100) + '%';
  autoCheck.checked = lighting.auto;
}
document.getElementById('btn-light').onclick = () => {
  lightPanel.classList.toggle('show');
  if (lightPanel.classList.contains('show')) helpPop.classList.remove('show');
};
hourSlider.addEventListener('input', e => {
  lighting.hour = parseFloat(e.target.value);
  lighting.auto = false;
  const a = lightPanel.querySelector('.lp-check input');
  if (a) a.checked = false;
  syncLightUi(); updateLighting();
});
tempSlider.addEventListener('input', e => {
  lighting.tempK = parseInt(e.target.value, 10);
  syncLightUi(); updateLighting();
});
intSlider.addEventListener('input', e => {
  lighting.intensity = parseInt(e.target.value, 10) / 100;
  syncLightUi(); updateLighting();
});
autoCheck.addEventListener('change', e => { lighting.auto = e.target.checked; });
document.querySelectorAll('.lp-presets button').forEach(b => {
  b.onclick = () => {
    lighting.hour = parseFloat(b.dataset.hour);
    lighting.auto = false;
    autoCheck.checked = false;
    syncLightUi(); updateLighting();
  };
});
syncLightUi();
updateLighting();

/* ---------------- 左上角：设备运行动画开关 ---------------- */
let animEnabled = true;
try {
  if (localStorage.getItem('grain_anim') === '0') animEnabled = false;
} catch (e) { /* 忽略隐私模式下的存储异常 */ }
const animToggle = document.getElementById('anim-toggle');
const animSwitchEl = document.getElementById('anim-switch');
const animStateEl = document.getElementById('anim-state');

function syncAnimUi() {
  animToggle.checked = animEnabled;
  animSwitchEl.classList.toggle('off', !animEnabled);
  animStateEl.textContent = animEnabled ? '运行中' : '已暂停';
}
animToggle.addEventListener('change', () => {
  animEnabled = animToggle.checked;
  try { localStorage.setItem('grain_anim', animEnabled ? '1' : '0'); } catch (e) { /* ignore */ }
  syncAnimUi();
  toast(animEnabled ? '设备运转动画已开启' : '设备运转动画已暂停', 'info', 1500);
});
syncAnimUi();

window.addEventListener('keydown', e => {
  if (['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName)) return;
  if (e.key >= '1' && e.key <= '5') goView(parseInt(e.key) - 1);
  else if (e.key === 'r' || e.key === 'R') goView(0);
  else if (e.key === 'i' || e.key === 'I') { tour.active ? stopTour() : startTour(); }
  else if (e.key === 'a' || e.key === 'A') animToggle.click();
  else if (e.key === 'l' || e.key === 'L') lightPanel.classList.toggle('show');
  else if (e.key === 'Escape') document.getElementById('ip-close').onclick();
  else if (e.key === ' ') { e.preventDefault(); document.getElementById('btn-rotate').onclick(); }
});

/* ---------------- 场景数据应用（SSE / 轮询共用） ---------------- */
const syncModeEl = document.getElementById('sync-mode');
const syncModeTextEl = document.getElementById('sync-mode-text');
function setSyncMode(text, cls) {
  if (syncModeTextEl) syncModeTextEl.textContent = text; else syncModeEl.textContent = text;
  syncModeEl.className = 'sync-mode ' + (cls || '');
}

let applying = false;
let pendingData = null;

async function applySceneData(data) {
  if (!data || !data.devices) return;
  if (applying) { pendingData = data; return; }
  applying = true;
  try {
    document.getElementById('sync-time').textContent = data.server_time;

    const needRebuild = !deviceMap.size ||
      data.devices.some(d => !deviceMap.has(d.id)) ||
      [...deviceMap.keys()].some(id => !data.devices.find(d => d.id === id)) ||
      data.devices.some(d => {
        const st = deviceMap.get(d.id);
        if (!st) return false;
        return Math.abs(st.group.position.x - d.pos_x) > 0.05 ||
               Math.abs(st.group.position.z - d.pos_z) > 0.05 ||
               Math.abs(THREE.MathUtils.radToDeg(st.group.rotation.y) - (d.rotation_y || 0)) > 0.5;
      });

    if (needRebuild) {
      await buildDevices(data.devices);
      if (selectedId && deviceMap.has(selectedId)) selectDevice(selectedId, false);
    }

    data.devices.forEach(d => {
      const state = deviceMap.get(d.id);
      if (!state) return;
      state.data = d;
      if (state.status !== d.status) {
        state.status = d.status;
        applyStatus(state, 0);
      }
      if (selectedId === d.id && document.getElementById('info-panel').classList.contains('show')) {
        fillInfoPanel(d);
      }
    });
    renderDeviceList(data.devices);
  } finally {
    applying = false;
    if (pendingData) { const p = pendingData; pendingData = null; applySceneData(p); }
  }
}

/* ---------------- SSE 实时推送 + 轮询兜底 ---------------- */
let sse = null;
let sseFailures = 0;
let pollTimer = null;
let lastSceneAt = 0;

function startSSE() {
  if (!window.EventSource) { startPolling('浏览器不支持推送，已改用轮询'); return; }
  setSyncMode('连接中…', '');
  try {
    sse = new EventSource('/api/stream/scene?token=' + encodeURIComponent(Auth.token));
  } catch (e) { startPolling('推送连接失败，已改用轮询'); return; }
  sse.onopen = () => { sseFailures = 0; setSyncMode('实时', 'ok'); };
  sse.addEventListener('scene', ev => {
    try {
      const data = JSON.parse(ev.data);
      lastSceneAt = Date.now();
      setSyncMode('实时', 'ok');
      applySceneData(data);
    } catch (e) { /* 忽略单条解析错误 */ }
  });
  sse.onerror = () => {
    sseFailures++;
    setSyncMode('重连中…', 'warn');
    if (sseFailures >= 3) { stopSSE(); startPolling('推送不可用，已改用轮询'); }
  };
  setInterval(() => {
    if (sse && lastSceneAt && Date.now() - lastSceneAt > 25000) {
      stopSSE();
      startPolling('推送超时，已改用轮询');
    }
  }, 10000);
}

function stopSSE() {
  if (sse) { try { sse.close(); } catch (e) {} sse = null; }
}

function startPolling(reason) {
  if (pollTimer) return;
  setSyncMode(reason || '轮询', 'poll');
  if (reason) toast(reason, 'info', 3000);
  const run = async () => {
    try { const data = await apiGet('/api/dashboard/scene'); await applySceneData(data); }
    catch (e) { setSyncMode('连接中断', 'warn'); }
  };
  run();
  pollTimer = setInterval(run, 5000);
}

async function pullScene() {
  try { const data = await apiGet('/api/dashboard/scene'); await applySceneData(data); }
  catch (e) { toast('刷新失败：' + e.message, 'error'); }
}

/* ---------------- 渲染循环 / 设备动画 / 昼夜循环 / FPS ---------------- */
let last = performance.now(), frames = 0, fpsTimer = 0;
let lastLightUi = 0;
function animate(now) {
  requestAnimationFrame(animate);
  const t = now / 1000;
  const dt = Math.min((now - last) / 1000, 0.1);
  last = now;

  if (focusAnim) {
    focusAnim.t = Math.min(focusAnim.t + dt / 0.8, 1);
    const k = 1 - Math.pow(1 - focusAnim.t, 3);
    camera.position.lerpVectors(focusAnim.fromPos, focusAnim.toPos, k);
    controls.target.lerpVectors(focusAnim.fromTarget, focusAnim.toTarget, k);
    if (focusAnim.t >= 1) focusAnim = null;
  }
  controls.update();

  // 昼夜自动循环：时间推进 + 更新灯光/天空，节流刷新滑块显示
  if (lighting.auto) {
    lighting.hour = (lighting.hour + dt * lighting.speed) % 24;
    updateLighting();
    if (now - lastLightUi > 250) {
      lastLightUi = now;
      syncLightUi();
    }
  }

  const pulse = (Math.sin(t * 5) + 1) / 2;

  deviceMap.forEach(state => {
    if (state.status === 'warning' || state.status === 'fault' || state.selected) {
      applyStatus(state, pulse);
    }

    // 设备动画：按当前转速比例驱动，故障/停机时停止；左上角开关可整体暂停
    if (!animEnabled) return;
    const d = state.data;
    const r = d.latest_record;
    const rated = d.rated_speed || 100;
    let ratio = r ? Math.max(0, Math.min(r.speed / rated, 1.3)) : 0;
    if (state.status === 'stopped') ratio = 0;
    if (state.status === 'fault' && (!r || r.speed < 1)) ratio = 0;
    const a = state.anim;
    if (!a) return;

    a.rollers.forEach(p => { p.rotation.z -= dt * ratio * 7; });
    a.wheels.forEach(p => { p.rotation.z -= dt * ratio * 9; });

    if (a.grains.length) {
      a.grainShift = (a.grainShift + dt * ratio * 1.1) % a.beltSpan;
      a.grains.forEach(g => {
        let x = g.cx - a.grainShift;
        if (x < a.beltMinX) x += a.beltSpan;
        g.mesh.position.x = g.baseX + (x - g.cx);
      });
    }
    if (a.flow && a.flow.length) {
      const step = dt * ratio * 1.25;
      a.flow.forEach(m => {
        m.position.x -= step;
        if (m.position.x < a.beltMinX) m.position.x += a.beltSpan;
      });
    }
    if (a.buckets.length) {
      a.bucketShift = (a.bucketShift + dt * ratio * 0.85) % a.bucketSpan;
      a.buckets.forEach(bk => {
        let y = (bk.cy - a.bucketMinY + a.bucketShift) % a.bucketSpan;
        bk.mesh.position.y = (y + a.bucketMinY) - bk.cy;
      });
    }
    if (a.plows.length) {
      const wobble = Math.sin(t * 3.2 + d.id) * 0.12 * (ratio > 0 ? 1 : 0);
      a.plows.forEach(pl => { pl.position.y = wobble; });
    }
    if (a.chutes && a.chutes.length) {
      const swing = Math.sin(t * 2.4 + d.id) * 0.06 * (ratio > 0 ? 1 : 0);
      a.chutes.forEach(ch => { ch.rotation.x = swing; });
    }
  });

  // 悬停高亮框跟随设备（设备可能因数据刷新被重建）
  if (hoverHelper) {
    if (!hoveredId || !deviceMap.has(hoveredId)) {
      scene.remove(hoverHelper); hoverHelper.geometry.dispose(); hoverHelper = null;
    } else {
      const box = new THREE.Box3().setFromObject(deviceMap.get(hoveredId).group);
      hoverHelper.box.copy(box);
    }
  }

  if (composer && bloomOn) composer.render(); else renderer.render(scene, camera);
  labelRenderer.render(scene, camera);

  frames++; fpsTimer += dt;
  if (fpsTimer >= 1) {
    document.getElementById('fps').textContent = 'FPS: ' + Math.round(frames / fpsTimer);
    frames = 0; fpsTimer = 0;
  }
}

window.addEventListener('resize', () => {
  camera.aspect = wrap.clientWidth / wrap.clientHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(wrap.clientWidth, wrap.clientHeight);
  if (composer) composer.setSize(wrap.clientWidth, wrap.clientHeight);
  if (bloomPass) bloomPass.setSize(wrap.clientWidth, wrap.clientHeight);
  labelRenderer.setSize(wrap.clientWidth, wrap.clientHeight);
  if (trendChart) trendChart.resize();
});

/* ---------------- 启动 ---------------- */
(async function init() {
  try {
    const data = await apiGet('/api/dashboard/scene');
    await applySceneData(data);
    requestAnimationFrame(animate);
    // 可用 URL 参数 ?nosse=1 强制使用轮询（调试/截图/代理环境不支持 SSE 时）
    if (/[?&]nosse=1/.test(location.search)) startPolling(); else startSSE();
    toast('三维场景加载完成，共 ' + data.devices.length + ' 台设备', 'success', 2500);
  } catch (e) {
    toast('场景数据加载失败：' + e.message, 'error', 4000);
    requestAnimationFrame(animate);
    startPolling('加载失败，改用轮询');
  }
})();
