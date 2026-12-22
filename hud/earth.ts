import * as T from 'three'
import { feature } from 'topojson-client'
import type { Topology } from 'topojson-specification'
import landTopo from 'world-atlas/land-50m.json'
import { signal } from './signal'
import { core, coreImage, flatCore, TILT } from './core'
const TAU = Math.PI * 2,
  D = Math.PI / 180
export const clamp = (x: number, a: number, b: number) =>
  Math.min(b, Math.max(a, x))
export const home = () =>
  coreImage
    ? { yaw: 0, pitch: 0, scale: 1, paused: false }
    : { yaw: -1.02, pitch: 0.36, scale: 1, paused: false }
export const view = home()
export function change(dx: number, dy: number, zoom: number) {
  view.yaw += dx * 4.8
  view.pitch = clamp(view.pitch + dy * 3.5, -1.38, 1.38)
  // The core has a face, so keep it turned toward the viewer.
  if (coreImage) {
    view.yaw = clamp(view.yaw, -TILT, TILT)
    view.pitch = clamp(view.pitch, -TILT, TILT)
  }
  view.scale = clamp(view.scale * Math.exp(zoom), 0.62, 1.32)
}
function xyz(lon: number, lat: number, r = 1) {
  return new T.Vector3(
    Math.sin(lon * D) * Math.cos(lat * D) * r,
    Math.sin(lat * D) * r,
    Math.cos(lon * D) * Math.cos(lat * D) * r,
  )
}
function random(seed: number) {
  let k = seed
  return () => {
    k = (Math.imul(1664525, k) + 1013904223) >>> 0
    return k / 4294967296
  }
}
function canvas(w: number, h: number) {
  let c = document.createElement('canvas')
  c.width = w
  c.height = h
  return c
}
function atlas() {
  const rand = random(77),
    w = 2048,
    h = 1024,
    map = canvas(w, h),
    c = map.getContext('2d')!
  const topo = landTopo as unknown as Topology
  const polygons = feature(
    topo,
    topo.objects.land as import('topojson-specification').GeometryCollection,
  )
  c.fillStyle = '#fff'
  c.strokeStyle = '#fff'
  c.lineWidth = 1.15
  const path = new Path2D()
  for (const f of polygons.features) {
    const geo = f.geometry
    const poly =
      geo.type === 'Polygon'
        ? [geo.coordinates]
        : geo.type === 'MultiPolygon'
          ? geo.coordinates
          : []
    for (const shape of poly)
      for (const ring of shape) {
        ring.forEach(([lon, lat], i) =>
          path[i ? 'lineTo' : 'moveTo'](
            ((lon + 180) * w) / 360,
            ((90 - lat) * h) / 180,
          ),
        )
        path.closePath()
      }
  }
  c.fill(path, 'evenodd')
  const mask = c.getImageData(0, 0, w, h).data
  const coords: number[] = [],
    lum: number[] = []
  for (let lat = -89; lat <= 89; lat += 0.72) {
    const n = Math.round(500 * Math.cos(lat * D))
    for (let i = 0; i < n; i++) {
      const lon = (i * 360) / n - 180,
        x = Math.floor(((lon + 180) * w) / 360),
        y = Math.floor(((90 - lat) * h) / 180)
      if (mask[(y * w + x) * 4 + 3] < 90) continue
      coords.push(
        ...xyz(
          lon + (rand() - 0.5) * 0.22,
          lat + (rand() - 0.5) * 0.18,
          1.004,
        ).toArray(),
      )
      lum.push(0.32 + rand() * 0.68)
    }
  }
  c.clearRect(0, 0, w, h)
  c.stroke(path)
  return { map, coords, lum }
}
function space() {
  const c = canvas(128, 128),
    ctx = c.getContext('2d')!,
    g = ctx.createRadialGradient(64, 64, 0, 64, 64, 64)
  g.addColorStop(0, '#fff')
  g.addColorStop(0.08, '#bdffff')
  g.addColorStop(0.27, '#03fcff88')
  g.addColorStop(1, '#007fff00')
  ctx.fillStyle = g
  ctx.fillRect(0, 0, 128, 128)
  return new T.CanvasTexture(c)
}
const vertices = `
 varying vec2 vUv;
 varying vec3 objectPos;
 varying vec3 vNormal;
 void main() {
   objectPos=position;
   vUv=uv;
   vNormal=normalize(normalMatrix*normal);
   gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
 }`
const globeShader = `
 varying vec2 vUv;
 varying vec3 vNormal;
 varying vec3 objectPos;
 uniform sampler2D coast;
 void main(){
   float z=clamp(vNormal.z,0.,1.);
   float rim=pow(1.-z,2.);
   vec2 cell=vec2(vUv.x*24.,vUv.y*12.);
   vec2 edge=abs(fract(cell-.5)-.5)/max(fwidth(cell),vec2(.00001));
   float grid=1.-smoothstep(.0,.78,min(edge.x,edge.y));
   float contour=texture2D(coast,vUv).a;
   vec3 light=vec3(-.7,.8,.42);
   float sun=max(dot(vNormal,normalize(light)),0.);
   vec3 col=mix(vec3(.007,.031,.092),vec3(.01,.085,.21),sun);
   col+=vec3(.0,.4,.78)*rim+vec3(.07,.57,.65)*pow(1.-z,6.);
   col+=vec3(.0,.18,.31)*grid*(.59+.36*z);
   col+=vec3(.0,.65,.88)*contour*(.74+.3*sun);
   col+=vec3(.00,.025,.044)*step(.95,sin(gl_FragCoord.y*2.));
   gl_FragColor=vec4(col,1.);
 }`
function globe(el: HTMLCanvasElement, terrain: ReturnType<typeof atlas>) {
  const renderer = new T.WebGLRenderer({
    canvas: el,
    antialias: true,
    alpha: true,
    powerPreference: 'low-power',
  })
  const scene = new T.Scene(),
    camera = new T.OrthographicCamera(-1.63, 1.63, 1.63, -1.63, 0.01, 20)
  camera.position.z = 5
  const world = new T.Group()
  world.rotation.order = 'YXZ'
  scene.add(world)
  const axis = new T.Group()
  world.add(axis)
  const mask = new T.CanvasTexture(terrain.map)
  // Three sphere longitude zero is +X. Align its texture meridian with our +Z.
  axis.rotation.y = -Math.PI / 2
  const ball = new T.Mesh(
    new T.SphereGeometry(1, 128, 96),
    new T.ShaderMaterial({
      uniforms: { coast: { value: mask } },
      vertexShader: vertices,
      fragmentShader: globeShader,
    }),
  )
  axis.add(ball)
  const cloud = new T.BufferGeometry()
  cloud.setAttribute(
    'position',
    new T.Float32BufferAttribute(terrain.coords, 3),
  )
  cloud.setAttribute('intensity', new T.Float32BufferAttribute(terrain.lum, 1))
  const pointMat = new T.ShaderMaterial({
    uniforms: { dotSize: { value: 2 } },
    transparent: true,
    depthWrite: false,
    blending: T.AdditiveBlending,
    vertexShader: `attribute float intensity; varying float a; varying float shade; uniform float dotSize;
   void main(){
     vec3 normal=normalize(normalMatrix*position);
     shade=.5+.5*normal.y;
     a=intensity*(.5+.5*normal.z)*smoothstep(.01,.14,normal.z);
     gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
     gl_PointSize=dotSize*(.72+.56*intensity);
   }`,
    fragmentShader: `varying float a; varying float shade;
   void main(){ float m=1.-smoothstep(.1,.51,length(gl_PointCoord-.5)); gl_FragColor=vec4(mix(vec3(.0,.53,1.),vec3(.1,1.,1.),shade),a*m); }`,
  })
  world.add(new T.Points(cloud, pointMat))
  const halo = new T.Mesh(
    new T.SphereGeometry(1.15, 96, 72),
    new T.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      side: T.BackSide,
      blending: T.AdditiveBlending,
      vertexShader: vertices,
      fragmentShader: `
   varying vec3 vNormal;
   void main(){float d=sqrt(max(0.,1.-vNormal.z*vNormal.z))*1.15-1.;
     gl_FragColor=vec4(.015,.63,1.,.85*exp(-max(0.,d)*31.)*(1.-smoothstep(.085,.15,d)));}`,
    }),
  )
  world.add(halo)
  const glow = space()
  const cities = [
    [67, 24.9],
    [55.27, 25.2],
    [0, 51.5],
    [103.8, 1.35],
    [139.6, 35.6],
    [116.4, 39.9],
    [-74, 40.7],
    [-122.4, 37.8],
    [-46.6, -23.5],
    [151, -33.8],
    [31.2, 30],
    [18.4, -33.9],
    [37.6, 55.7],
    [77.2, 28.6],
    [2.4, 48.9],
    [100.5, 13.7],
  ]
  const nodes = cities.map(([x, y]) => xyz(x, y, 1.012))
  const glowMaterial = new T.SpriteMaterial({
    map: glow,
    blending: T.AdditiveBlending,
    depthWrite: false,
    transparent: true,
  })
  const pulses: { point: T.Sprite; path: T.CatmullRomCurve3 }[] = []
  for (const v of nodes) {
    const point = new T.Sprite(glowMaterial)
    point.position.copy(v)
    point.scale.setScalar(0.116)
    world.add(point)
  }
  const lineMat = new T.LineBasicMaterial({
    color: 0x32dcff,
    transparent: true,
    opacity: 0.32,
    blending: T.AdditiveBlending,
    depthWrite: false,
  })
  for (const [a, b] of [
    [0, 3],
    [0, 2],
    [0, 5],
    [13, 1],
    [2, 10],
    [10, 1],
    [10, 11],
    [2, 6],
    [6, 8],
    [6, 7],
    [7, 4],
    [3, 9],
    [3, 5],
    [4, 5],
    [12, 5],
    [12, 1],
    [14, 12],
    [4, 15],
  ]) {
    const curve = Array.from({ length: 49 }, (_, i) => {
      const t = i / 48
      return nodes[a]
        .clone()
        .lerp(nodes[b], t)
        .normalize()
        .multiplyScalar(1.01 + 0.15 * Math.sin(t * Math.PI))
    })
    world.add(new T.Line(new T.BufferGeometry().setFromPoints(curve), lineMat))
    const point = new T.Sprite(glowMaterial)
    point.scale.setScalar(0.052)
    world.add(point)
    pulses.push({ point, path: new T.CatmullRomCurve3(curve) })
  }
  let size = 0
  return {
    draw(w: number, t: number, yaw: number, pitch: number, zoom: number) {
      if (w !== size) {
        renderer.setSize(w, w, false)
        size = w
      }
      world.scale.setScalar(zoom)
      world.quaternion.setFromEuler(new T.Euler(pitch, yaw, -0.105, 'XYZ'))
      pointMat.uniforms.dotSize.value = Math.max(1.15, (w / 340) * zoom)
      pulses.forEach(({ point, path }, i) =>
        path.getPoint((t * 0.16 + i * 0.275) % 1, point.position),
      )
      renderer.render(scene, camera)
    },
    dispose() {
      scene.traverse((obj) => {
        if (
          obj instanceof T.Mesh ||
          obj instanceof T.Points ||
          obj instanceof T.Line ||
          obj instanceof T.Sprite
        ) {
          obj.geometry.dispose()
          obj.material.dispose()
        }
      })
      glow.dispose()
      mask.dispose()
      renderer.dispose()
    },
  }
}
function fallback(el: HTMLCanvasElement, terrain: ReturnType<typeof atlas>) {
  const ctx = el.getContext('2d')!
  return {
    draw(w: number, _t: number, yaw: number, pitch: number, zoom: number) {
      if (el.width !== w) {
        el.width = el.height = w
      }
      ctx.clearRect(0, 0, w, w)
      const r = (w / 3.26) * zoom,
        c = w / 2
      const g = ctx.createRadialGradient(c, c, 0, c, c, r)
      g.addColorStop(0, '#03142b')
      g.addColorStop(0.91, '#063453')
      g.addColorStop(1, '#1dddec')
      ctx.fillStyle = g
      ctx.beginPath()
      ctx.arc(c, c, r, 0, TAU)
      ctx.fill()
      const v = new T.Vector3(),
        rotation = new T.Euler(pitch, yaw, -0.105, 'XYZ'),
        m = new T.Matrix4().makeRotationFromEuler(rotation)
      ctx.fillStyle = '#22dfff'
      for (let i = 0; i < terrain.coords.length; i += 3) {
        v.fromArray(terrain.coords, i).applyMatrix4(m)
        if (v.z > 0) {
          ctx.globalAlpha = terrain.lum[i / 3]
          ctx.fillRect(c + r * v.x, c - r * v.y, w / 475, w / 475)
        }
      }
      ctx.globalAlpha = 1
    },
    dispose() {},
  }
}
function rings(ctx: CanvasRenderingContext2D, w: number, t: number) {
  ctx.clearRect(0, 0, w, w)
  ctx.save()
  ctx.translate(w / 2, w / 2)
  ctx.scale(w / 720, w / 720)
  const cyan = '#42f9ff',
    blue = '#007dff'
  const arc = (
    r: number,
    start: number,
    end: number,
    color: string,
    width: number,
  ) => {
    ctx.strokeStyle = color
    ctx.lineWidth = width
    ctx.beginPath()
    ctx.arc(0, 0, r, start, end)
    ctx.stroke()
  }
  const line = (
    r: number,
    len: number,
    a: number,
    color: string,
    width: number,
  ) => {
    const x = Math.cos(a),
      y = Math.sin(a)
    ctx.strokeStyle = color
    ctx.lineWidth = width
    ctx.beginPath()
    ctx.moveTo(x * r, y * r)
    ctx.lineTo(x * (r + len), y * (r + len))
    ctx.stroke()
  }
  arc(244, 0, TAU, '#1095dc66', 0.85)
  arc(250, 0, TAU, '#20ecff38', 0.7)
  arc(291, 0, TAU, '#128cca69', 0.9)
  arc(316, 0, TAU, '#0887bd4c', 0.8)
  for (let i = 0; i < 360; i++) {
    const a = i * D
    line(
      296,
      i % 15 === 0 ? 13 : i % 5 === 0 ? 7 : 3,
      a,
      i % 15 === 0 ? '#69faff' : i % 5 === 0 ? '#31ccdfbd' : '#2788b885',
      i % 5 === 0 ? 1.5 : 1,
    )
  }
  for (let i = 0; i < 12; i++) {
    let start = (i * TAU) / 12 + t * 0.022
    arc(
      318,
      start + 0.015,
      start + 0.38,
      i % 3 === 0 ? '#3beafd' : '#147cbc88',
      i % 3 === 0 ? 3 : 0.9,
    )
    arc(324, start + 0.1, start + 0.19, '#15b5d888', 2)
    start = (i * TAU) / 12 - t * 0.065
    arc(
      239,
      start + 0.03,
      start + 0.34,
      i % 2 === 0 ? '#06ceff99' : '#0e72feb0',
      1.5,
    )
    arc(240, start + 0.03, start + 0.076, '#a1faff', 2.5)
  }
  ctx.save()
  ctx.rotate(t * 0.035)
  for (let i = 0; i < 4; i++) {
    ctx.rotate(Math.PI / 2)
    arc(285, -0.29, 0.22, '#17afff', 1.7)
    arc(285, -0.29, -0.08, cyan, 2.4)
    ctx.fillStyle = '#88fdff'
    ctx.beginPath()
    ctx.arc(285, 0, 3.2, 0, TAU)
    ctx.fill()
  }
  ctx.restore()
  const bands = signal.spectrum
  for (let i = 0; i < 300; i++) {
    const a = (i * TAU) / 300
    const band = bands[Math.floor(Math.abs((i % 100) - 50) * 0.625)]
    const idle =
      2.8 +
      Math.pow(0.5 + 0.5 * Math.sin(5 * a + t * 1.7), 3) *
        (5 + 6 * Math.sin(a * 19 - t) ** 2) +
      4 * Math.sin(a * 73 + t) ** 2
    const height = idle + band * (16 + 21 * Math.sin(a * 22 + t) ** 2)
    line(
      259 - height * 0.28,
      height,
      a,
      i % 3 === 0 ? '#7afcff' : i % 2 === 0 ? '#00beec' : '#058eda',
      1.85,
    )
  }
  ctx.font = '11px "JetBrains Mono"'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  for (let i = 0; i < 8; i++) {
    ctx.save()
    ctx.rotate((i * Math.PI) / 4)
    ctx.fillStyle = cyan
    ctx.beginPath()
    ctx.moveTo(0, -311)
    ctx.lineTo(-4, -319)
    ctx.lineTo(4, -319)
    ctx.fill()
    if (i % 2 === 0) {
      ctx.fillStyle = '#71c9ec'
      ctx.fillText(['N', 'E', 'S', 'W'][i / 2], 0, -338)
    } else {
      line(323, 14, -Math.PI / 2, blue, 1)
    }
    ctx.restore()
  }
  ctx.restore()
}
export function mountGlobe(
  surface: HTMLCanvasElement,
  overlay: HTMLCanvasElement,
) {
  let engine: ReturnType<typeof globe>
  const gpu = surface.getContext('webgl2', {
    alpha: true,
    antialias: true,
    powerPreference: 'low-power',
  })
  if (coreImage)
    engine = gpu ? core(surface, coreImage) : flatCore(surface, coreImage)
  else engine = gpu ? globe(surface, atlas()) : fallback(surface, atlas())
  const ctx = overlay.getContext('2d')!
  let frame = 0,
    prev = 0,
    sway = 0,
    yaw = view.yaw,
    pitch = view.pitch,
    zoom = view.scale
  const run = (time: number) => {
    frame = requestAnimationFrame(run)
    if (
      time - prev < (gpu ? 24 : 40) ||
      !surface.clientWidth ||
      document.hidden
    )
      return
    const w = Math.round(
        Math.min(
          1024,
          surface.clientWidth * Math.min(1.35, window.devicePixelRatio),
        ),
      ),
      dt = Math.min(0.05, (time - prev) / 1000)
    prev = time
    if (!view.paused) {
      if (coreImage) sway += dt
      else view.yaw += dt * 0.045
    }
    if (overlay.width !== w) overlay.width = overlay.height = w
    const ease = 1 - Math.exp(-14 * dt)
    yaw += (view.yaw - yaw) * ease
    pitch += (view.pitch - pitch) * ease
    zoom += (view.scale - zoom) * ease
    signal.tick(time)
    engine.draw(
      w,
      coreImage ? sway : time / 1000,
      yaw + 0.3 * Math.sin(sway * 0.55),
      pitch + 0.13 * Math.sin(sway * 0.38),
      zoom,
    )
    rings(ctx, w, time / 1000)
  }
  frame = requestAnimationFrame(run)
  return () => {
    cancelAnimationFrame(frame)
    engine.dispose()
  }
}
