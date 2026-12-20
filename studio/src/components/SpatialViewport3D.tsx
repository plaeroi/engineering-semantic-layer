import React, { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

export interface SpatialViewportProps {
  original: [number, number, number];
  transformed: [number, number, number];
  quaternion?: [number, number, number, number]; // [x, y, z, w]
  translation?: [number, number, number];
  progress: number; // 0..1 interpolation preview
  isPoint: boolean;
  orthographic: boolean;
}

/**
 * Interactive Three.js 3D viewport using ESL right-handed +Z-up convention:
 * camera.up = (0, 0, 1), XY ground grid, +X red, +Y green, +Z blue.
 *
 * Uses quaternion SLERP for rotation (preserving vector magnitude during pure rotations)
 * and applies linear translation only for SPATIAL_POINT vectors.
 */
export const SpatialViewport3D: React.FC<SpatialViewportProps> = ({
  original,
  transformed,
  quaternion = [0, 0, 0, 1],
  translation = [0, 0, 0],
  progress,
  isPoint,
  orthographic,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const width = el.clientWidth || 560;
    const height = el.clientHeight || 360;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color("#0d1117");

    const maxCoord = Math.max(
      2,
      ...original.map(Math.abs),
      ...transformed.map(Math.abs)
    );
    const span = maxCoord * 1.6;

    const camera = orthographic
      ? new THREE.OrthographicCamera(-span, span, span * (height / width), -span * (height / width), 0.1, 1000)
      : new THREE.PerspectiveCamera(45, width / height, 0.1, 1000);
    camera.up.set(0, 0, 1);
    camera.position.set(span * 1.4, -span * 1.4, span * 1.1);

    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    el.innerHTML = "";
    el.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;

    const grid = new THREE.GridHelper(span * 2, 12, 0x334155, 0x1e293b);
    grid.rotation.x = Math.PI / 2;
    scene.add(grid);

    const axes = new THREE.AxesHelper(span * 0.8);
    scene.add(axes);

    const origVec = new THREE.Vector3(...original);
    const identQuat = new THREE.Quaternion(0, 0, 0, 1);
    const targetQuat = new THREE.Quaternion(...quaternion).normalize();
    const slerpQuat = new THREE.Quaternion().slerpQuaternions(identQuat, targetQuat, progress);

    const interpVec = origVec.clone().applyQuaternion(slerpQuat);
    if (isPoint) {
      interpVec.addScaledVector(new THREE.Vector3(...translation), progress);
    }

    const origin = new THREE.Vector3(0, 0, 0);
    const makeArrow = (vec: THREE.Vector3, color: number) => {
      const len = vec.length();
      if (len < 1e-9) return null;
      return new THREE.ArrowHelper(vec.clone().normalize(), origin, len, color, Math.min(0.3, len * 0.15));
    };

    const origArrow = makeArrow(origVec, 0x64748b);
    if (origArrow) scene.add(origArrow);

    const activeArrow = makeArrow(interpVec, 0x22d3ee);
    if (activeArrow) scene.add(activeArrow);

    if (isPoint) {
      const sphGeo = new THREE.SphereGeometry(Math.max(0.08, span * 0.025), 16, 16);
      const sphMat = new THREE.MeshBasicMaterial({ color: 0x22d3ee });
      const marker = new THREE.Mesh(sphGeo, sphMat);
      marker.position.copy(interpVec);
      scene.add(marker);
    }

    let animId = 0;
    const renderLoop = () => {
      animId = requestAnimationFrame(renderLoop);
      controls.update();
      renderer.render(scene, camera);
    };
    renderLoop();

    return () => {
      cancelAnimationFrame(animId);
      controls.dispose();
      renderer.dispose();
    };
  }, [original, transformed, quaternion, translation, progress, isPoint, orthographic]);

  return (
    <div
      ref={containerRef}
      className="h-[340px] w-full rounded border border-[#2a313c] bg-[#0d1117]"
      aria-label="Interactive 3D Spatial Engineering Viewport"
    />
  );
};
