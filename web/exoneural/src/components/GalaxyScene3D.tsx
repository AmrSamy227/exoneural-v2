import React, { Component, Suspense, useEffect, useMemo, useRef, useState } from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { Html, Line, OrbitControls, useGLTF } from '@react-three/drei';
import * as THREE from 'three';
import gsap from 'gsap';
import type { StellarTargetGroup } from '../types/analysis';
import SpaceEnvironment from './SpaceEnvironment';

export interface Selected3DObject {
  kind: 'star' | 'planet';
  targetKey: string;
  planetName?: string;
}

interface GalaxyScene3DProps {
  targets: StellarTargetGroup[];
  selected: Selected3DObject | null;
  onSelect: (sel: Selected3DObject) => void;
  resetSignal: number;
}

export const STAR_MODEL_URL = '/models/sun_model.glb';

const fallbackTextureCache = new Map<
  string,
  { map: THREE.CanvasTexture; bumpMap: THREE.CanvasTexture }
>();

function getFallbackPlanetTextures(seedKey: string) {
  const cached = fallbackTextureCache.get(seedKey);
  if (cached) return cached;

  const w = 512;
  const h = 256;
  const colorCanvas = document.createElement('canvas');
  colorCanvas.width = w;
  colorCanvas.height = h;
  const cctx = colorCanvas.getContext('2d');

  const bumpCanvas = document.createElement('canvas');
  bumpCanvas.width = w;
  bumpCanvas.height = h;
  const bctx = bumpCanvas.getContext('2d');

  let hash = 2166136261;
  for (let i = 0; i < seedKey.length; i++) {
    hash ^= seedKey.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  const rand = () => {
    hash ^= hash << 13;
    hash ^= hash >>> 17;
    hash ^= hash << 5;
    return ((hash >>> 0) % 1000) / 1000;
  };

  if (cctx && bctx) {
    // Deep gas-giant / exoplanet banded base
    const grad = cctx.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, '#0f172a');
    grad.addColorStop(0.25, '#1e3a5f');
    grad.addColorStop(0.5, '#0c4a6e');
    grad.addColorStop(0.75, '#1e293b');
    grad.addColorStop(1, '#090d16');
    cctx.fillStyle = grad;
    cctx.fillRect(0, 0, w, h);

    bctx.fillStyle = '#808080';
    bctx.fillRect(0, 0, w, h);

    // Atmospheric bands & storms
    const palettes = ['#38bdf8', '#0284c7', '#7dd3fc', '#1e40af', '#f59e0b'];
    for (let i = 0; i < 36; i++) {
      const y = rand() * h;
      const bandH = 3 + rand() * 14;
      cctx.fillStyle = palettes[Math.floor(rand() * palettes.length)];
      cctx.globalAlpha = 0.08 + rand() * 0.16;
      cctx.fillRect(0, y, w, bandH);

      const bVal = Math.floor(105 + rand() * 60);
      bctx.fillStyle = `rgb(${bVal},${bVal},${bVal})`;
      bctx.globalAlpha = 0.28;
      bctx.fillRect(0, y, w, bandH);
    }

    // Subtle swirling ovals / surface features
    for (let i = 0; i < 24; i++) {
      const x = rand() * w;
      const y = 24 + rand() * (h - 48);
      const rx = 10 + rand() * 28;
      const ry = 4 + rand() * 10;
      cctx.fillStyle = rand() > 0.4 ? '#7dd3fc' : '#0f172a';
      cctx.globalAlpha = 0.1 + rand() * 0.15;
      cctx.beginPath();
      cctx.ellipse(x, y, rx, ry, 0, 0, Math.PI * 2);
      cctx.fill();
    }
    cctx.globalAlpha = 1;
    bctx.globalAlpha = 1;
  }

  const map = new THREE.CanvasTexture(colorCanvas);
  map.colorSpace = THREE.SRGBColorSpace;
  map.wrapS = THREE.RepeatWrapping;
  map.needsUpdate = true;

  const bumpMap = new THREE.CanvasTexture(bumpCanvas);
  bumpMap.wrapS = THREE.RepeatWrapping;
  bumpMap.needsUpdate = true;

  const entry = { map, bumpMap };
  fallbackTextureCache.set(seedKey, entry);
  return entry;
}

export function resolvePlanetModelUrl(planetName: string): string | null {
  const norm = planetName.toLowerCase().replace(/\s+/g, ' ').trim();
  if (
    norm === 'tres-2 b' ||
    norm === 'tres-2b' ||
    norm === 'tres-2' ||
    norm === 'kepler-1 b' ||
    norm === 'kepler-1b'
  ) {
    return '/models/TrES-2.glb';
  }
  if (
    norm === 'kepler-22 b' ||
    norm === 'kepler-22b' ||
    norm === 'kepler-22' ||
    norm === 'kepler-8 b' ||
    norm === 'kepler-8b' ||
    norm === 'kepler-8'
  ) {
    return '/models/kepler_22_b.glb';
  }
  if (
    norm === 'kepler-16 b' ||
    norm === 'kepler-16b' ||
    norm === 'kepler-16 (ab) b' ||
    norm === 'kepler-16'
  ) {
    return '/models/pixel_planet_kepler-16_b.glb';
  }
  return null;
}

class ModelErrorBoundary extends Component<
  { fallback: React.ReactNode; modelUrl: string; children: React.ReactNode },
  { hasError: boolean }
> {
  constructor(props: { fallback: React.ReactNode; modelUrl: string; children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError(): { hasError: boolean } {
    return { hasError: true };
  }

  componentDidCatch(error: Error) {
    console.warn(`[GalaxyScene3D] Failed to load 3D model ${this.props.modelUrl}:`, error);
  }

  render() {
    if (this.state.hasError) {
      return this.props.fallback;
    }
    return this.props.children;
  }
}

interface NormalizedGLBModelProps {
  url: string;
  targetDiameter: number;
}

const NormalizedGLBModel: React.FC<NormalizedGLBModelProps> = ({ url, targetDiameter }) => {
  const gltf = useGLTF(url);

  const { clonedScene, scale, offset } = useMemo(() => {
    const clone = gltf.scene.clone(true);
    const box = new THREE.Box3().setFromObject(clone);
    const size = new THREE.Vector3();
    const center = new THREE.Vector3();
    box.getSize(size);
    box.getCenter(center);

    const maxDim = Math.max(size.x, size.y, size.z, 0.0001);
    const s = targetDiameter / maxDim;
    return {
      clonedScene: clone,
      scale: s,
      offset: [-center.x * s, -center.y * s, -center.z * s] as [number, number, number],
    };
  }, [gltf.scene, targetDiameter]);

  return (
    <group position={offset} scale={scale}>
      <primitive object={clonedScene} />
    </group>
  );
};

function getSystemPosition(index: number): [number, number, number] {
  if (index === 0) return [0, 0, 0];
  const angle = index * 2.399963229728653; // Golden angle distribution
  const radius = 14 + Math.sqrt(index) * 11;
  const y = ((index % 3) - 1) * 2.2;
  return [Math.cos(angle) * radius, y, Math.sin(angle) * radius];
}

interface ConfirmedPlanetNodeProps {
  name: string;
  orbitRadius: number;
  startAngle: number;
  speed: number;
  diameter: number;
  isSelected: boolean;
  onSelect: (worldPos: THREE.Vector3) => void;
}

const ConfirmedPlanetNode: React.FC<ConfirmedPlanetNodeProps> = ({
  name,
  orbitRadius,
  startAngle,
  speed,
  diameter,
  isSelected,
  onSelect,
}) => {
  const groupRef = useRef<THREE.Group>(null);
  const spinRef = useRef<THREE.Group>(null);
  const [hovered, setHovered] = useState(false);

  const modelUrl = useMemo(() => resolvePlanetModelUrl(name), [name]);
  const fallbackTextures = useMemo(
    () => (modelUrl ? null : getFallbackPlanetTextures(name)),
    [modelUrl, name]
  );
  const radius = diameter / 2;

  useFrame(({ clock }, delta) => {
    const t = clock.getElapsedTime();
    const angle = startAngle + t * speed;
    if (groupRef.current) {
      groupRef.current.position.set(
        Math.cos(angle) * orbitRadius,
        Math.sin(angle * 0.5) * 0.14,
        Math.sin(angle) * orbitRadius
      );
    }
    if (spinRef.current) {
      spinRef.current.rotation.y += delta * 0.18;
    }
  });

  const fallbackSphere = (
    <mesh castShadow receiveShadow>
      <sphereGeometry args={[radius, 48, 48]} />
      <meshStandardMaterial
        map={fallbackTextures?.map ?? null}
        bumpMap={fallbackTextures?.bumpMap ?? null}
        bumpScale={0.025}
        color={fallbackTextures ? '#ffffff' : '#1e293b'}
        roughness={0.74}
        metalness={0.08}
      />
    </mesh>
  );

  return (
    <group ref={groupRef} position={[Math.cos(startAngle) * orbitRadius, 0, Math.sin(startAngle) * orbitRadius]}>
      <group
        ref={spinRef}
        onClick={(e) => {
          e.stopPropagation();
          const wp = new THREE.Vector3();
          groupRef.current?.getWorldPosition(wp);
          onSelect(wp);
        }}
        onPointerOver={(e) => {
          e.stopPropagation();
          setHovered(true);
          document.body.style.cursor = 'pointer';
        }}
        onPointerOut={() => {
          setHovered(false);
          document.body.style.cursor = 'auto';
        }}
      >
        {modelUrl ? (
          <ModelErrorBoundary modelUrl={modelUrl} fallback={fallbackSphere}>
            <Suspense fallback={fallbackSphere}>
              <NormalizedGLBModel url={modelUrl} targetDiameter={diameter} />
            </Suspense>
          </ModelErrorBoundary>
        ) : (
          fallbackSphere
        )}
      </group>

      {/* Selection ring */}
      {isSelected && (
        <mesh rotation={[Math.PI / 2, 0, 0]}>
          <ringGeometry args={[radius * 1.32, radius * 1.44, 48]} />
          <meshBasicMaterial color="#38bdf8" side={THREE.DoubleSide} transparent opacity={0.85} />
        </mesh>
      )}

      {/* Planet label */}
      <Html
        position={[0, radius + 0.48, 0]}
        center
        distanceFactor={18}
        style={{ pointerEvents: 'none' }}
      >
        <div
          className={`px-2 py-0.5 rounded-full text-[10px] font-medium whitespace-nowrap backdrop-blur-md border transition ${
            isSelected
              ? 'bg-sky-500/30 border-sky-300/70 text-sky-100'
              : hovered
                ? 'bg-slate-900/90 border-white/30 text-white'
                : 'bg-slate-950/65 border-white/10 text-slate-200'
          }`}
        >
          {name}
        </div>
      </Html>
    </group>
  );
};

interface StarSystemProps {
  target: StellarTargetGroup;
  position: [number, number, number];
  selected: Selected3DObject | null;
  onSelectObject: (sel: Selected3DObject, worldPos: THREE.Vector3) => void;
}

const StarSystem: React.FC<StarSystemProps> = ({
  target,
  position,
  selected,
  onSelectObject,
}) => {
  const starGroupRef = useRef<THREE.Group>(null);
  const starSpinRef = useRef<THREE.Group>(null);
  const [hovered, setHovered] = useState(false);

  const isStarSelected =
    selected?.kind === 'star' && selected.targetKey === target.targetKey;

  useFrame((_, delta) => {
    if (starSpinRef.current) {
      starSpinRef.current.rotation.y += delta * 0.06;
    }
  });

  // STRICT RULE: Only confirmed NASA Exoplanet Archive planets may appear as 3D planet objects.
  // Targets without confirmed planets display ONLY their host star.
  const confirmedPlanets = useMemo(() => {
    return target.confirmedPlanetNames.map((name, idx) => ({
      name,
      orbitRadius: 3.4 + idx * 2.1,
      startAngle: idx * 1.9 + (target.kepid ? (target.kepid % 7) * 0.45 : 0.4),
      speed: 0.14 / (1 + idx * 0.35),
      diameter: 1.08 + (idx % 2) * 0.18,
    }));
  }, [target.confirmedPlanetNames, target.kepid]);

  const starLabel = target.kepid ? `KIC ${target.kepid}` : target.targetKey;

  const fallbackStar = (
    <mesh>
      <sphereGeometry args={[1.25, 36, 36]} />
      <meshBasicMaterial color="#fbbf24" />
    </mesh>
  );

  return (
    <group position={position}>
      {/* Host Star using user-provided sun_model.glb */}
      <group
        ref={starGroupRef}
        onClick={(e) => {
          e.stopPropagation();
          const wp = new THREE.Vector3();
          starGroupRef.current?.getWorldPosition(wp);
          onSelectObject({ kind: 'star', targetKey: target.targetKey }, wp);
        }}
        onPointerOver={(e) => {
          e.stopPropagation();
          setHovered(true);
          document.body.style.cursor = 'pointer';
        }}
        onPointerOut={() => {
          setHovered(false);
          document.body.style.cursor = 'auto';
        }}
      >
        <group ref={starSpinRef}>
          <ModelErrorBoundary modelUrl={STAR_MODEL_URL} fallback={fallbackStar}>
            <Suspense fallback={fallbackStar}>
              <NormalizedGLBModel url={STAR_MODEL_URL} targetDiameter={2.5} />
            </Suspense>
          </ModelErrorBoundary>
        </group>

        {/* Subtle stellar corona glow */}
        <mesh scale={1.18}>
          <sphereGeometry args={[1.25, 32, 32]} />
          <meshBasicMaterial
            color={isStarSelected || hovered ? '#fde68a' : '#f59e0b'}
            transparent
            opacity={isStarSelected || hovered ? 0.2 : 0.08}
            side={THREE.BackSide}
            depthWrite={false}
          />
        </mesh>

        {/* Host star point light illuminating its confirmed planets with strong terminator contrast */}
        <pointLight color="#fff4dc" intensity={28} distance={26} decay={1.6} />
      </group>

      {/* Host star label */}
      <Html position={[0, 1.9, 0]} center distanceFactor={22} style={{ pointerEvents: 'none' }}>
        <div
          className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold whitespace-nowrap backdrop-blur-md border transition ${
            isStarSelected
              ? 'bg-amber-500/25 border-amber-300/70 text-amber-100'
              : hovered
                ? 'bg-slate-900/90 border-white/30 text-white'
                : 'bg-slate-950/70 border-white/10 text-slate-200'
          }`}
        >
          {starLabel}
          {target.hostname ? ` · ${target.hostname}` : ''}
        </div>
      </Html>

      {/* Subtle orbital guides ONLY for confirmed planets */}
      {confirmedPlanets.map((p) => {
        const pts: [number, number, number][] = [];
        for (let i = 0; i <= 64; i++) {
          const a = (i / 64) * Math.PI * 2;
          pts.push([Math.cos(a) * p.orbitRadius, 0, Math.sin(a) * p.orbitRadius]);
        }
        return (
          <Line
            key={`orbit-${p.name}`}
            points={pts}
            color="#38bdf8"
            lineWidth={0.7}
            transparent
            opacity={0.18}
          />
        );
      })}

      {/* Confirmed NASA Exoplanet Archive planets ONLY */}
      {confirmedPlanets.map((p) => (
        <ConfirmedPlanetNode
          key={p.name}
          name={p.name}
          orbitRadius={p.orbitRadius}
          startAngle={p.startAngle}
          speed={p.speed}
          diameter={p.diameter}
          isSelected={
            selected?.kind === 'planet' &&
            selected.targetKey === target.targetKey &&
            selected.planetName === p.name
          }
          onSelect={(wp) =>
            onSelectObject(
              { kind: 'planet', targetKey: target.targetKey, planetName: p.name },
              wp
            )
          }
        />
      ))}
    </group>
  );
};

interface CameraRigProps {
  focusTarget: { pos: [number, number, number]; distance: number; nonce: number } | null;
  resetSignal: number;
}

const CameraRig: React.FC<CameraRigProps> = ({ focusTarget, resetSignal }) => {
  const { camera } = useThree();
  const controlsRef = useRef<any>(null);

  useEffect(() => {
    if (!focusTarget || !controlsRef.current) return;
    const [tx, ty, tz] = focusTarget.pos;
    const d = focusTarget.distance;
    gsap.to(camera.position, {
      x: tx + d * 0.65,
      y: ty + d * 0.42,
      z: tz + d,
      duration: 1.0,
      ease: 'power3.out',
    });
    gsap.to(controlsRef.current.target, {
      x: tx,
      y: ty,
      z: tz,
      duration: 1.0,
      ease: 'power3.out',
    });
  }, [focusTarget, camera]);

  useEffect(() => {
    if (resetSignal === 0 || !controlsRef.current) return;
    gsap.to(camera.position, {
      x: 0,
      y: 12,
      z: 24,
      duration: 1.0,
      ease: 'power3.out',
    });
    gsap.to(controlsRef.current.target, {
      x: 0,
      y: 0,
      z: 0,
      duration: 1.0,
      ease: 'power3.out',
    });
  }, [resetSignal, camera]);

  return (
    <OrbitControls
      ref={controlsRef}
      enableDamping
      dampingFactor={0.07}
      minDistance={2.2}
      maxDistance={120}
    />
  );
};

function hasWebGLSupport(): boolean {
  try {
    const canvas = document.createElement('canvas');
    return Boolean(
      window.WebGLRenderingContext &&
        (canvas.getContext('webgl') || canvas.getContext('experimental-webgl'))
    );
  } catch {
    return false;
  }
}

const GalaxyScene3D: React.FC<GalaxyScene3DProps> = ({
  targets,
  selected,
  onSelect,
  resetSignal,
}) => {
  const [focusTarget, setFocusTarget] = useState<{
    pos: [number, number, number];
    distance: number;
    nonce: number;
  } | null>(null);

  const webglOk = useMemo(() => hasWebGLSupport(), []);
  const isMobile = useMemo(
    () => typeof window !== 'undefined' && window.innerWidth < 768,
    []
  );

  // Preload star model only when WebGL is active
  useEffect(() => {
    if (!webglOk) return;
    useGLTF.preload(STAR_MODEL_URL);
  }, [webglOk]);

  const targetPositions = useMemo(
    () => targets.map((_, idx) => getSystemPosition(idx)),
    [targets]
  );

  // Focus camera when selected star changes from sidebar/search
  useEffect(() => {
    if (!selected) return;
    const idx = targets.findIndex((t) => t.targetKey === selected.targetKey);
    if (idx === -1) return;
    if (selected.kind === 'star') {
      setFocusTarget({ pos: targetPositions[idx], distance: 9.5, nonce: Date.now() });
    }
  }, [selected?.targetKey, selected?.kind, targets, targetPositions]);

  if (!webglOk) {
    return (
      <div className="w-full h-full flex flex-col items-center justify-center p-8 text-center space-y-4">
        <p className="text-sm text-slate-300">
          WebGL 3D rendering is unavailable in this environment. Select an analyzed host star below:
        </p>
        <div className="flex flex-wrap justify-center gap-3">
          {targets.map((t) => (
            <button
              key={t.targetKey}
              type="button"
              onClick={() => onSelect({ kind: 'star', targetKey: t.targetKey })}
              className="px-4 py-2 rounded-xl bg-slate-900/90 border border-white/15 text-xs font-mono text-slate-100 hover:border-sky-400/60"
            >
              {t.kepid ? `KIC ${t.kepid}` : t.latestRun.target_key}
              {t.hostname ? ` · ${t.hostname}` : ''}
            </button>
          ))}
        </div>
      </div>
    );
  }

  return (
    <Canvas
      camera={{ position: [0, 12, 24], fov: 48, near: 0.1, far: 400 }}
      dpr={isMobile ? [1, 1.25] : [1, 1.75]}
      gl={{ powerPreference: 'high-performance', antialias: !isMobile }}
      className="w-full h-full"
    >
      {/* NASA TrES-2 b–inspired deep space environment & high-contrast lighting */}
      <color attach="background" args={['#020308']} />
      <ambientLight intensity={0.12} />
      <directionalLight position={[-12, 8, -14]} intensity={0.22} color="#93c5fd" />

      {/* 100% procedural animated nebula, multi-layer parallax starfield, and cosmic dust — strictly non-selectable */}
      <SpaceEnvironment />

      <CameraRig focusTarget={focusTarget} resetSignal={resetSignal} />

      {targets.map((target, idx) => (
        <StarSystem
          key={target.targetKey}
          target={target}
          position={targetPositions[idx]}
          selected={selected}
          onSelectObject={(sel, worldPos) => {
            onSelect(sel);
            setFocusTarget({
              pos: [worldPos.x, worldPos.y, worldPos.z],
              distance: sel.kind === 'planet' ? 3.2 : 9.5,
              nonce: Date.now(),
            });
          }}
        />
      ))}
    </Canvas>
  );
};

export default GalaxyScene3D;
