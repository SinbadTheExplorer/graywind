// Johnny's orb: a voice-reactive core for the call page. No model, no rig.
//
//   const orb = createOrb(renderer);
//   orb.setSize(cssWidth, cssHeight);
//   orb.setState('listening' | 'thinking' | 'speaking' | 'idle');     // what he is doing: motion
//   orb.setMood('neutral' | 'joy' | 'anger' | 'sadness' | 'fear' | 'disgust');   // how he feels: colour
//   orb.update(dt, {voice, mic, spectrum});   // levels 0..1, spectrum = analyser bytes or null
//   orb.render();
//
// Uses three.js core only (no postprocessing addons): the glow is two small
// blur passes and one composite pass written here.
import * as THREE from 'three';

const TAU = Math.PI * 2;

// A state is what he is doing: it sets the motion.
const STATES = {
  idle:      {spin: 0.10, tilt: 0.04, agit: 0.05, scale: 0.90, glow: 0.55, pull: 0.0, bloom: 0.85, spec: 0.25, wave: 0.0},
  // The three call states must read at a glance without colour (colour is mood):
  // listening is small, dim and still; thinking is the tight spinning gyroscope;
  // speaking is big, bright and carries the spectrum.
  listening: {spin: 0.14, tilt: 0.06, agit: 0.08, scale: 0.84, glow: 0.68, pull: 0.0, bloom: 0.88, spec: 0.0, wave: 0.0},
  thinking:  {spin: 1.90, tilt: 1.00, agit: 0.90, scale: 0.72, glow: 1.00, pull: 1.0, bloom: 1.05, spec: 0.0, wave: 1.0},
  speaking:  {spin: 0.50, tilt: 0.14, agit: 0.60, scale: 1.16, glow: 1.15, pull: 0.0, bloom: 1.05, spec: 1.00, wave: 0.0},
};
// A mood is how he feels: it sets the colour, and leans on the motion.
//   m* multiply or add to the state's numbers; shake = tremble, twitch = how often he glitches,
//   spike = how sharply the skin jumps with his voice, bounce = a happy pulse,
//   drift = dust falls like rain (-1) or rises like sparks (+1), flicker = his light falters.
const MOODS = {
  neutral: {main: [0.02, 0.85, 0.91], accent: [1.00, 0.165, 0.427], peak: [0.75, 0.97, 1.00], mAgit:  0.00, mSpin: 1.00, mGlow: 1.00, mScale: 1.00, shake: 0.0, twitch: 0.00, spike: 1.0, bounce: 0, drift:  0.0, flicker: 0.0},
  joy:     {main: [1.00, 0.80, 0.06], accent: [1.00, 0.42, 0.12],  peak: [1.00, 0.97, 0.72], mAgit:  0.10, mSpin: 1.35, mGlow: 1.10, mScale: 1.03, shake: 0.0, twitch: 0.00, spike: 1.0, bounce: 1, drift:  0.7, flicker: 0.0},
  anger:   {main: [1.00, 0.09, 0.07], accent: [1.00, 0.46, 0.05],  peak: [1.00, 0.74, 0.35], mAgit:  0.55, mSpin: 1.60, mGlow: 1.10, mScale: 1.05, shake: 1.0, twitch: 1.00, spike: 2.4, bounce: 0, drift:  0.0, flicker: 0.35},
  sadness: {main: [0.14, 0.36, 1.00], accent: [0.50, 0.72, 1.00],  peak: [0.70, 0.85, 1.00], mAgit: -0.08, mSpin: 0.45, mGlow: 0.80, mScale: 0.93, shake: 0.0, twitch: 0.00, spike: 0.6, bounce: 0, drift: -1.0, flicker: 0.0},
  fear:    {main: [0.62, 0.24, 1.00], accent: [0.90, 0.72, 1.00],  peak: [0.95, 0.85, 1.00], mAgit:  0.30, mSpin: 1.25, mGlow: 0.95, mScale: 0.88, shake: 0.6, twitch: 0.45, spike: 1.3, bounce: 0, drift:  0.0, flicker: 1.0},
  disgust: {main: [0.30, 0.92, 0.16], accent: [0.80, 1.00, 0.10],  peak: [0.85, 1.00, 0.60], mAgit:  0.25, mSpin: 0.70, mGlow: 0.95, mScale: 0.98, shake: 0.0, twitch: 0.15, spike: 1.0, bounce: 0, drift:  0.0, flicker: 0.0},
};
export const MOOD_NAMES = Object.keys(MOODS);
/** The mood's colour as CSS, for labels around the orb. */
export function moodColor(name){
  const c = (Object.hasOwn(MOODS, name) ? MOODS[name] : MOODS.neutral).main;
  return `rgb(${c.map(v => Math.round(Math.min(1, v*0.94 + 0.06)*255)).join(',')})`;
}

// Simplex noise by Ian McEwan, Ashima Arts (MIT licence).
const NOISE = `
vec3 mod289(vec3 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 mod289(vec4 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 permute(vec4 x){return mod289(((x*34.0)+1.0)*x);}
vec4 taylorInvSqrt(vec4 r){return 1.79284291400159-0.85373472095314*r;}
float snoise(vec3 v){
  const vec2 C=vec2(1.0/6.0,1.0/3.0); const vec4 D=vec4(0.0,0.5,1.0,2.0);
  vec3 i=floor(v+dot(v,C.yyy)); vec3 x0=v-i+dot(i,C.xxx);
  vec3 g=step(x0.yzx,x0.xyz); vec3 l=1.0-g; vec3 i1=min(g.xyz,l.zxy); vec3 i2=max(g.xyz,l.zxy);
  vec3 x1=x0-i1+C.xxx; vec3 x2=x0-i2+C.yyy; vec3 x3=x0-D.yyy;
  i=mod289(i);
  vec4 p=permute(permute(permute(i.z+vec4(0.0,i1.z,i2.z,1.0))+i.y+vec4(0.0,i1.y,i2.y,1.0))+i.x+vec4(0.0,i1.x,i2.x,1.0));
  float n_=0.142857142857; vec3 ns=n_*D.wyz-D.xzx;
  vec4 j=p-49.0*floor(p*ns.z*ns.z);
  vec4 x_=floor(j*ns.z); vec4 y_=floor(j-7.0*x_);
  vec4 x=x_*ns.x+ns.yyyy; vec4 y=y_*ns.x+ns.yyyy; vec4 h=1.0-abs(x)-abs(y);
  vec4 b0=vec4(x.xy,y.xy); vec4 b1=vec4(x.zw,y.zw);
  vec4 s0=floor(b0)*2.0+1.0; vec4 s1=floor(b1)*2.0+1.0; vec4 sh=-step(h,vec4(0.0));
  vec4 a0=b0.xzyw+s0.xzyw*sh.xxyy; vec4 a1=b1.xzyw+s1.xzyw*sh.zzww;
  vec3 p0=vec3(a0.xy,h.x); vec3 p1=vec3(a0.zw,h.y); vec3 p2=vec3(a1.xy,h.z); vec3 p3=vec3(a1.zw,h.w);
  vec4 norm=taylorInvSqrt(vec4(dot(p0,p0),dot(p1,p1),dot(p2,p2),dot(p3,p3)));
  p0*=norm.x; p1*=norm.y; p2*=norm.z; p3*=norm.w;
  vec4 m=max(0.6-vec4(dot(x0,x0),dot(x1,x1),dot(x2,x2),dot(x3,x3)),0.0); m=m*m;
  return 42.0*dot(m*m,vec4(dot(p0,x0),dot(p1,x1),dot(p2,x2),dot(p3,x3)));
}`;

// ---------------- core: a dark sphere whose skin ripples with the voice ----------------
const CORE_VERT = NOISE + `
uniform float uTime, uLevel, uAgit, uSpike;
varying vec3 vN; varying vec3 vView; varying vec3 vObj; varying float vDisp;
float disp(vec3 p){
  float n1 = snoise(p*1.25 + vec3(0.0, uTime*0.22, uTime*0.13));
  float n2 = snoise(p*2.9 + vec3(uTime*0.35, -uTime*0.21, 0.0));
  float amp = 0.06 + 0.09*uAgit + 0.16*uLevel;
  return n1*amp + n2*amp*0.45 + pow(max(n2, 0.0), 2.0)*uSpike*(uLevel*0.15 + 0.03*(uSpike - 1.0));
}
void main(){
  vec3 p = normalize(position);
  float d = disp(p);
  // The normal of the rippled surface, from two nearby points on it.
  vec3 up = abs(p.y) < 0.99 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0);
  vec3 t1 = normalize(cross(p, up)); vec3 t2 = cross(p, t1);
  vec3 p1 = normalize(p + t1*0.04); vec3 p2 = normalize(p + t2*0.04);
  vec3 q0 = p*(1.0 + d);
  vec3 n = normalize(cross(p1*(1.0 + disp(p1)) - q0, p2*(1.0 + disp(p2)) - q0));
  if (dot(n, p) < 0.0) n = -n;
  vec4 mv = modelViewMatrix * vec4(q0, 1.0);
  vN = normalMatrix * n; vView = mv.xyz; vObj = p; vDisp = d;
  gl_Position = projectionMatrix * mv;
}`;
const CORE_FRAG = NOISE + `
uniform float uTime, uLevel, uAgit, uGlow;
uniform vec3 uRim, uPeak;
varying vec3 vN; varying vec3 vView; varying vec3 vObj; varying float vDisp;
void main(){
  vec3 N = normalize(vN); vec3 V = normalize(-vView);
  float ndv = max(dot(N, V), 0.0);
  float fres = pow(1.0 - ndv, 2.2);
  float peak = smoothstep(0.04, 0.24, vDisp);
  // Thin lines of energy crawling over the skin.
  float v1 = snoise(vObj*2.2 + vec3(0.0, uTime*0.18, uTime*0.10));
  float v2 = snoise(vObj*5.0 - vec3(uTime*0.30));
  float veins = smoothstep(0.07, 0.0, abs(v1)) + smoothstep(0.05, 0.0, abs(v2))*0.5;
  vec3 body = vec3(0.012, 0.016, 0.035) + uRim*0.05*(1.0 - ndv);
  vec3 rim = mix(uRim, uPeak, peak) * fres * (1.0 + uLevel*0.9);
  vec3 lines = mix(uRim, vec3(1.0), 0.25) * veins * (0.18 + uLevel*0.75 + uAgit*0.35) * (0.35 + 0.65*ndv);
  vec3 hot = uPeak * pow(peak, 2.0) * uLevel * 0.6;
  gl_FragColor = vec4((body + rim + lines + hot) * uGlow, 1.0);
}`;

// ---------------- cage: a wire shell with a scan band running over it ----------------
const CAGE_VERT = `
uniform float uTime, uLevel, uSize;
varying float vA;
void main(){
  vec3 p = normalize(position);
  float r = length(position) * (1.0 + 0.025*sin(uTime*1.3 + p.y*4.0) + uLevel*0.10);
  float band = smoothstep(0.35, 0.0, abs(p.y - sin(uTime*0.7)*1.15));
  vA = 0.16 + band*0.85;
  vec4 mv = modelViewMatrix * vec4(p*r, 1.0);
  gl_PointSize = uSize / -mv.z;
  gl_Position = projectionMatrix * mv;
}`;
const CAGE_FRAG = `
uniform vec3 uColor; uniform float uAlpha, uPoint;
varying float vA;
void main(){
  float a = vA * uAlpha;
  if (uPoint > 0.5) { float d = length(gl_PointCoord - 0.5); a *= smoothstep(0.5, 0.1, d); }
  gl_FragColor = vec4(uColor, a);
}`;

// ---------------- rings: arcs, a tick dial and a round spectrum, drawn on flat quads ----------------
const QUAD_VERT = `
varying vec2 vUv;
void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
const RING_FRAG = `
uniform float uR0, uR1, uSegs, uDuty, uRot, uAlpha, uMode, uGain, uWave, uTime;
uniform vec3 uColor;
uniform sampler2D tSpec;
varying vec2 vUv;
const float TAU = 6.28318530718;
void main(){
  vec2 p = vUv*2.0 - 1.0;
  float r = length(p);
  float aa = fwidth(r)*1.5;
  float x = fract((atan(p.y, p.x) + uRot)/TAU);
  float s = fract(x*uSegs), idx = floor(x*uSegs);
  float w = aa/max(r, 0.001)/TAU*uSegs;          // one pixel, measured in segments
  float seg = uDuty > 0.999 ? 1.0 : smoothstep(0.0, w, s)*(1.0 - smoothstep(uDuty, uDuty + w, s));
  float top = uR1, gain = 1.0;
  if (uMode > 1.5) {            // spectrum bars, mirrored so the ring reads as designed
    float m = abs((idx + 0.5)/uSegs*2.0 - 1.0);
    float amp = texture2D(tSpec, vec2(m*0.86 + 0.02, 0.5)).r;
    float travel = 0.5 + 0.5*sin(x*TAU*3.0 - uTime*7.0);       // the "working" wave
    amp = mix(amp*uGain, travel*0.55, uWave);
    top = uR0 + (uR1 - uR0)*(0.05 + 0.95*clamp(amp, 0.0, 1.0));
    gain = 0.45 + 0.75*amp;
  } else if (uMode > 0.5) {     // dial ticks, every fifth one longer
    float major = step(mod(idx, 5.0), 0.5);
    top = mix(uR0 + (uR1 - uR0)*0.5, uR1, major);
    gain = 0.5 + 0.5*major;
  }
  float band = smoothstep(uR0 - aa, uR0, r)*(1.0 - smoothstep(top, top + aa, r));
  float a = band*seg*gain*uAlpha;
  if (a < 0.003) discard;
  gl_FragColor = vec4(uColor, a);
}`;

// ---------------- particles: a cloud that flattens into a disc while he thinks ----------------
const DUST_VERT = `
attribute vec4 aSeed;
uniform float uTime, uPhase, uPull, uLevel, uSize, uBoot, uDrift;
varying float vMix, vA;
const float TAU = 6.28318530718;
void main(){
  float rad = mix(1.42, 3.5, aSeed.x*aSeed.x);
  rad = mix(rad, 1.5 + aSeed.x*1.25, uPull);
  rad *= (1.0 + uLevel*0.20*aSeed.x) * (0.25 + 0.75*uBoot);
  float ang = aSeed.y*TAU + uPhase*(0.35 + 1.3*(1.0 - aSeed.x));
  vec3 p = vec3(cos(ang)*rad, 0.0, sin(ang)*rad);
  float inc = (aSeed.z - 0.5)*3.14159*mix(1.0, 0.16, uPull);
  float ci = cos(inc), si = sin(inc);
  p = vec3(p.x, p.y*ci - p.z*si, p.y*si + p.z*ci);
  float node = aSeed.w*TAU; float cn = cos(node), sn = sin(node);
  p = vec3(p.x*cn + p.z*sn, p.y, -p.x*sn + p.z*cn);
  p.y += sin(uTime*0.6 + aSeed.y*20.0)*0.05;
  // Drift: each mote leaves its orbit and travels straight down (rain) or up (sparks), over and over.
  float trip = fract(uTime*0.07*(0.6 + aSeed.z) + aSeed.w);
  float away = abs(uDrift);
  p.y = mix(p.y, sign(uDrift)*(trip*7.0 - 3.5), away);
  p.xz *= mix(1.0, 0.85 + 0.5*aSeed.y, away);
  vec4 mv = modelViewMatrix * vec4(p, 1.0);
  vMix = step(0.72, aSeed.w);
  vA = (0.35 + 0.65*(0.5 + 0.5*sin(uTime*(1.0 + aSeed.w*3.0) + aSeed.y*40.0))) * uBoot;
  vA *= mix(1.0, sin(trip*3.14159), away);       // fade in and out at the ends of the trip
  gl_PointSize = uSize*(0.5 + aSeed.z) / -mv.z;
  gl_Position = projectionMatrix * mv;
}`;
const DUST_FRAG = `
uniform vec3 uColA, uColB;
varying float vMix, vA;
void main(){
  float d = length(gl_PointCoord - 0.5);
  float a = smoothstep(0.5, 0.0, d);
  gl_FragColor = vec4(mix(uColA, uColB, vMix), a*a*vA*0.85);
}`;

const HALO_FRAG = `
uniform vec3 uColor; uniform float uAlpha;
varying vec2 vUv;
void main(){
  float r = length(vUv*2.0 - 1.0);
  float g = exp(-r*r*7.0)*0.55 + exp(-r*3.0)*0.10;
  gl_FragColor = vec4(uColor, g*uAlpha*smoothstep(1.0, 0.7, r));
}`;

// ---------------- screen passes ----------------
const PASS_VERT = `
varying vec2 vUv;
void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`;
const BLUR_FRAG = `
uniform sampler2D tMap; uniform vec2 uDir;
varying vec2 vUv;
void main(){
  vec3 c = texture2D(tMap, vUv).rgb*0.2270270270;
  c += (texture2D(tMap, vUv + uDir*1.3846153846).rgb + texture2D(tMap, vUv - uDir*1.3846153846).rgb)*0.3162162162;
  c += (texture2D(tMap, vUv + uDir*3.2307692308).rgb + texture2D(tMap, vUv - uDir*3.2307692308).rgb)*0.0702702703;
  gl_FragColor = vec4(c, 1.0);
}`;
const FINAL_FRAG = `
uniform sampler2D tScene, tGlowA, tGlowB;
uniform float uTime, uGlitch, uBloom, uPx;
varying vec2 vUv;
float hash(float n){ return fract(sin(n)*43758.5453123); }
float hash2(vec2 p){ return fract(sin(dot(p, vec2(12.9898, 78.233)))*43758.5453); }
void main(){
  vec2 uv = vUv;
  // Glitch: a few horizontal slices jump sideways for a moment.
  float tick = floor(uTime*24.0);
  float rows = mix(6.0, 34.0, hash(tick));
  float slice = floor(uv.y*rows);
  float on = step(0.62, hash(slice*1.7 + tick));
  uv.x += (hash(slice + tick*3.1) - 0.5)*0.14*uGlitch*on;
  vec2 dir = uv - 0.5;
  float ca = 0.0035*(0.5 + dot(dir, dir)*5.0) + uGlitch*0.012;   // colour fringing, stronger at the edges
  vec3 col = vec3(texture2D(tScene, uv + dir*ca).r, texture2D(tScene, uv).g, texture2D(tScene, uv - dir*ca).b);
  vec3 glow = texture2D(tGlowA, uv).rgb*0.60 + texture2D(tGlowB, uv).rgb*1.15;
  col += glow*uBloom;
  col += vec3(0.020, 0.024, 0.040);                               // the page's near-black
  col *= 1.0 - 0.13*step(mod(gl_FragCoord.y/uPx, 3.0), 1.0);      // scanlines
  col += (hash2(gl_FragCoord.xy + uTime) - 0.5)*0.035;            // grain
  col *= 1.0 - dot(dir, dir)*0.85;                                // vignette
  col = 1.0 - exp(-col*1.35);
  gl_FragColor = vec4(max(col, 0.0), 1.0);
}`;

const lerp = (a, b, k) => a + (b - a)*k;
const smooth = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a)/(b - a))); return t*t*(3 - 2*t); };

export function createOrb(renderer){
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 100);
  const root = new THREE.Group(); scene.add(root);
  const add = (u) => new THREE.ShaderMaterial({transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, ...u});
  const col = a => new THREE.Color(a[0], a[1], a[2]);

  // What is on screen right now; eased towards the state's targets every frame.
  const now = {};
  for (const [k, v] of Object.entries({...STATES.idle, ...MOODS.neutral})) now[k] = Array.isArray(v) ? [...v] : v;
  let target = STATES.idle, stateName = 'idle', moodTarget = MOODS.neutral, moodName = 'neutral';

  // core
  const coreU = {uTime: {value: 0}, uLevel: {value: 0}, uAgit: {value: 0}, uSpike: {value: 1}, uGlow: {value: 1}, uRim: {value: col(MOODS.neutral.main)}, uPeak: {value: col(MOODS.neutral.peak)}};
  const core = new THREE.Mesh(new THREE.IcosahedronGeometry(1, 20),
    new THREE.ShaderMaterial({uniforms: coreU, vertexShader: CORE_VERT, fragmentShader: CORE_FRAG}));
  root.add(core);

  // cage
  const cageGeo = new THREE.EdgesGeometry(new THREE.IcosahedronGeometry(1.26, 2));
  const cageU = {uTime: coreU.uTime, uLevel: coreU.uLevel, uSize: {value: 1}, uColor: {value: col(MOODS.neutral.main)}, uAlpha: {value: 0.5}, uPoint: {value: 0}};
  const cage = new THREE.Group();
  cage.add(new THREE.LineSegments(cageGeo, add({uniforms: cageU, vertexShader: CAGE_VERT, fragmentShader: CAGE_FRAG})));
  const nodeU = {...cageU, uPoint: {value: 1}, uAlpha: {value: 0.9}};
  cage.add(new THREE.Points(cageGeo, add({uniforms: nodeU, vertexShader: CAGE_VERT, fragmentShader: CAGE_FRAG})));
  root.add(cage);

  // spectrum texture (64 bins, written every frame)
  const BINS = 64;
  const specData = new Uint8Array(BINS*4), bins = new Float32Array(BINS);
  const specTex = new THREE.DataTexture(specData, BINS, 1, THREE.RGBAFormat);
  specTex.magFilter = THREE.LinearFilter; specTex.minFilter = THREE.LinearFilter; specTex.needsUpdate = true;

  // rings. Radii are in world units; the quad spans +-PLANE.
  const PLANE = 3.2, quad = new THREE.PlaneGeometry(2, 2);
  const ringDefs = [
    {mode: 0, r0: 1.500, r1: 1.530, segs: 3,   duty: 0.80, speed:  0.55, tilt: 1.15, axis: 0.0, alpha: 0.95, color: 'main'},
    {mode: 1, r0: 1.640, r1: 1.740, segs: 120, duty: 0.22, speed: -0.30, tilt: 1.00, axis: 2.1, alpha: 0.75, color: 'main'},
    {mode: 2, r0: 1.900, r1: 2.520, segs: 96,  duty: 0.55, speed:  0.00, tilt: 0.00, axis: 0.0, alpha: 0.95, color: 'main'},
    {mode: 0, r0: 1.838, r1: 1.846, segs: 1,   duty: 1.00, speed:  0.00, tilt: 0.00, axis: 0.0, alpha: 0.35, color: 'accent'},
    {mode: 0, r0: 2.680, r1: 2.700, segs: 2,   duty: 0.28, speed: -0.85, tilt: 1.30, axis: 4.2, alpha: 0.80, color: 'accent'},
  ];
  const ringU = d => ({uR0: {value: d.r0/PLANE}, uR1: {value: d.r1/PLANE}, uSegs: {value: d.segs}, uDuty: {value: d.duty},
    uRot: {value: 0}, uAlpha: {value: d.alpha}, uMode: {value: d.mode}, uGain: {value: 1}, uWave: {value: 0},
    uTime: coreU.uTime, uColor: {value: col(MOODS.neutral.main)}, tSpec: {value: specTex}});
  const ringMesh = u => { const m = new THREE.Mesh(quad, add({uniforms: u, vertexShader: QUAD_VERT, fragmentShader: RING_FRAG, side: THREE.DoubleSide}));
    m.scale.setScalar(PLANE); return m; };
  const rings = ringDefs.map(d => { const u = ringU(d), mesh = ringMesh(u); root.add(mesh); return {d, u, mesh, rot: Math.random()*TAU}; });

  // shockwaves: thin rings that fly out on a syllable, or fall in when he hears you
  const waves = Array.from({length: 5}, () => {
    const u = ringU({mode: 0, r0: 1, r1: 1.01, segs: 1, duty: 1, alpha: 0});
    const mesh = ringMesh(u); mesh.visible = false; root.add(mesh);
    return {u, mesh, t: 1, inward: false, power: 0};
  });
  let waveCooldown = 0, slowLevel = 0;
  function emitWave(inward, power){
    const w = waves.find(x => x.t >= 1) || waves[0];
    w.t = 0; w.inward = inward; w.power = power; w.mesh.visible = true;
  }

  // dust
  const COUNT = 720, seeds = new Float32Array(COUNT*4);
  for (let i = 0; i < seeds.length; i++) seeds[i] = Math.random();
  const dustGeo = new THREE.BufferGeometry();
  dustGeo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(COUNT*3), 3));
  dustGeo.setAttribute('aSeed', new THREE.BufferAttribute(seeds, 4));
  const dustU = {uTime: coreU.uTime, uPhase: {value: 0}, uPull: {value: 0}, uLevel: coreU.uLevel, uSize: {value: 1}, uBoot: {value: 1}, uDrift: {value: 0},
    uColA: {value: col(MOODS.neutral.main)}, uColB: {value: col(MOODS.neutral.accent)}};
  const dust = new THREE.Points(dustGeo, add({uniforms: dustU, vertexShader: DUST_VERT, fragmentShader: DUST_FRAG}));
  dust.frustumCulled = false; root.add(dust);

  // halo: a soft light behind the core, so its dark body reads as a silhouette
  const haloU = {uColor: {value: col(MOODS.neutral.main)}, uAlpha: {value: 0.5}};
  const halo = new THREE.Mesh(quad, add({uniforms: haloU, vertexShader: QUAD_VERT, fragmentShader: HALO_FRAG}));
  halo.scale.setScalar(4.2); scene.add(halo);

  // screen passes
  const tri = new THREE.BufferGeometry();
  tri.setAttribute('position', new THREE.BufferAttribute(new Float32Array([-1, -1, 0, 3, -1, 0, -1, 3, 0]), 3));
  tri.setAttribute('uv', new THREE.BufferAttribute(new Float32Array([0, 0, 2, 0, 0, 2]), 2));
  const blurU = {tMap: {value: null}, uDir: {value: new THREE.Vector2()}};
  const blurMat = new THREE.ShaderMaterial({uniforms: blurU, vertexShader: PASS_VERT, fragmentShader: BLUR_FRAG, depthTest: false, depthWrite: false});
  const finalU = {tScene: {value: null}, tGlowA: {value: null}, tGlowB: {value: null}, uTime: coreU.uTime, uGlitch: {value: 0}, uBloom: {value: 1}, uPx: {value: 1}};
  const finalMat = new THREE.ShaderMaterial({uniforms: finalU, vertexShader: PASS_VERT, fragmentShader: FINAL_FRAG, depthTest: false, depthWrite: false});
  const passMesh = new THREE.Mesh(tri, blurMat); passMesh.frustumCulled = false;
  const passScene = new THREE.Scene(); passScene.add(passMesh);
  const passCam = new THREE.Camera();
  const rtOpts = {depthBuffer: false, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter};
  const rt = {scene: null, a1: null, b1: null, a2: null, b2: null};
  let pxW = 2, pxH = 2, camDist = 12, yOff = 0;

  let cssW = 0, cssH = 0;
  function setSize(w, h){
    if (!(w >= 2 && h >= 2)) return;      // a page measured before layout: wait for a real size
    cssW = w; cssH = h;
    const dpr = renderer.getPixelRatio();
    pxW = Math.max(2, Math.round(w*dpr)); pxH = Math.max(2, Math.round(h*dpr));
    for (const k in rt) if (rt[k]) rt[k].dispose();
    const samples = renderer.capabilities.isWebGL2 ? (dpr >= 2 ? 2 : 4) : 0;
    rt.scene = new THREE.WebGLRenderTarget(pxW, pxH, {...rtOpts, depthBuffer: true, samples});
    const q = (d) => new THREE.WebGLRenderTarget(Math.max(2, pxW >> d), Math.max(2, pxH >> d), rtOpts);
    rt.a1 = q(2); rt.b1 = q(2); rt.a2 = q(3); rt.b2 = q(3);
    // Fit the widest ring across a phone held upright, and leave room for the buttons on a wide screen.
    const tanH = Math.tan(THREE.MathUtils.degToRad(camera.fov/2)), aspect = w/h;
    camera.aspect = aspect;
    camDist = Math.max(3.95/tanH, 2.85/(tanH*aspect));
    yOff = 0.05*2*camDist*tanH;          // sit a little above the middle, clear of the caption
    camera.updateProjectionMatrix();
    const projScale = pxH/(2*tanH);
    dustU.uSize.value = 0.045*projScale; cageU.uSize.value = 0.05*projScale; nodeU.uSize.value = 0.05*projScale;
    finalU.uPx.value = dpr;
  }

  function setState(name){
    if (!Object.hasOwn(STATES, name) || name === stateName) return;
    stateName = name; target = STATES[name];
    glitch(name === 'thinking' ? 0.55 : 0.4);
  }
  function setMood(name){
    if (!Object.hasOwn(MOODS, name) || name === moodName) return;
    moodName = name; moodTarget = MOODS[name];
    glitch(0.5);
  }
  function glitch(amount = 1){ finalU.uGlitch.value = Math.max(finalU.uGlitch.value, amount); }
  let bootT = 1;
  function boot(){ bootT = 0; glitch(1); }

  let time = 0, level = 0, phase = 0, nextTwitch = 5, flickerT = 0, flickerDip = 0;
  const tiltAxis = new THREE.Vector3(), qTilt = new THREE.Quaternion(), toCam = new THREE.Vector3();

  function update(dt, input = {}){
    dt = Math.min(dt, 0.1); time += dt;
    const k = 1 - Math.exp(-dt*4.5);
    for (const key in now) {
      const t = key in target ? target[key] : moodTarget[key];
      if (Array.isArray(t)) for (let i = 0; i < 3; i++) now[key][i] = lerp(now[key][i], t[i], k);
      else now[key] = lerp(now[key], t, k);
    }
    const agit = Math.max(0, now.agit + now.mAgit), spin = now.spin*now.mSpin;
    // a faltering light: every so often it dips for a few frames
    flickerT -= dt;
    if (flickerT <= 0) { flickerT = 0.05 + Math.random()*0.09; flickerDip = Math.random() < 0.3 ? 0.35 + Math.random()*0.4 : 0; }
    const glow = now.glow*now.mGlow*(1 - now.flicker*flickerDip), scl = now.scale*now.mScale;
    bootT = Math.min(1, bootT + dt/1.4);
    const bootEase = 1 - Math.pow(1 - bootT, 3);

    // One level drives the whole thing: his voice, or (more gently) yours while he listens.
    const voice = input.voice || 0, mic = input.mic || 0;
    const raw = Math.min(1, Math.max(voice, mic*0.6));
    level += (raw - level)*(1 - Math.exp(-dt*(raw > level ? 30 : 7)));
    slowLevel += (level - slowLevel)*(1 - Math.exp(-dt*2.5));
    waveCooldown -= dt;
    if (level - slowLevel > 0.16 && waveCooldown <= 0 && stateName !== 'thinking') {
      emitWave(mic*0.6 > voice, Math.min(1, 0.5 + level)); waveCooldown = 0.26;
    }

    // spectrum: real bins when given, otherwise shaped from the level
    const src = input.spectrum;
    for (let i = 0; i < BINS; i++) {
      let v;
      if (src && src.length) {
        const j = Math.floor(i/BINS*Math.min(src.length, 160));
        v = Math.max(src[j], src[Math.min(src.length - 1, j + 1)])/255;
      } else {
        v = level*Math.exp(-i/26)*(0.55 + 0.45*Math.sin(time*(5 + i*0.37) + i*1.7));
      }
      bins[i] += (v - bins[i])*(1 - Math.exp(-dt*(v > bins[i] ? 40 : 9)));
      specData[i*4] = Math.min(255, bins[i]*255);
    }
    specTex.needsUpdate = true;

    // core
    coreU.uTime.value = time; coreU.uLevel.value = level; coreU.uAgit.value = agit; coreU.uSpike.value = now.spike;
    coreU.uGlow.value = glow*bootEase;
    coreU.uRim.value.fromArray(now.main); coreU.uPeak.value.fromArray(now.peak);
    const breathe = 1 + 0.015*Math.sin(time*1.4) + now.bounce*0.045*Math.abs(Math.sin(time*4.4));
    core.scale.setScalar(scl*breathe*(0.2 + 0.8*bootEase)*(1 + level*0.05));
    // tremble: constant when afraid, with the voice when angry
    const tremble = now.shake*(0.35 + level*1.2)*0.06;
    root.position.set((Math.random() - 0.5)*tremble, (Math.random() - 0.5)*tremble, 0);
    core.rotation.y += dt*0.12; core.rotation.x = 0.2*Math.sin(time*0.17);

    // cage
    cage.rotation.y -= dt*(0.10 + 0.35*spin); cage.rotation.z = 0.25*Math.sin(time*0.23);
    cage.scale.setScalar(scl*(0.2 + 0.8*bootEase));
    cageU.uColor.value.fromArray(now.main); nodeU.uColor.value.fromArray(now.accent);
    cageU.uAlpha.value = 0.5*bootEase; nodeU.uAlpha.value = 0.9*bootEase;

    // rings: flat to the viewer when calm, a spinning gyroscope when he thinks
    phase += dt*spin;
    rings.forEach((r, i) => {
      const d = r.d;
      r.rot += dt*d.speed*(0.6 + spin*1.4);
      r.u.uRot.value = r.rot;
      r.u.uColor.value.fromArray(now[d.color]);
      r.u.uAlpha.value = d.alpha*smooth(0.12 + i*0.13, 0.42 + i*0.13, bootT);
      if (d.mode === 2) { r.u.uGain.value = 1.15*now.spec; r.u.uWave.value = now.wave; r.u.uRot.value = -Math.PI/2; }
      const a = d.axis + phase*0.45;
      tiltAxis.set(Math.cos(a), Math.sin(a), 0);
      const angle = d.tilt*now.tilt + (d.tilt ? 0.05*Math.sin(time*0.7 + i) : 0);
      r.mesh.quaternion.copy(qTilt.setFromAxisAngle(tiltAxis, angle));
    });

    // shockwaves
    for (const w of waves) {
      if (w.t >= 1) { w.mesh.visible = false; continue; }
      w.t = Math.min(1, w.t + dt/(w.inward ? 0.7 : 0.9));
      const e = w.inward ? w.t*w.t : 1 - Math.pow(1 - w.t, 2.4);
      const r = w.inward ? lerp(2.9, 1.25, e) : lerp(1.3, 3.1, e);
      w.u.uR0.value = r/PLANE; w.u.uR1.value = (r + 0.016)/PLANE;
      w.u.uAlpha.value = Math.pow(1 - w.t, 1.6)*0.85*w.power;
      w.u.uColor.value.fromArray(w.inward ? now.main : now.accent);
    }

    // dust
    dustU.uPhase.value += dt*(0.25 + 1.6*spin);
    dustU.uPull.value = now.pull; dustU.uBoot.value = bootEase;
    dustU.uDrift.value = now.drift*(1 - now.pull);     // thinking gathers the dust back into its disc
    dustU.uColA.value.fromArray(now.main); dustU.uColB.value.fromArray(now.accent);

    // camera: a slow drift, so the rings show their depth
    camera.position.set(Math.sin(time*0.21)*0.9, -yOff + Math.sin(time*0.16)*0.5, camDist);
    camera.lookAt(0, -yOff, 0);
    camera.updateMatrixWorld();
    toCam.copy(camera.position).normalize();
    halo.position.copy(toCam).multiplyScalar(-1.5);
    halo.quaternion.copy(camera.quaternion);
    haloU.uColor.value.fromArray(now.main);
    haloU.uAlpha.value = (0.34 + level*0.40)*glow*bootEase;

    // glitch decays fast; now and then he twitches on his own
    finalU.uGlitch.value *= Math.exp(-dt*7.5);
    if (finalU.uGlitch.value < 0.004) finalU.uGlitch.value = 0;
    nextTwitch -= dt;
    if (nextTwitch <= 0) { glitch(0.22 + 0.3*now.twitch); nextTwitch = (5 + Math.random()*9)/(1 + now.twitch*9); }
    finalU.uBloom.value = now.bloom*(0.9 + level*0.3);
  }

  const size = new THREE.Vector2();
  function blur(from, to, x, y){
    blurU.tMap.value = from.texture; blurU.uDir.value.set(x/from.width, y/from.height);
    renderer.setRenderTarget(to); renderer.render(passScene, passCam);
  }
  function render(){
    renderer.getSize(size);
    if (size.x !== cssW || size.y !== cssH) setSize(size.x, size.y);   // follows the canvas if nobody told us
    if (!rt.scene) return;
    renderer.setRenderTarget(rt.scene);
    renderer.setClearColor(0x000000, 1); renderer.clear();
    renderer.render(scene, camera);
    passMesh.material = blurMat;
    blur(rt.scene, rt.a1, 2, 0); blur(rt.a1, rt.b1, 0, 1);      // tight glow
    blur(rt.b1, rt.a2, 2, 0);    blur(rt.a2, rt.b2, 0, 2);      // wide glow
    blur(rt.b2, rt.a2, 2, 0);    blur(rt.a2, rt.b2, 0, 2);
    finalU.tScene.value = rt.scene.texture; finalU.tGlowA.value = rt.b1.texture; finalU.tGlowB.value = rt.b2.texture;
    passMesh.material = finalMat;
    renderer.setRenderTarget(null); renderer.render(passScene, passCam);
  }
  function dispose(){
    for (const k in rt) if (rt[k]) rt[k].dispose();
    scene.traverse(o => { if (o.geometry) o.geometry.dispose(); if (o.material) o.material.dispose(); });
    tri.dispose(); blurMat.dispose(); finalMat.dispose(); specTex.dispose();
  }

  return {setSize, setState, setMood, update, render, glitch, boot, dispose,
    get state(){ return stateName; }, get mood(){ return moodName; }, get level(){ return level; }};
}
