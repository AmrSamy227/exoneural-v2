import React, { useEffect, useMemo, useRef } from 'react';
import { useFrame, useThree } from '@react-three/fiber';
import * as THREE from 'three';

const NEBULA_VERTEX_SHADER = /* glsl */ `
  varying vec3 vWorldDir;
  void main() {
    vec4 worldPos = modelMatrix * vec4(position, 1.0);
    vWorldDir = normalize(position);
    gl_Position = projectionMatrix * viewMatrix * worldPos;
  }
`;

const NEBULA_FRAGMENT_SHADER = /* glsl */ `
  precision highp float;

  uniform float uTime;
  uniform vec3 uCameraOffset;
  uniform float uMotionScale;
  uniform int uOctaves;

  varying vec3 vWorldDir;

  // 3D Simplex-like hash & gradient noise (pure procedural, zero external assets)
  vec3 mod289(vec3 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }
  vec4 mod289(vec4 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }
  vec4 permute(vec4 x) { return mod289(((x * 34.0) + 1.0) * x); }
  vec4 taylorInvSqrt(vec4 r) { return 1.79284291400159 - 0.85373472095314 * r; }

  float snoise(vec3 v) {
    const vec2 C = vec2(1.0 / 6.0, 1.0 / 3.0);
    const vec4 D = vec4(0.0, 0.5, 1.0, 2.0);

    vec3 i  = floor(v + dot(v, C.yyy));
    vec3 x0 = v - i + dot(i, C.xxx);

    vec3 g = step(x0.yzx, x0.xyz);
    vec3 l = 1.0 - g;
    vec3 i1 = min(g.xyz, l.zxy);
    vec3 i2 = max(g.xyz, l.zxy);

    vec3 x1 = x0 - i1 + C.xxx;
    vec3 x2 = x0 - i2 + C.yyy;
    vec3 x3 = x0 - D.yyy;

    i = mod289(i);
    vec4 p = permute(permute(permute(
              i.z + vec4(0.0, i1.z, i2.z, 1.0))
            + i.y + vec4(0.0, i1.y, i2.y, 1.0))
            + i.x + vec4(0.0, i1.x, i2.x, 1.0));

    float n_ = 0.142857142857;
    vec3 ns = n_ * D.wyz - D.xzx;

    vec4 j = p - 49.0 * floor(p * ns.z * ns.z);
    vec4 x_ = floor(j * ns.z);
    vec4 y_ = floor(j - 7.0 * x_);

    vec4 x = x_ * ns.x + ns.yyyy;
    vec4 y = y_ * ns.x + ns.yyyy;
    vec4 h = 1.0 - abs(x) - abs(y);

    vec4 b0 = vec4(x.xy, y.xy);
    vec4 b1 = vec4(x.zw, y.zw);

    vec4 s0 = floor(b0) * 2.0 + 1.0;
    vec4 s1 = floor(b1) * 2.0 + 1.0;
    vec4 sh = -step(h, vec4(0.0));

    vec4 a0 = b0.xzyw + s0.xzyw * sh.xxyy;
    vec4 a1 = b1.xzyw + s1.xzyw * sh.zzww;

    vec3 p0 = vec3(a0.xy, h.x);
    vec3 p1 = vec3(a0.zw, h.y);
    vec3 p2 = vec3(a1.xy, h.z);
    vec3 p3 = vec3(a1.zw, h.w);

    vec4 norm = taylorInvSqrt(vec4(dot(p0, p0), dot(p1, p1), dot(p2, p2), dot(p3, p3)));
    p0 *= norm.x;
    p1 *= norm.y;
    p2 *= norm.z;
    p3 *= norm.w;

    vec4 m = max(0.6 - vec4(dot(x0, x0), dot(x1, x1), dot(x2, x2), dot(x3, x3)), 0.0);
    m = m * m;
    return 42.0 * dot(m * m, vec4(dot(p0, x0), dot(p1, x1), dot(p2, x2), dot(p3, x3)));
  }

  float fbm(vec3 p) {
    float value = 0.0;
    float amp = 0.5;
    float freq = 1.0;
    for (int i = 0; i < 6; i++) {
      if (i >= uOctaves) break;
      value += amp * (snoise(p * freq) * 0.5 + 0.5);
      freq *= 2.07;
      amp *= 0.5;
    }
    return value;
  }

  void main() {
    vec3 dir = normalize(vWorldDir + uCameraOffset * 0.0018);
    float t = uTime * 0.018 * uMotionScale;

    // Domain-warped FBM for organic, non-repetitive cosmic cloud filaments
    vec3 q = vec3(
      fbm(dir * 1.65 + vec3(0.0, t, 0.0)),
      fbm(dir * 1.65 + vec3(5.2, -t * 0.7, 1.3)),
      fbm(dir * 1.65 + vec3(-2.8, 1.7, t * 0.5))
    );

    float baseCloud = fbm(dir * 2.1 + q * 1.35 + vec3(t * 0.4, 0.0, -t * 0.3));
    float detailCloud = fbm(dir * 4.4 - q * 0.9 + vec3(-t * 0.6, t * 0.3, 0.0));

    // Restrained NASA deep-space palette: near-black, navy, deep blue, subtle violet, selective cyan
    vec3 cVoid   = vec3(0.008, 0.012, 0.031); // #020308
    vec3 cNavy   = vec3(0.024, 0.063, 0.145); // #061025
    vec3 cBlue   = vec3(0.043, 0.133, 0.282); // #0b2248
    vec3 cViolet = vec3(0.149, 0.078, 0.278); // #261447
    vec3 cCyan   = vec3(0.055, 0.420, 0.620); // selective restrained cyan

    float mask1 = smoothstep(0.32, 0.78, baseCloud);
    float mask2 = smoothstep(0.45, 0.85, detailCloud);
    float filament = pow(clamp(1.0 - abs(baseCloud - detailCloud) * 3.4, 0.0, 1.0), 2.5);

    vec3 col = mix(cVoid, cNavy, mask1);
    col = mix(col, cBlue, mask1 * mask2 * 0.75);
    col = mix(col, cViolet, smoothstep(0.42, 0.82, q.y) * 0.42);
    col += cCyan * filament * mask1 * 0.28;

    // Subtle galactic plane density falloff so clouds feel natural
    float band = exp(-abs(dir.y) * 1.85);
    col = mix(cVoid, col, 0.42 + 0.58 * band);

    gl_FragColor = vec4(col, 1.0);
  }
`;

const STAR_VERTEX_SHADER = /* glsl */ `
  attribute float aSize;
  attribute float aPhase;
  attribute float aTwinkleSpeed;
  attribute vec3 aColor;

  uniform float uTime;
  uniform float uPixelRatio;
  uniform float uMotionScale;

  varying vec3 vColor;
  varying float vAlpha;

  void main() {
    vColor = aColor;
    float twinkle = 0.78 + 0.22 * sin(uTime * aTwinkleSpeed * uMotionScale + aPhase);
    vAlpha = twinkle;

    vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);
    gl_PointSize = clamp(aSize * uPixelRatio * (180.0 / max(-mvPosition.z, 1.0)), 1.0, 10.0);
    gl_Position = projectionMatrix * mvPosition;
  }
`;

const STAR_FRAGMENT_SHADER = /* glsl */ `
  precision mediump float;
  varying vec3 vColor;
  varying float vAlpha;

  void main() {
    vec2 uv = gl_PointCoord - vec2(0.5);
    float d = length(uv);
    if (d > 0.5) discard;

    // Soft circular core + subtle halo
    float core = smoothstep(0.5, 0.0, d);
    float intensity = pow(core, 2.2);
    gl_FragColor = vec4(vColor, intensity * vAlpha);
  }
`;

const DUST_VERTEX_SHADER = /* glsl */ `
  attribute float aSize;
  attribute float aOpacity;
  attribute float aSeed;
  attribute vec3 aColor;

  uniform float uTime;
  uniform float uPixelRatio;
  uniform float uMotionScale;

  varying vec3 vColor;
  varying float vAlpha;

  void main() {
    vColor = aColor;
    float drift = uTime * 0.14 * uMotionScale;
    vec3 pos = position;
    pos.x += sin(drift * 0.35 + aSeed) * 1.4;
    pos.y += cos(drift * 0.25 + aSeed * 1.7) * 0.9;
    pos.z += sin(drift * 0.3 + aSeed * 2.3) * 1.4;

    vAlpha = aOpacity * (0.65 + 0.35 * sin(uTime * 0.4 * uMotionScale + aSeed));
    vec4 mvPosition = modelViewMatrix * vec4(pos, 1.0);
    gl_PointSize = clamp(aSize * uPixelRatio * (90.0 / max(-mvPosition.z, 1.0)), 1.0, 7.0);
    gl_Position = projectionMatrix * mvPosition;
  }
`;

const DUST_FRAGMENT_SHADER = /* glsl */ `
  precision mediump float;
  varying vec3 vColor;
  varying float vAlpha;

  void main() {
    vec2 uv = gl_PointCoord - vec2(0.5);
    float d = length(uv);
    if (d > 0.5) discard;
    float falloff = smoothstep(0.5, 0.05, d);
    gl_FragColor = vec4(vColor, falloff * falloff * vAlpha);
  }
`;

// Deterministic PRNG for reproducible procedural starfields & dust
function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

interface ProceduralNebulaProps {
  motionScale: number;
  octaves: number;
}

export const ProceduralNebula: React.FC<ProceduralNebulaProps> = ({
  motionScale,
  octaves,
}) => {
  const { camera } = useThree();

  const material = useMemo(() => {
    return new THREE.ShaderMaterial({
      vertexShader: NEBULA_VERTEX_SHADER,
      fragmentShader: NEBULA_FRAGMENT_SHADER,
      side: THREE.BackSide,
      depthWrite: false,
      uniforms: {
        uTime: { value: 0 },
        uCameraOffset: { value: new THREE.Vector3() },
        uMotionScale: { value: motionScale },
        uOctaves: { value: octaves },
      },
    });
  }, []);

  useEffect(() => {
    material.uniforms.uMotionScale.value = motionScale;
    material.uniforms.uOctaves.value = octaves;
  }, [material, motionScale, octaves]);

  useEffect(() => {
    return () => {
      material.dispose();
    };
  }, [material]);

  useFrame((_, delta) => {
    if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
    material.uniforms.uTime.value += Math.min(delta, 0.05);
    material.uniforms.uCameraOffset.value.copy(camera.position);
  });

  return (
    <mesh raycast={() => null} renderOrder={-10}>
      <sphereGeometry args={[210, 48, 32]} />
      <primitive object={material} attach="material" />
    </mesh>
  );
};

interface StarLayerProps {
  count: number;
  minRadius: number;
  maxRadius: number;
  parallaxFactor: number;
  driftSpeed: number;
  seed: number;
  motionScale: number;
}

const StarLayer: React.FC<StarLayerProps> = ({
  count,
  minRadius,
  maxRadius,
  parallaxFactor,
  driftSpeed,
  seed,
  motionScale,
}) => {
  const pointsRef = useRef<THREE.Points>(null);
  const { camera, gl } = useThree();

  const { geometry, material } = useMemo(() => {
    const rand = mulberry32(seed);
    const positions = new Float32Array(count * 3);
    const colors = new Float32Array(count * 3);
    const sizes = new Float32Array(count);
    const phases = new Float32Array(count);
    const twinkleSpeeds = new Float32Array(count);

    // Astronomical color temperatures (O/B blue-white, A/F white, G/K warm gold)
    const starPalette = [
      new THREE.Color('#dbeafe'),
      new THREE.Color('#f8fafc'),
      new THREE.Color('#fef3c7'),
      new THREE.Color('#fde68a'),
      new THREE.Color('#93c5fd'),
    ];

    for (let i = 0; i < count; i++) {
      const u = rand();
      const v = rand();
      const theta = 2 * Math.PI * u;
      const phi = Math.acos(2 * v - 1);
      const r = minRadius + rand() * (maxRadius - minRadius);

      positions[i * 3] = r * Math.sin(phi) * Math.cos(theta);
      positions[i * 3 + 1] = r * Math.cos(phi);
      positions[i * 3 + 2] = r * Math.sin(phi) * Math.sin(theta);

      const c = starPalette[Math.floor(rand() * starPalette.length)];
      const brightness = 0.55 + rand() * 0.45;
      colors[i * 3] = c.r * brightness;
      colors[i * 3 + 1] = c.g * brightness;
      colors[i * 3 + 2] = c.b * brightness;

      sizes[i] = 1.1 + Math.pow(rand(), 2.2) * 3.4;
      phases[i] = rand() * Math.PI * 2;
      twinkleSpeeds[i] = 0.6 + rand() * 1.4;
    }

    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    geo.setAttribute('aColor', new THREE.BufferAttribute(colors, 3));
    geo.setAttribute('aSize', new THREE.BufferAttribute(sizes, 1));
    geo.setAttribute('aPhase', new THREE.BufferAttribute(phases, 1));
    geo.setAttribute('aTwinkleSpeed', new THREE.BufferAttribute(twinkleSpeeds, 1));

    const mat = new THREE.ShaderMaterial({
      vertexShader: STAR_VERTEX_SHADER,
      fragmentShader: STAR_FRAGMENT_SHADER,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      uniforms: {
        uTime: { value: 0 },
        uPixelRatio: { value: Math.min(gl.getPixelRatio(), 2) },
        uMotionScale: { value: motionScale },
      },
    });

    return { geometry: geo, material: mat };
  }, [count, minRadius, maxRadius, seed, gl]);

  useEffect(() => {
    material.uniforms.uMotionScale.value = motionScale;
  }, [material, motionScale]);

  useEffect(() => {
    return () => {
      geometry.dispose();
      material.dispose();
    };
  }, [geometry, material]);

  useFrame((_, delta) => {
    if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
    const dt = Math.min(delta, 0.05);
    material.uniforms.uTime.value += dt;
    if (pointsRef.current) {
      // Subtle parallax + slow independent rotational drift per depth layer
      pointsRef.current.position.set(
        camera.position.x * parallaxFactor,
        camera.position.y * parallaxFactor,
        camera.position.z * parallaxFactor
      );
      pointsRef.current.rotation.y += dt * driftSpeed * motionScale;
    }
  });

  return (
    <points
      ref={pointsRef}
      geometry={geometry}
      material={material}
      raycast={() => null}
      frustumCulled={false}
    />
  );
};

interface ProceduralStarfieldProps {
  isLowPower: boolean;
  motionScale: number;
}

export const ProceduralStarfield: React.FC<ProceduralStarfieldProps> = ({
  isLowPower,
  motionScale,
}) => {
  const scale = isLowPower ? 0.55 : 1;
  return (
    <group>
      {/* Far background stars */}
      <StarLayer
        count={Math.round(1600 * scale)}
        minRadius={130}
        maxRadius={195}
        parallaxFactor={0.85}
        driftSpeed={0.002}
        seed={101}
        motionScale={motionScale}
      />
      {/* Mid-depth stars */}
      <StarLayer
        count={Math.round(900 * scale)}
        minRadius={85}
        maxRadius={130}
        parallaxFactor={0.45}
        driftSpeed={0.0045}
        seed={202}
        motionScale={motionScale}
      />
      {/* Near-depth sparse stars */}
      <StarLayer
        count={Math.round(350 * scale)}
        minRadius={50}
        maxRadius={85}
        parallaxFactor={0.18}
        driftSpeed={0.007}
        seed={303}
        motionScale={motionScale}
      />
    </group>
  );
};

interface CosmicDustProps {
  isLowPower: boolean;
  motionScale: number;
}

export const CosmicDust: React.FC<CosmicDustProps> = ({ isLowPower, motionScale }) => {
  const { gl } = useThree();
  const count = isLowPower ? 180 : 380;

  const { geometry, material } = useMemo(() => {
    const rand = mulberry32(909);
    const positions = new Float32Array(count * 3);
    const colors = new Float32Array(count * 3);
    const sizes = new Float32Array(count);
    const opacities = new Float32Array(count);
    const seeds = new Float32Array(count);

    const dustPalette = [
      new THREE.Color('#38bdf8'), // cyan
      new THREE.Color('#818cf8'), // soft indigo
      new THREE.Color('#a78bfa'), // violet
      new THREE.Color('#60a5fa'), // blue
    ];

    for (let i = 0; i < count; i++) {
      // Distribute in a wide volume around the systems without crowding the center
      const angle = rand() * Math.PI * 2;
      const radius = 12 + rand() * 75;
      positions[i * 3] = Math.cos(angle) * radius;
      positions[i * 3 + 1] = (rand() - 0.5) * 32;
      positions[i * 3 + 2] = Math.sin(angle) * radius;

      const c = dustPalette[Math.floor(rand() * dustPalette.length)];
      colors[i * 3] = c.r;
      colors[i * 3 + 1] = c.g;
      colors[i * 3 + 2] = c.b;

      sizes[i] = 1.6 + rand() * 2.8;
      opacities[i] = 0.08 + rand() * 0.16;
      seeds[i] = rand() * Math.PI * 2;
    }

    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    geo.setAttribute('aColor', new THREE.BufferAttribute(colors, 3));
    geo.setAttribute('aSize', new THREE.BufferAttribute(sizes, 1));
    geo.setAttribute('aOpacity', new THREE.BufferAttribute(opacities, 1));
    geo.setAttribute('aSeed', new THREE.BufferAttribute(seeds, 1));

    const mat = new THREE.ShaderMaterial({
      vertexShader: DUST_VERTEX_SHADER,
      fragmentShader: DUST_FRAGMENT_SHADER,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      uniforms: {
        uTime: { value: 0 },
        uPixelRatio: { value: Math.min(gl.getPixelRatio(), 2) },
        uMotionScale: { value: motionScale },
      },
    });

    return { geometry: geo, material: mat };
  }, [count, gl]);

  useEffect(() => {
    material.uniforms.uMotionScale.value = motionScale;
  }, [material, motionScale]);

  useEffect(() => {
    return () => {
      geometry.dispose();
      material.dispose();
    };
  }, [geometry, material]);

  useFrame((_, delta) => {
    if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
    material.uniforms.uTime.value += Math.min(delta, 0.05);
  });

  return (
    <points
      geometry={geometry}
      material={material}
      raycast={() => null}
      frustumCulled={false}
    />
  );
};

export const SpaceEnvironment: React.FC = () => {
  const { isLowPower, motionScale } = useMemo(() => {
    const mobileOrWeak =
      typeof window !== 'undefined' &&
      (window.innerWidth < 768 ||
        (typeof navigator !== 'undefined' &&
          typeof navigator.hardwareConcurrency === 'number' &&
          navigator.hardwareConcurrency <= 4));
    const reducedMotion =
      typeof window !== 'undefined' &&
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    return {
      isLowPower: mobileOrWeak,
      motionScale: reducedMotion ? 0.0 : 1.0,
    };
  }, []);

  return (
    <group name="procedural-space-environment">
      <ProceduralNebula motionScale={motionScale} octaves={isLowPower ? 3 : 5} />
      <ProceduralStarfield isLowPower={isLowPower} motionScale={motionScale} />
      <CosmicDust isLowPower={isLowPower} motionScale={motionScale} />
    </group>
  );
};

export default SpaceEnvironment;
