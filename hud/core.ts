import * as T from 'three'
import { signal } from './signal'

// Optional personal artwork. Drop a square core.png, core.jpg or core.webp into
// hud/local and rebuild. The folder is ignored by git. Without it the HUD shows Earth.
const found = Object.values(
  import.meta.glob<string>('./local/core.{png,jpg,webp}', {
    eager: true,
    query: '?inline',
    import: 'default',
  }),
)
export const coreImage: string | undefined = found[0]
export const TILT = 1.05

const common = `
 uniform sampler2D art;
 uniform float time;
 uniform float level;
 vec2 turn(vec2 p,float a){float c=cos(a),s=sin(a);return mat2(c,-s,s,c)*p;}
 // The outer collar spins around a still center, so only it is resampled.
 vec3 sampleArt(vec2 p){
   float r=length(p);
   vec3 still=texture2D(art,p*.5+.5).rgb;
   vec3 spun=texture2D(art,turn(p,time*.12)*.5+.5).rgb;
   return mix(still,spun,smoothstep(.775,.8,r));
 }`
const reliefVertex = `
 ${common}
 uniform float depth;
 varying vec2 p;
 void main(){
   p=position.xy;
   vec3 c=textureLod(art,p*.5+.5,3.).rgb;
   float h=dot(c,vec3(.25,.45,.3))*(1.-smoothstep(.72,.8,length(p)));
   float collar=smoothstep(.76,.82,length(p))*.12;
   vec3 q=vec3(p,(h*.2+collar)*depth-.08);
   gl_Position=projectionMatrix*modelViewMatrix*vec4(q,1.);
 }`
const reliefFragment = `
 ${common}
 uniform float gain;
 varying vec2 p;
 void main(){
   float r=length(p);
   float cut=1.-smoothstep(.925,.955,r);
   if(cut<=0.) discard;
   vec3 c=sampleArt(p);
   float lum=dot(c,vec3(.25,.5,.25));
   vec3 tint=mix(vec3(0.,.36,1.),vec3(.5,.9,1.),smoothstep(.1,.85,lum))*lum*1.25;
   c=mix(c,tint,.5)*vec3(1.,.95,1.12);
   float lines=.84+.16*sin(gl_FragCoord.y*2.1);
   float sweep=exp(-pow((p.y-(1.3-mod(time*.42,2.6)))*13.,2.));
   float pulse=1.+.07*sin(time*2.1)+level*.75*(1.-smoothstep(.1,.95,r));
   c=c*lines*pulse+c*sweep*.55+vec3(0.,.1,.16)*sweep*.5;
   float a=clamp(lum*1.5+.1,0.,1.)*cut*gain;
   gl_FragColor=vec4(c*gain*cut,a);
 }`

export function core(el: HTMLCanvasElement, image: string) {
  const renderer = new T.WebGLRenderer({
    canvas: el,
    antialias: true,
    alpha: true,
    powerPreference: 'low-power',
  })
  const scene = new T.Scene(),
    camera = new T.PerspectiveCamera(30, 1, 0.1, 20)
  camera.position.z = 1.63 / Math.tan((15 * Math.PI) / 180)
  const world = new T.Group()
  scene.add(world)
  const art = new T.TextureLoader().load(image)
  art.anisotropy = 4
  const time = { value: 0 },
    level = { value: 0 }
  const disc = new T.PlaneGeometry(2, 2, 160, 160)
  const materials: T.ShaderMaterial[] = []
  // Ghost slices behind the face give the projection thickness when it tilts.
  const slices = [
    [-0.3, 0.09, 0.2],
    [-0.22, 0.12, 0.4],
    [-0.14, 0.17, 0.6],
    [-0.07, 0.25, 0.8],
    [0, 1, 1],
  ]
  slices.forEach(([z, gain, depth], i) => {
    const material = new T.ShaderMaterial({
      uniforms: {
        art: { value: art },
        time,
        level,
        gain: { value: gain },
        depth: { value: depth },
      },
      vertexShader: reliefVertex,
      fragmentShader: reliefFragment,
      transparent: true,
      depthWrite: false,
      depthTest: false,
      side: T.DoubleSide,
      blending: i === slices.length - 1 ? T.NormalBlending : T.AdditiveBlending,
    })
    materials.push(material)
    const mesh = new T.Mesh(disc, material)
    mesh.position.z = z
    mesh.renderOrder = i
    world.add(mesh)
  })
  // Motes drift out of the face and orbit it.
  const count = 260,
    seed = new Float32Array(count * 3)
  for (let i = 0; i < count * 3; i++)
    seed[i] = Math.abs(Math.sin(i * 127.1 + 3.7) * 43758.5453) % 1
  const cloud = new T.BufferGeometry()
  cloud.setAttribute('position', new T.BufferAttribute(seed, 3))
  const dot = { value: 3 }
  const motes = new T.ShaderMaterial({
    uniforms: { time, level, dot },
    transparent: true,
    depthWrite: false,
    depthTest: false,
    blending: T.AdditiveBlending,
    vertexShader: `uniform float time; uniform float dot; varying float a;
   void main(){
     float life=fract(position.z+time*.07*(.5+position.x));
     float angle=position.x*6.2832+time*(.08+.1*position.y);
     float r=.15+.85*sqrt(position.y);
     a=sin(life*3.1416)*.75;
     gl_Position=projectionMatrix*modelViewMatrix*vec4(cos(angle)*r,sin(angle)*r,.02+life*.6,1.);
     gl_PointSize=dot*(.5+position.y);
   }`,
    fragmentShader: `varying float a;
   void main(){float m=1.-smoothstep(.05,.5,length(gl_PointCoord-.5));gl_FragColor=vec4(.35,.95,1.,a*m);}`,
  })
  materials.push(motes)
  const points = new T.Points(cloud, motes)
  points.renderOrder = 9
  points.frustumCulled = false
  world.add(points)
  let size = 0
  return {
    draw(w: number, t: number, yaw: number, pitch: number, zoom: number) {
      if (w !== size) {
        renderer.setSize(w, w, false)
        size = w
      }
      let sum = 0
      for (const band of signal.spectrum) sum += band
      time.value = t
      level.value = Math.min(1, sum / 12)
      dot.value = Math.max(2, (w / 170) * zoom)
      world.scale.setScalar(zoom * 1.16)
      world.rotation.set(pitch, yaw, 0, 'XYZ')
      renderer.render(scene, camera)
    },
    dispose() {
      disc.dispose()
      cloud.dispose()
      materials.forEach((m) => m.dispose())
      art.dispose()
      renderer.dispose()
    },
  }
}

export function flatCore(el: HTMLCanvasElement, image: string) {
  const ctx = el.getContext('2d')!,
    picture = new Image()
  picture.src = image
  return {
    draw(w: number, _t: number, _yaw: number, _pitch: number, zoom: number) {
      if (el.width !== w) el.width = el.height = w
      ctx.clearRect(0, 0, w, w)
      const r = (w / 3.26) * zoom
      ctx.save()
      ctx.beginPath()
      ctx.arc(w / 2, w / 2, r * 0.94, 0, Math.PI * 2)
      ctx.clip()
      if (picture.complete && picture.naturalWidth)
        ctx.drawImage(picture, w / 2 - r, w / 2 - r, r * 2, r * 2)
      ctx.restore()
    },
    dispose() {},
  }
}
