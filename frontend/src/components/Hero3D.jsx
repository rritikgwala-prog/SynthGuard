import { useEffect, useRef } from 'react';
import * as THREE from 'three';

// A wireframe "specimen" that a scan plane sweeps over.
// Points the scan passes over reveal flagged (synthetic) regions in red.
const ICE = new THREE.Color('#7FE3FF');

function buildSpecimen() {
  const geo = new THREE.IcosahedronGeometry(1.3, 3);
  const p = geo.attributes.position;
  const v = new THREE.Vector3();
  for (let i = 0; i < p.count; i++) {
    v.fromBufferAttribute(p, i);
    const bump =
      0.07 * Math.sin(v.x * 4.1 + v.y * 2.3) +
      0.05 * Math.sin(v.y * 6.2 - v.z * 3.7) +
      0.04 * Math.cos(v.z * 5.1 + v.x * 1.9);
    v.multiplyScalar(1 + bump);
    v.y *= 1.18;
    v.z *= 0.88;
    p.setXYZ(i, v.x, v.y, v.z);
  }
  geo.computeVertexNormals();
  return geo;
}

const pointVert = /* glsl */ `
  uniform float uScan; uniform float uPx;
  attribute float aFlag;
  varying float vGlow; varying float vFlag; varying float vSeen;
  void main() {
    float d = abs(position.y - uScan);
    vGlow = smoothstep(0.28, 0.0, d);
    vSeen = step(uScan, position.y);          // already passed by the scan
    vFlag = aFlag;
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    float size = 4.2 + vGlow * 8.0 + aFlag * vSeen * 6.0;
    gl_PointSize = size * uPx * (4.0 / -mv.z);
    gl_Position = projectionMatrix * mv;
  }`;
const pointFrag = /* glsl */ `
  uniform vec3 uIce; uniform vec3 uSignal;
  varying float vGlow; varying float vFlag; varying float vSeen;
  void main() {
    float r = length(gl_PointCoord - 0.5);
    if (r > 0.5) discard;
    float flagged = vFlag * vSeen;
    vec3 col = mix(uIce, uSignal, max(flagged, vGlow * vFlag));
    float a = (0.35 + vGlow * 0.65 + flagged * 0.6) * smoothstep(0.5, 0.15, r);
    gl_FragColor = vec4(col, a);
  }`;

export default function Hero3D({ className = '' }) {
  const mountRef = useRef(null);

  useEffect(() => {
    const el = mountRef.current;
    if (!el) return;
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
    } catch {
      return; // no WebGL: the page still works, just without the 3D object
    }
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    renderer.setPixelRatio(dpr);
    el.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 50);
    camera.position.set(0, 0, 6);

    const group = new THREE.Group();
    scene.add(group);

    const geo = buildSpecimen();
    const wire = new THREE.LineSegments(
      new THREE.WireframeGeometry(geo),
      new THREE.LineBasicMaterial({ color: ICE, transparent: true, opacity: 0.24 })
    );
    group.add(wire);

    const flags = new Float32Array(geo.attributes.position.count);
    for (let i = 0; i < flags.length; i++) {
      const x = geo.attributes.position.getX(i);
      const y = geo.attributes.position.getY(i);
      // clustered patches (not random noise) so it reads like detected regions
      flags[i] = Math.sin(x * 5 + 1.3) * Math.cos(y * 4 - 0.7) > 0.72 ? 1 : 0;
    }
    const ptsGeo = geo.clone();
    ptsGeo.setAttribute('aFlag', new THREE.BufferAttribute(flags, 1));
    const ptsMat = new THREE.ShaderMaterial({
      vertexShader: pointVert,
      fragmentShader: pointFrag,
      transparent: true,
      depthWrite: false,
      uniforms: {
        uScan: { value: 1.6 },
        uPx: { value: dpr },
        uIce: { value: ICE },
        uSignal: { value: new THREE.Color('#FF4D5E') },
      },
    });
    group.add(new THREE.Points(ptsGeo, ptsMat));

    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(1, 0.006, 8, 160),
      new THREE.MeshBasicMaterial({ color: '#BFF3FF', transparent: true, opacity: 0.9 })
    );
    ring.rotation.x = Math.PI / 2;
    group.add(ring);

    const dust = new THREE.Points(
      new THREE.BufferGeometry().setAttribute(
        'position',
        new THREE.BufferAttribute(
          Float32Array.from({ length: 450 }, () => (Math.random() - 0.5) * 11),
          3
        )
      ),
      new THREE.PointsMaterial({ color: '#6B7A8E', size: 0.025, transparent: true, opacity: 0.55 })
    );
    scene.add(dust);

    const resize = () => {
      const w = el.clientWidth || 1;
      const h = el.clientHeight || 1;
      renderer.setSize(w, h, false);
      renderer.domElement.style.width = '100%';
      renderer.domElement.style.height = '100%';
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    };
    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(el);

    const target = { x: 0, y: 0 };
    const onMove = (e) => {
      const r = el.getBoundingClientRect();
      target.x = ((e.clientX - r.left) / r.width - 0.5) * 0.6;
      target.y = ((e.clientY - r.top) / r.height - 0.5) * 0.4;
    };
    window.addEventListener('pointermove', onMove);

    const SCAN_TOP = 1.6, SCAN_BOTTOM = -1.6, PERIOD = 5.5;
    const clock = new THREE.Clock();
    let raf;
    const frame = () => {
      const t = reduce ? 2.6 : clock.getElapsedTime();
      const k = (t % PERIOD) / PERIOD;                 // 0..1 sweep, then restart at the top
      const y = SCAN_TOP + (SCAN_BOTTOM - SCAN_TOP) * k;
      ptsMat.uniforms.uScan.value = y;
      const rr = Math.sqrt(Math.max(0.05, 1.3 * 1.3 - (y / 1.18) ** 2)) * 1.12;
      ring.position.y = y;
      ring.scale.set(rr, rr, 1);
      ring.material.opacity = 0.35 + 0.55 * Math.sin(Math.PI * k);
      if (!reduce) {
        group.rotation.y = t * 0.22 + target.x;
        group.rotation.x += (target.y * 0.5 - group.rotation.x) * 0.05;
        dust.rotation.y = t * 0.02;
      } else {
        group.rotation.y = 0.5;
      }
      renderer.render(scene, camera);
      if (!reduce) raf = requestAnimationFrame(frame);
    };
    frame();

    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener('pointermove', onMove);
      ro.disconnect();
      geo.dispose(); ptsGeo.dispose(); ptsMat.dispose(); wire.geometry.dispose();
      ring.geometry.dispose(); dust.geometry.dispose();
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, []);

  return <div ref={mountRef} className={className} role="img" aria-label="3D wireframe specimen being scanned for synthetic regions" />;
}
