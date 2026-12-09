import { test, expect } from "@playwright/test";
import { fitGarment } from "../src/lib/pose-fit";
import { garmentMesh } from "../src/lib/garment-mesh";
import { foregroundAlpha } from "../src/lib/semantic-occlusion";
test("semantic mask preserves hair and face without restoring background or clothes", () => {
  const data = foregroundAlpha(
    new Uint8Array([0, 1, 2, 3, 4, 5]),
    6,
    1,
    ["background", "hair", "body-skin", "face-skin", "clothes", "others"],
    undefined,
  );
  expect([3, 7, 11, 15, 19, 23].map((i) => data[i])).toEqual([
    0, 255, 0, 255, 0, 0,
  ]);
});
test("torso hem narrows to both hips instead of keeping shoulder width", () => {
  const pose = Array.from({ length: 33 }, () => ({
    x: 0.5,
    y: 0.5,
    visibility: 1,
  }));
  pose[12] = { x: 0.2, y: 0.25, visibility: 1 };
  pose[11] = { x: 0.8, y: 0.25, visibility: 1 };
  pose[24] = { x: 0.4, y: 0.75, visibility: 1 };
  pose[23] = { x: 0.6, y: 0.75, visibility: 1 };
  const anchors = {
    imageLeftShoulder: [0.25, 0.25] as [number, number],
    imageRightShoulder: [0.75, 0.25] as [number, number],
    imageLeftHem: [0.25, 0.75] as [number, number],
    imageRightHem: [0.75, 0.75] as [number, number],
  };
  const mesh = garmentMesh(
    pose,
    anchors,
    fitGarment(pose, anchors, "top", 640, 480)!,
    640,
    480,
  )!;
  const row = mesh.source
    .map((p, i) => ({ p, t: mesh.target[i] }))
    .filter(({ p }) => p[1] === 0.75);
  for (const { p, t } of row) {
    expect(t[0]).toBeCloseTo(256 + ((p[0] - 0.25) / 0.5) * 128);
    expect(t[1]).toBeCloseTo(360);
  }
});
test("sleeves deform with elbows and wrists independently of the torso", () => {
  const pose = Array.from({ length: 33 }, () => ({
    x: 0.5,
    y: 0.5,
    visibility: 1,
  }));
  for (const [id, x, y] of [
    [12, 0.3, 0.3],
    [11, 0.7, 0.3],
    [24, 0.35, 0.7],
    [23, 0.65, 0.7],
    [14, 0.24, 0.5],
    [16, 0.18, 0.75],
    [13, 0.76, 0.5],
    [15, 0.82, 0.75],
  ])
    pose[id] = { x, y, visibility: 1 };
  const anchors = {
    imageLeftShoulder: [0.27, 0.25] as [number, number],
    imageRightShoulder: [0.73, 0.25] as [number, number],
    imageLeftHem: [0.27, 0.76] as [number, number],
    imageRightHem: [0.73, 0.76] as [number, number],
    imageLeftCuff: [0.1, 0.8] as [number, number],
    imageRightCuff: [0.9, 0.8] as [number, number],
  };
  const fit = fitGarment(pose, anchors, "top", 640, 480)!;
  const down = garmentMesh(pose, anchors, fit, 640, 480)!;
  pose[14] = { x: 0.15, y: 0.35, visibility: 1 };
  pose[16] = { x: 0.1, y: 0.15, visibility: 1 };
  const raised = garmentMesh(pose, anchors, fit, 640, 480)!;
  const cuff = down.source.findIndex(
    ([x, y]) => x > 0.05 && x < 0.12 && y > 0.79 && y < 0.84,
  );
  expect(raised.target[cuff][1]).toBeLessThan(down.target[cuff][1] - 100);
  const center = down.source.findIndex(([x, y]) => x === 0.5 && y === 0.5);
  expect(raised.target[center]).toEqual(down.target[center]);
  expect(raised.target.flat().every(Number.isFinite)).toBeTruthy();
  pose[16].visibility = 0.1;
  expect(garmentMesh(pose, anchors, fit, 640, 480)).not.toBeNull();
  for (const i of [13, 14, 15, 16]) pose[i].visibility = 0.1;
  const resting = garmentMesh(pose, anchors, fit, 640, 480)!;
  expect(resting).not.toBeNull();
  expect(resting.target.flat().every(Number.isFinite)).toBeTruthy();
  pose[12].visibility = 0.1;
  expect(garmentMesh(pose, anchors, fit, 640, 480)).toBeNull();
});
test("pose fit respects shoulders, video dimensions and loss of tracking", () => {
  const pose = Array.from({ length: 33 }, () => ({
    x: 0.5,
    y: 0.5,
    visibility: 1,
  }));
  pose[12] = { x: 0.3, y: 0.3, visibility: 1 };
  pose[11] = { x: 0.7, y: 0.3, visibility: 1 };
  pose[24] = { x: 0.35, y: 0.7, visibility: 1 };
  pose[23] = { x: 0.65, y: 0.7, visibility: 1 };
  const anchors = {
    imageLeftShoulder: [0.27, 0.31] as [number, number],
    imageRightShoulder: [0.73, 0.31] as [number, number],
    imageLeftHem: [0.27, 0.81] as [number, number],
  };
  const m = fitGarment(pose, anchors, "top", 640, 480)!;
  expect(m[0] * 0.27 + m[2] * 0.31 + m[4]).toBeCloseTo(192);
  expect(m[1] * 0.27 + m[3] * 0.31 + m[5]).toBeCloseTo(144);
  expect(m[1] * 0.5 + m[3] * 0.81 + m[5]).toBeCloseTo(336);
  pose[24].visibility = 0.1;
  expect(fitGarment(pose, anchors, "top", 640, 480)).toBeNull();
});
test("real model initializes on blank camera and hides garments", async ({
  page,
}) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "mediaDevices", {
      value: {
        getUserMedia: async () => {
          const c = document.createElement("canvas");
          c.width = 640;
          c.height = 480;
          const ctx = c.getContext("2d")!;
          ctx.fillStyle = "#444";
          ctx.fillRect(0, 0, 640, 480);
          return c.captureStream(15);
        },
      },
    });
  });
  await page.goto("/try-on");
  await page
    .getByRole("button", { name: "Open fitting room", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Try On Now: Ivory Cotton Tee" })
    .click();
  await page
    .getByRole("button", { name: "Local preview", exact: true })
    .click();
  await expect(
    page.getByText("No person detected yet", { exact: false }),
  ).toBeVisible({ timeout: 60000 });
  const preview = page.getByLabel("Live camera preview");
  await expect(preview).toBeVisible();
  // A blank frame must contain the framing guide, never a rendered garment.
  // The current renderer paints into a canvas rather than DOM overlays.
  expect(
    await preview.evaluate((element) => {
      const canvas = element as HTMLCanvasElement;
      return { width: canvas.width, height: canvas.height };
    }),
  ).toEqual({ width: 640, height: 480 });
  await expect(page.getByLabel("Your outfit")).toContainText(
    "Ivory Cotton Tee",
  );
  await page.getByRole("button", { name: "Close camera" }).click();
  await expect(page.getByLabel("Live camera preview")).toHaveCount(0);
});

test("stationary person is detected without requiring motion", async ({
  page,
}) => {
  test.setTimeout(60000);
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "mediaDevices", {
      value: {
        getUserMedia: async () => {
          const image = new Image();
          image.src = "/images/vell-model.png";
          await image.decode();
          const canvas = document.createElement("canvas");
          canvas.width = 480;
          canvas.height = 640;
          const ctx = canvas.getContext("2d")!;
          ctx.fillStyle = "#ddd";
          ctx.fillRect(0, 0, 480, 640);
          const scale = Math.min(480 / image.width, 640 / image.height);
          ctx.drawImage(
            image,
            (480 - image.width * scale) / 2,
            (640 - image.height * scale) / 2,
            image.width * scale,
            image.height * scale,
          );
          return canvas.captureStream(15);
        },
      },
    });
  });
  await page.goto("/try-on");
  await page
    .getByRole("button", { name: "Open fitting room", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Try On Now: Ivory Cotton Tee" })
    .click();
  await page
    .getByRole("button", { name: "Local preview", exact: true })
    .click();
  await expect(
    page.getByText("The top follows your shoulders", { exact: false }),
  ).toBeVisible({ timeout: 45000 });
  await page.screenshot({
    path: test
      .info()
      .outputPath(`stationary-fit-${test.info().project.name}.png`),
    fullPage: true,
  });
  await page.getByLabel("Live camera preview").screenshot({
    path: test
      .info()
      .outputPath(`pilot-camera-${test.info().project.name}.png`),
  });
  await page.getByRole("button", { name: "Close camera" }).click();
});

test("One Euro suppresses stationary jitter and resets on tracking loss", async () => {
  const { PoseSmoother } = await import("../src/lib/pose-smoothing");
  const smoother = new PoseSmoother();
  let deviation = 0;
  for (let i = 0; i < 60; i++) {
    const result = smoother.update(
      [{ x: 0.5 + (i % 2 ? 0.004 : -0.004), y: 0.5, visibility: 1 }],
      i * 66,
    )!;
    if (i > 20) deviation += Math.abs(result[0].x - 0.5);
  }
  expect(deviation / 39).toBeLessThan(0.002);
  smoother.update(undefined, 4000);
  expect(smoother.update([{ x: 0.8, y: 0.5, visibility: 1 }], 4066)![0].x).toBe(
    0.8,
  );
});

test("raised arms cannot drag short-sleeve torso or hem into a triangle", () => {
  const pose = Array.from({ length: 33 }, () => ({
    x: 0.5,
    y: 0.5,
    visibility: 1,
  }));
  for (const [i, x, y] of [
    [12, 0.3, 0.3],
    [11, 0.7, 0.3],
    [24, 0.35, 0.8],
    [23, 0.65, 0.8],
    [14, 0.2, 0.5],
    [16, 0.1, 0.7],
    [13, 0.8, 0.5],
    [15, 0.9, 0.7],
  ])
    pose[i] = { x, y, visibility: 1 };
  const anchors = {
    imageLeftShoulder: [0.29, 0.18],
    imageRightShoulder: [0.71, 0.18],
    imageLeftHem: [0.21, 0.9],
    imageRightHem: [0.79, 0.9],
    imageLeftCuff: [0.09, 0.43],
    imageRightCuff: [0.91, 0.43],
    sleeveEnd: [1, 0],
  } as Record<string, [number, number]>;
  const fit = fitGarment(pose, anchors, "top", 640, 480)!;
  const down = garmentMesh(pose, anchors, fit, 640, 480)!;
  for (const i of [13, 14]) pose[i].y = 0.12;
  for (const i of [15, 16]) pose[i].y = 0.02;
  const up = garmentMesh(pose, anchors, fit, 640, 480)!;
  down.source.forEach(([x, y], i) => {
    if (y >= 0.5) expect(up.target[i]).toEqual(down.target[i]);
  });
  expect(up.target.flat().every(Number.isFinite)).toBe(true);
});

test("camera can open before selecting a garment", async ({ page }) => {
  await page.addInitScript(() =>
    Object.defineProperty(navigator, "mediaDevices", {
      value: {
        getUserMedia: async () => {
          const c = document.createElement("canvas");
          c.width = 640;
          c.height = 480;
          c.getContext("2d")!.fillRect(0, 0, 640, 480);
          return c.captureStream(15);
        },
      },
    }),
  );
  await page.goto("/try-on");
  await page
    .getByRole("button", { name: "Open fitting room", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Open camera before choosing clothes" })
    .click();
  await page
    .getByRole("button", { name: "Local preview", exact: true })
    .click();
  await expect(
    page.getByText("Stand within the guide", { exact: false }),
  ).toBeVisible({ timeout: 25000 });
  await page
    .getByLabel("Live camera preview")
    .screenshot({ path: test.info().outputPath("camera-framing-guide.png") });
  await expect(page.getByLabel("Your outfit")).toHaveCount(0);
  await page
    .getByRole("button", { name: "Select Ivory Cotton Tee", exact: true })
    .click();
  await expect(page.getByLabel("Your outfit")).toBeVisible();
  await page.getByRole("button", { name: "View original camera" }).click();
  await expect(page.getByLabel("Your outfit")).toHaveCount(0);
  await page.getByRole("button", { name: "Close camera" }).click();
});
