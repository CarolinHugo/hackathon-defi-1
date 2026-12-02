import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

type CameraView = "perspective" | "front" | "side" | "top";

function disposeModel(object: THREE.Object3D) {
  object.traverse((child) => {
    if (child instanceof THREE.Mesh) {
      child.geometry.dispose();
      const materials = Array.isArray(child.material)
        ? child.material
        : [child.material];
      materials.forEach((material: THREE.Material) => material.dispose());
    }
  });
}

export default function ModelViewer({ url }: { url: string }) {
  const host = useRef<HTMLDivElement>(null);
  const changeCamera = useRef<(view: CameraView) => void>(() => {});
  const [view, setView] = useState<CameraView>("perspective");
  const [status, setStatus] = useState("Chargement du modèle…");

  useEffect(() => {
    if (!host.current) return;
    const container = host.current;
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    } catch {
      setStatus(
        "L’aperçu WebGL est indisponible dans ce navigateur. Le modèle GLB reste inclus dans l’export.",
      );
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setClearColor("#f0efea");
    container.appendChild(renderer.domElement);
    renderer.domElement.setAttribute(
      "aria-label",
      "Modèle 3D paramétrique, rotation et zoom à la souris",
    );
    renderer.domElement.setAttribute("role", "img");
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(36, 1, 0.001, 1000);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = false;
    scene.add(new THREE.HemisphereLight("#fff9ee", "#807f73", 2.4));
    const light = new THREE.DirectionalLight("#ffffff", 3);
    light.position.set(3, 5, 4);
    scene.add(light);
    let cancelled = false;
    let model: THREE.Object3D | null = null;
    const render = () => renderer.render(scene, camera);
    controls.addEventListener("change", render);
    const resize = () => {
      const width = container.clientWidth,
        height = container.clientHeight;
      if (!width || !height) return;
      renderer.setSize(width, height);
      camera.aspect = width / height;
      camera.updateProjectionMatrix();
      render();
    };
    const observer = new ResizeObserver(resize);
    observer.observe(container);
    new GLTFLoader().load(
      url,
      (gltf) => {
        if (cancelled) {
          disposeModel(gltf.scene);
          return;
        }
        model = gltf.scene;
        const bounds = new THREE.Box3().setFromObject(model);
        const size = bounds.getSize(new THREE.Vector3());
        const center = bounds.getCenter(new THREE.Vector3());
        model.position.sub(new THREE.Vector3(center.x, bounds.min.y, center.z));
        scene.add(model);
        const span = Math.max(size.x, size.y, size.z);
        const grid = new THREE.GridHelper(span * 2.4, 12, "#c2c4b8", "#d9dbd1");
        scene.add(grid);
        controls.target.set(0, size.y / 2, 0);
        controls.minDistance = span * 0.5;
        controls.maxDistance = span * 8;
        changeCamera.current = (next) => {
          const distance = span * 2.8;
          camera.up.set(0, 1, 0);
          const directions = {
            perspective: [1, 0.65, 1.3],
            front: [0, 0, 1],
            side: [1, 0, 0],
            top: [0, 1, 0.0001],
          };
          const direction = new THREE.Vector3(
            ...(directions[next] as [number, number, number]),
          ).normalize();
          camera.position
            .copy(controls.target)
            .addScaledVector(direction, distance);
          if (next === "top") camera.up.set(0, 0, -1);
          controls.update();
          render();
        };
        changeCamera.current("perspective");
        resize();
        setStatus("");
      },
      undefined,
      () => {
        if (!cancelled)
          setStatus(
            "Le modèle ne peut pas être chargé. Régénérez-le puis réessayez.",
          );
      },
    );
    resize();
    return () => {
      cancelled = true;
      observer.disconnect();
      controls.dispose();
      scene.traverse((object) => {
        if (object instanceof THREE.GridHelper) {
          object.geometry.dispose();
          (object.material as THREE.Material).dispose();
        }
      });
      if (model) disposeModel(model);
      renderer.dispose();
      renderer.domElement.remove();
      changeCamera.current = () => {};
    };
  }, [url]);

  return (
    <section
      className="model-preview"
      aria-label="Aperçu du modèle paramétrique"
    >
      <div className="model-toolbar">
        {(
          [
            ["perspective", "Perspective"],
            ["front", "Face"],
            ["side", "Profil"],
            ["top", "Dessus"],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            aria-pressed={view === id}
            onClick={() => {
              setView(id);
              changeCamera.current(id);
            }}
          >
            {label}
          </button>
        ))}
      </div>
      <div className="model-canvas">
        <div className="model-surface" ref={host} />
        {status && (
          <p className="model-status" role="status">
            {status}
          </p>
        )}
      </div>
      <p className="model-help">Glisser pour tourner · molette pour zoomer</p>
    </section>
  );
}
