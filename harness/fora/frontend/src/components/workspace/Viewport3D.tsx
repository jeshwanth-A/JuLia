"use client";

import { GizmoHelper, GizmoViewport, OrbitControls } from "@react-three/drei";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import type { OrbitControls as OrbitControlsImpl } from "three-stdlib";

export interface MeshData {
  vertices: number[];
  faces: number[];
  normals?: number[];
}

export type CameraPreset = "iso" | "front" | "top";

const CAMERA_POSITIONS: Record<CameraPreset, [number, number, number]> = {
  iso: [200, 180, 220],
  front: [0, 40, 280],
  top: [0.01, 280, 0.01],
};

function isValidMeshData(meshData: MeshData): boolean {
  return (
    meshData.vertices.length > 0 &&
    meshData.vertices.length % 3 === 0 &&
    meshData.vertices.every(Number.isFinite) &&
    meshData.faces.length > 0 &&
    meshData.faces.length % 3 === 0 &&
    meshData.faces.every(
      (index) => Number.isInteger(index) && index >= 0 && index < meshData.vertices.length / 3,
    )
  );
}

function MeshModel({ meshData }: { meshData: MeshData }) {
  const geometry = useMemo(() => {
    const geo = new THREE.BufferGeometry();
    const normals = meshData.normals ?? [];
    if (!isValidMeshData(meshData)) {
      return geo;
    }

    geo.setAttribute("position", new THREE.BufferAttribute(Float32Array.from(meshData.vertices), 3));
    geo.setIndex(new THREE.BufferAttribute(Uint32Array.from(meshData.faces), 1));

    if (normals.length === meshData.vertices.length) {
      geo.setAttribute("normal", new THREE.BufferAttribute(Float32Array.from(normals), 3));
    } else {
      geo.computeVertexNormals();
    }

    geo.computeBoundingSphere();
    return geo;
  }, [meshData]);

  useEffect(() => {
    return () => geometry.dispose();
  }, [geometry]);

  if (!isValidMeshData(meshData)) {
    return null;
  }

  return (
    <mesh geometry={geometry} castShadow receiveShadow>
      <meshStandardMaterial color="#c4a882" roughness={0.62} metalness={0.08} />
    </mesh>
  );
}

interface Viewport3DProps {
  meshData: MeshData | null;
  isLoading: boolean;
  error: string | null;
  cameraPreset?: CameraPreset;
}

function CameraRig({ cameraPreset }: { cameraPreset: CameraPreset }) {
  const controlsRef = useRef<OrbitControlsImpl | null>(null);
  const { camera } = useThree();
  const targetPositionRef = useRef(new THREE.Vector3(...CAMERA_POSITIONS[cameraPreset]));
  const targetFocusRef = useRef(new THREE.Vector3(0, 0, 0));
  const animatingRef = useRef(false);

  useEffect(() => {
    targetPositionRef.current.set(...CAMERA_POSITIONS[cameraPreset]);
    animatingRef.current = true;
  }, [cameraPreset]);

  useFrame((_, delta) => {
    if (!animatingRef.current) return;
    const damping = 1 - Math.exp(-delta * 8);
    camera.position.lerp(targetPositionRef.current, damping);
    if (controlsRef.current) {
      controlsRef.current.target.lerp(targetFocusRef.current, damping);
    } else {
      camera.lookAt(targetFocusRef.current);
    }
    if (camera.position.distanceTo(targetPositionRef.current) < 0.01) {
      animatingRef.current = false;
    }
  });

  return <OrbitControls enableDamping dampingFactor={0.08} ref={controlsRef} />;
}

export function Viewport3D({ meshData, isLoading, error, cameraPreset = "iso" }: Viewport3DProps) {
  const empty = !meshData || !isValidMeshData(meshData);

  return (
    <div className="relative h-full w-full overflow-hidden rounded-xl border app-border app-surface" role="region" aria-label="3D model viewport">
      <Canvas
        camera={{ position: CAMERA_POSITIONS[cameraPreset], fov: 42 }}
        dpr={[1, 1.5]}
        gl={{ powerPreference: "high-performance" }}
        shadows
      >
        <color attach="background" args={["#111113"]} />
        <ambientLight intensity={0.35} />
        <directionalLight
          castShadow
          intensity={1.05}
          position={[280, 380, 240]}
          shadow-mapSize-height={1024}
          shadow-mapSize-width={1024}
        />
        <hemisphereLight args={["#e4e4e7", "#1f2937", 0.32]} />
        <mesh receiveShadow rotation-x={-Math.PI / 2} position={[0, -0.02, 0]}>
          <planeGeometry args={[1200, 1200]} />
          <meshStandardMaterial color="#0b1120" opacity={0.22} transparent />
        </mesh>
        <gridHelper args={[1000, 60, "#52525b", "#27272a"]} />
        <axesHelper args={[90]} />
        {meshData ? <MeshModel meshData={meshData} /> : null}
        <GizmoHelper alignment="bottom-right" margin={[74, 74]}>
          <GizmoViewport axisColors={["#f87171", "#4ade80", "#60a5fa"]} labelColor="#f9fafb" />
        </GizmoHelper>
        <CameraRig cameraPreset={cameraPreset} />
      </Canvas>

      {(isLoading || error || empty) && (
        <div className="pointer-events-none absolute inset-0 flex items-start justify-start p-3">
          <div
            className="rounded-md border app-border app-surface-muted px-3 py-2 text-xs backdrop-blur"
            role={error ? "alert" : "status"}
            aria-live="polite"
          >
            {error ? (
              <span style={{ color: "var(--app-error)" }}>{error}</span>
            ) : isLoading ? (
              "Loading 3D model..."
            ) : (
              "No mesh data available."
            )}
          </div>
        </div>
      )}
    </div>
  );
}
