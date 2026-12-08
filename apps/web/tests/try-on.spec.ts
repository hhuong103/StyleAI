import { expect, test, type Page } from "@playwright/test";
import {
  selectForTryOn,
  updateOutfit,
  type Outfit,
  type TryOnSelection,
} from "../src/lib/clothing-rack";
import { clothing } from "../src/app/try-on/rack-collection";

const first = "Summit Down Puffer";
const second = "Sage Utility Overshirt";

function rack(page: Page) {
  return page.getByRole("region", { name: "Clothing rack", exact: true });
}

function selected(page: Page, name: string) {
  return page.getByRole("button", {
    name: `View details: ${name}`,
    exact: true,
  });
}

async function openAI(page: Page) {
  await page.route("**/api/v1/vell/live-try-on/status", (route) =>
    route.fulfill({
      json: { data: { configured: false, maxSessionSeconds: 120 } },
    }),
  );
  // Camera preview is available without a configured paid provider.
  await page.goto("/try-on");
  await page
    .getByRole("button", { name: `Try on ${first}`, exact: true })
    .click();
  await page.getByRole("button", { name: "AI trực tiếp", exact: true }).click();
  return page.getByRole("region", { name: "Live AI fitting room" });
}

test("showroom keyboard selection, details, department restoration and layout", async ({
  page,
}) => {
  let catalogRequests = 0;
  page.on("request", (request) => {
    if (request.url().includes("/api/v1/products")) catalogRequests++;
  });
  await page.goto("/try-on");
  await expect(selected(page, first)).toHaveAttribute("aria-pressed", "true");
  await rack(page).focus();
  await page.keyboard.press("ArrowRight");
  await expect(selected(page, second)).toHaveAttribute("aria-pressed", "true");
  await selected(page, second).click();
  const details = page.getByRole("dialog", { name: second, exact: true });
  await expect(details).toBeVisible();
  await expect(details.getByRole("img", { name: second })).toHaveAttribute(
    "src",
    "/images/try-on/hanging/sage-overshirt.png",
  );
  await expect(details).toContainText("AI");
  await expect(
    details.getByRole("button", { name: "Try On Now", exact: true }),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(details).toHaveCount(0);
  await page
    .getByRole("button", { name: "Women’s Clothing", exact: true })
    .click();
  await expect(
    page.getByRole("region", { name: "Women’s jacket rack" }),
  ).toBeVisible();
  await expect(rack(page)).toHaveCount(0);
  await expect(selected(page, "Camel Belted Trench")).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await page.getByRole("button", { name: "Next garment" }).click();
  await expect(selected(page, "Rose Bouclé Jacket")).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await page
    .getByRole("button", { name: "Men’s Clothing", exact: true })
    .click();
  await expect(selected(page, second)).toHaveAttribute("aria-pressed", "true");
  await page
    .getByRole("button", { name: "Women’s Clothing", exact: true })
    .click();
  await expect(selected(page, "Rose Bouclé Jacket")).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  expect(catalogRequests).toBe(0);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});

test("drag snaps once without opening details and center opens details", async ({
  page,
}) => {
  await page.goto("/try-on");
  await expect(selected(page, first)).toBeVisible();
  const box = (await rack(page).boundingBox())!;
  const x = box.x + box.width / 2,
    y = box.y + box.height / 2;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x - 120, y, { steps: 8 });
  await page.mouse.up();
  await expect(selected(page, second)).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await selected(page, second).click();
  await expect(
    page.getByRole("dialog", { name: second, exact: true }),
  ).toBeVisible();
});

test("camera preview is opt-in, mode changes stop media, and no token is requested", async ({
  page,
}) => {
  let tokenRequests = 0;
  page.on("request", (request) => {
    if (request.url().includes("/live-try-on/token")) tokenRequests++;
  });
  await page.addInitScript(() => {
    const state = window as unknown as {
      cameraCalls: number;
      testStream: MediaStream;
    };
    state.cameraCalls = 0;
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: {
        getUserMedia: async () => {
          state.cameraCalls++;
          const canvas = document.createElement("canvas");
          canvas.width = 640;
          canvas.height = 480;
          state.testStream = canvas.captureStream(1);
          return state.testStream;
        },
      },
    });
  });
  const room = await openAI(page);
  await expect(room).toBeVisible();
  expect(
    await page.evaluate(
      () => (window as unknown as { cameraCalls: number }).cameraCalls,
    ),
  ).toBe(0);
  await room.getByRole("button", { name: "Mở camera", exact: true }).click();
  await expect(
    room.getByRole("button", { name: "Dừng và tắt camera" }),
  ).toBeVisible();
  await expect(
    room.getByRole("button", { name: "Bắt đầu Live AI" }),
  ).toBeDisabled();
  expect(
    await page.evaluate(
      () => (window as unknown as { cameraCalls: number }).cameraCalls,
    ),
  ).toBe(1);
  await page
    .getByRole("button", { name: "Thử nghiệm miễn phí", exact: true })
    .click();
  await expect(room).toHaveCount(0);
  await expect
    .poll(() =>
      page.evaluate(() =>
        (window as unknown as { testStream: MediaStream }).testStream
          .getTracks()
          .every((t) => t.readyState === "ended"),
      ),
    )
    .toBe(true);
  expect(tokenRequests).toBe(0);
});

test("hanging garments without verified AR assets offer photo mode without requesting camera", async ({
  page,
}) => {
  let cameraCalls = 0;
  await page.exposeFunction("recordCamera", () => cameraCalls++);
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: {
        getUserMedia: async () => {
          await (
            window as unknown as { recordCamera: () => Promise<void> }
          ).recordCamera();
          throw new DOMException("Denied", "NotAllowedError");
        },
      },
    });
  });
  await page.goto("/try-on");
  await page
    .getByRole("button", { name: `Try on ${first}`, exact: true })
    .click();
  await page
    .getByRole("button", { name: "Camera trên máy", exact: true })
    .click();
  await expect(page.getByRole("dialog").getByRole("status")).toContainText(
    "Chọn chế độ Ảnh AI",
  );
  await expect(
    page.getByRole("region", { name: "Body-tracked fitting preview" }),
  ).toHaveCount(0);
  expect(cameraCalls).toBe(0);
});

test("fitting room dataset loading, server error, retry and broken image fallback", async ({
  page,
}) => {
  let release!: () => void;
  const pending = new Promise<void>((resolve) => {
    release = resolve;
  });
  let fail = true;
  await page.route("**/images/ar-dataset/v1/manifest.json", async (route) => {
    if (fail) {
      await pending;
      await route.fulfill({ status: 503, json: { error: "Unavailable" } });
    } else await route.continue();
  });
  await page.route("**/images/ar-dataset/v1/tshirt.png", (route) =>
    route.fulfill({ status: 404, body: "missing" }),
  );
  await page.goto("/try-on");
  await page
    .getByRole("button", { name: "Open fitting room", exact: true })
    .click();
  const studio = page.getByRole("dialog", {
    name: "The Fitting Room",
    exact: true,
  });
  await expect(studio.getByRole("status")).toHaveText("Loading AR garments…");
  release();
  await expect(studio.getByRole("alert")).toContainText(
    "couldn’t load the AR dataset",
  );
  fail = false;
  await studio
    .getByRole("button", { name: "Retry dataset", exact: true })
    .click();
  await expect(
    studio.getByRole("heading", { name: "Ivory Cotton Tee", exact: true }),
  ).toBeVisible();
  await expect(
    studio.getByRole("button", {
      name: "Select Ivory Cotton Tee",
      exact: true,
    }),
  ).toContainText("Image unavailable");
  await expect(
    studio.getByRole("button", { name: "Next garment" }),
  ).toBeEnabled();
});

test("legacy route, reduced motion and collection wraparound", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/vell/fitting-room");
  await expect(page).toHaveURL(/\/try-on$/);
  await expect(selected(page, first)).toBeVisible();
  // Global reduced-motion styles use a near-zero duration so transition events
  // still fire; both that and an explicit zero disable perceptible motion.
  expect(
    await selected(page, first).evaluate((el) =>
      Math.max(
        ...getComputedStyle(el).transitionDuration.split(",").map(parseFloat),
      ),
    ),
  ).toBeLessThanOrEqual(0.00001);
  await page.getByRole("button", { name: "Previous garment" }).click();
  await expect(selected(page, "Blue Oxford Shirt")).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await page.getByRole("button", { name: "Next garment" }).click();
  await expect(selected(page, first)).toHaveAttribute("aria-pressed", "true");
});

test("touch swipe snaps and selecting a side garment moves it into focus", async ({
  page,
  context,
}) => {
  await page.goto("/try-on");
  await expect(selected(page, first)).toBeVisible();
  const box = (await rack(page).boundingBox())!;
  const session = await context.newCDPSession(page);
  const x = box.x + box.width / 2,
    y = box.y + box.height / 2;
  try {
    await session.send("Input.dispatchTouchEvent", {
      type: "touchStart",
      touchPoints: [{ x, y }],
    });
    for (let distance = 20; distance <= 140; distance += 20) {
      await session.send("Input.dispatchTouchEvent", {
        type: "touchMove",
        touchPoints: [{ x: x - distance, y }],
      });
    }
    await session.send("Input.dispatchTouchEvent", {
      type: "touchEnd",
      touchPoints: [],
    });
    await expect(selected(page, second)).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await page
      .getByRole("button", { name: `Select ${first}`, exact: true })
      .click();
    await expect(selected(page, first)).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByRole("dialog")).toHaveCount(0);
  } finally {
    await session.detach();
  }
});

test("outfit selection preserves layers and replaces conflicting slots", () => {
  const item = (
    productId: string,
    slot: TryOnSelection["metadata"]["slot"],
  ): TryOnSelection => ({
    productId,
    name: productId,
    arAsset: "/verified.png",
    metadata: {
      slot,
      x: 50,
      y: 45,
      width: 40,
      anchorX: 50,
      anchorY: 50,
      zIndex: 2,
    },
  });
  const top = item("top-a", "top"),
    pants = item("pants-a", "bottom"),
    coat = item("coat-a", "outerwear");
  const original: Outfit = { top, bottom: pants, outerwear: coat };
  const replacement = item("top-b", "top");
  expect(updateOutfit(original, replacement)).toEqual({
    top: replacement,
    bottom: pants,
    outerwear: coat,
  });
  expect(original.top).toBe(top);
  const dress = item("dress-a", "dress");
  expect(updateOutfit(original, dress)).toEqual({ dress, outerwear: coat });
  expect(updateOutfit({ dress, outerwear: coat }, pants)).toEqual({
    bottom: pants,
    outerwear: coat,
  });
  expect(selectForTryOn(clothing[0])).toBeNull();
});

test("closing during camera permission stops a late stream", async ({
  page,
}) => {
  await page.addInitScript(() => {
    const state = window as unknown as {
      releaseCamera: () => void;
      lateStream: MediaStream;
    };
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: {
        getUserMedia: () =>
          new Promise<MediaStream>((resolve) => {
            state.releaseCamera = () => {
              const canvas = document.createElement("canvas");
              state.lateStream = canvas.captureStream(1);
              resolve(state.lateStream);
            };
          }),
      },
    });
  });
  const room = await openAI(page);
  await room.getByRole("button", { name: "Mở camera", exact: true }).click();
  await expect(
    room.getByRole("button", { name: "Đang mở camera…", exact: true }),
  ).toBeDisabled();
  await page.getByRole("button", { name: "Close panel", exact: true }).click();
  await page.evaluate(() =>
    (window as unknown as { releaseCamera: () => void }).releaseCamera(),
  );
  await expect
    .poll(() =>
      page.evaluate(() =>
        (window as unknown as { lateStream: MediaStream }).lateStream
          .getTracks()
          .every((t) => t.readyState === "ended"),
      ),
    )
    .toBe(true);
  await expect(room).toHaveCount(0);
  await expect(page.getByRole("dialog")).toHaveCount(0);
});
