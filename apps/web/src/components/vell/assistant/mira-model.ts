import * as THREE from "three";

export function createMira() {
  const root = new THREE.Group();
  const materials = {
    skin: new THREE.MeshStandardMaterial({ color: 0xc58a71, roughness: 0.72 }),
    hair: new THREE.MeshStandardMaterial({ color: 0x271d1c, roughness: 0.49 }),
    jacket: new THREE.MeshStandardMaterial({
      color: 0xe5d8c2,
      roughness: 0.85,
    }),
    lapel: new THREE.MeshStandardMaterial({ color: 0xf2e3c9, roughness: 0.8 }),
    shirt: new THREE.MeshStandardMaterial({ color: 0xf9f0e0 }),
    pants: new THREE.MeshStandardMaterial({ color: 0x776458, roughness: 0.86 }),
    shoe: new THREE.MeshStandardMaterial({ color: 0x382a26, roughness: 0.5 }),
    gold: new THREE.MeshStandardMaterial({
      color: 0xe5b75e,
      metalness: 0.48,
      roughness: 0.35,
    }),
    white: new THREE.MeshStandardMaterial({ color: 0xfff5ec }),
    lip: new THREE.MeshStandardMaterial({ color: 0x8f3c43 }),
  };

  const sphere = new THREE.SphereGeometry(1, 28, 20);
  function oval(
    parent: THREE.Group,
    material: keyof typeof materials,
    x: number,
    y: number,
    z: number,
    width: number,
    height: number,
    depth: number,
  ) {
    const mesh = new THREE.Mesh(sphere, materials[material]);
    mesh.position.set(x, y, z);
    mesh.scale.set(width, height, depth);
    parent.add(mesh);
    return mesh;
  }
  function joint(parent: THREE.Group, x: number, y: number) {
    const group = new THREE.Group();
    group.position.set(x, y, 0);
    parent.add(group);
    return group;
  }
  function fabric(
    parent: THREE.Group,
    material: "jacket" | "pants",
    y: number,
    top: number,
    bottom: number,
    length: number,
    depth: number,
  ) {
    const mesh = new THREE.Mesh(
      new THREE.CylinderGeometry(top, bottom, length, 24),
      materials[material],
    );
    mesh.position.y = y;
    mesh.scale.z = depth;
    parent.add(mesh);
  }

  const body = joint(root, 0, 0.93);
  oval(body, "pants", 0, 0.015, 0, 0.181, 0.115, 0.098);
  fabric(body, "jacket", 0.175, 0.211, 0.178, 0.385, 0.53);
  oval(body, "jacket", 0, 0.34, 0, 0.222, 0.079, 0.111);
  oval(body, "shirt", 0, 0.28, 0.091, 0.105, 0.13, 0.028);
  for (const side of [-1, 1]) {
    oval(
      body,
      "lapel",
      side * 0.098,
      0.253,
      0.106,
      0.032,
      0.116,
      0.02,
    ).rotation.z = -side * 0.27;
    oval(body, "gold", side * 0.045, 0.097, 0.098, 0.011, 0.011, 0.006);
  }

  oval(body, "skin", 0, 0.39, 0, 0.053, 0.084, 0.055);
  const head = joint(body, 0, 0.49);
  oval(head, "hair", 0, 0.041, -0.043, 0.139, 0.176, 0.117);
  oval(head, "skin", 0, 0.043, 0.006, 0.112, 0.145, 0.105);
  const smile = oval(head, "lip", 0, -0.022, 0.098, 0.037, 0.01, 0.013);
  oval(head, "skin", 0, 0.027, 0.11, 0.019, 0.027, 0.024);
  oval(head, "hair", -0.039, 0.143, 0.067, 0.105, 0.047, 0.051).rotation.z =
    0.38;
  for (const side of [-1, 1]) {
    oval(head, "skin", side * 0.107, 0.03, 0, 0.018, 0.032, 0.017);
    oval(head, "gold", side * 0.111, 0.003, 0.014, 0.011, 0.018, 0.01);
    oval(
      head,
      "hair",
      side * 0.102,
      -0.025,
      -0.045,
      0.047,
      0.173,
      0.076,
    ).rotation.z = side * 0.1;
    oval(head, "white", side * 0.047, 0.06, 0.096, 0.025, 0.012, 0.012);
    oval(head, "hair", side * 0.047, 0.06, 0.106, 0.011, 0.011, 0.006);
    oval(
      head,
      "hair",
      side * 0.047,
      0.088,
      0.094,
      0.026,
      0.005,
      0.007,
    ).rotation.z = side * 0.11;
  }

  const arms = [-1, 1].map((side) => {
    const shoulder = joint(body, side * 0.194, 0.325);
    oval(shoulder, "jacket", 0, -0.027, 0, 0.059, 0.078, 0.057);
    fabric(shoulder, "jacket", -0.117, 0.054, 0.043, 0.202, 0.95);
    const elbow = joint(shoulder, 0, -0.218);
    fabric(elbow, "jacket", -0.084, 0.043, 0.034, 0.187, 0.95);
    const hand = joint(elbow, 0, -0.194);
    oval(hand, "skin", 0, -0.018, 0, 0.034, 0.043, 0.022);
    const finger = oval(hand, "skin", -0.017, -0.066, 0, 0.008, 0.034, 0.009);
    finger.visible = false;
    return { shoulder, elbow, finger };
  });
  const legs = [-1, 1].map((side) => {
    const hip = joint(root, side * 0.089, 0.93);
    fabric(hip, "pants", -0.22, 0.089, 0.071, 0.456, 0.94);
    const knee = joint(hip, 0, -0.447);
    fabric(knee, "pants", -0.205, 0.072, 0.052, 0.423, 0.92);
    oval(knee, "shoe", 0, -0.441, 0.049, 0.054, 0.041, 0.111);
    return { hip, knee };
  });
  return { root, body, head, arms, legs, smile };
}
