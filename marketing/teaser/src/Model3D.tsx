import { useGLTF } from "@react-three/drei";
import { ThreeCanvas } from "@remotion/three";
import { useMemo } from "react";
import * as THREE from "three";
import { interpolate, staticFile, useCurrentFrame } from "remotion";
import { clamp, ease } from "./theme";

/** A real AssetForge-generated GLB, normalised to unit size and turned by the frame counter (no self-animation). */
const Turntable = ({ file, spin, tilt, wire }: { file: string; spin: number; tilt: number; wire: number }) => {
  const { scene } = useGLTF(staticFile(file));
  const model = useMemo(() => {
    const root = scene.clone(true);
    const box = new THREE.Box3().setFromObject(root);
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const s = 2.2 / Math.max(size.x, size.y, size.z);
    root.position.set(-center.x * s, -center.y * s, -center.z * s);
    root.scale.setScalar(s);
    const g = new THREE.Group();
    g.add(root);
    return g;
  }, [scene]);
  const wireModel = useMemo(() => {
    const w = model.clone(true);
    w.traverse((o) => {
      const m = o as THREE.Mesh;
      if (m.isMesh) m.material = new THREE.MeshBasicMaterial({ color: "#f5a524", wireframe: true, transparent: true, opacity: 0.55 });
    });
    return w;
  }, [model]);
  wireModel.traverse((o) => {
    const m = o as THREE.Mesh;
    if (m.isMesh) (m.material as THREE.MeshBasicMaterial).opacity = 0.6 * wire;
  });
  return (
    <group rotation={[tilt, spin, 0]}>
      <primitive object={model} />
      {wire > 0.01 && <primitive object={wireModel} scale={1.002} visible />}
    </group>
  );
};

export const Model3D = ({ file, width, height, delay = 0, wireUntil = 0, speed = 0.022, zoom = 5.2 }: { file: string; width: number; height: number; delay?: number; wireUntil?: number; speed?: number; zoom?: number }) => {
  const frame = useCurrentFrame();
  const grow = interpolate(frame, [delay, delay + 24], [0.6, 1], { ...clamp, easing: ease });
  const wire = wireUntil ? interpolate(frame, [wireUntil - 20, wireUntil], [1, 0], clamp) : 0;
  return (
    <ThreeCanvas width={width} height={height} camera={{ position: [0, 1.2, zoom], fov: 35 }} gl={{ antialias: true, alpha: true }}>
      <ambientLight intensity={0.9} />
      <hemisphereLight args={["#fff2dd", "#1a1410", 1.1]} />
      <directionalLight position={[4, 6, 5]} intensity={2.4} color="#fff1d6" />
      <directionalLight position={[-5, 2, -4]} intensity={1.6} color="#f5a524" />
      <group scale={grow} position={[0, -0.05, 0]}>
        <Turntable file={file} spin={-0.6 + (frame - delay) * speed} tilt={0.12} wire={wire} />
      </group>
    </ThreeCanvas>
  );
};
