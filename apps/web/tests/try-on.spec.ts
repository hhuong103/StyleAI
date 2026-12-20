import { expect, test, type Page } from "@playwright/test";
import {
  selectForTryOn,
  updateOutfit,
  type Outfit,
  type TryOnSelection,
} from "../src/lib/clothing-rack";
import { clothing, womensJackets } from "../src/app/try-on/rack-collection";

const first = clothing[0].name;
const second = clothing[1].name;

function rack(page: Page) {
  return page.getByRole("region", { name: "Clothing rack", exact: true });
}

function selected(page: Page, name: string) {
  return page.getByRole("button", {
    name: `View details: ${name}`,
    exact: true,
  });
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
  await expect(
    page.getByRole("button", { name: "Open fitting room", exact: true }),
  ).toHaveCount(0);
  await rack(page).focus();
  await page.keyboard.press("ArrowRight");
  await expect(selected(page, second)).toHaveAttribute("aria-pressed", "true");
  await selected(page, second).click();
  const details = page.getByRole("dialog", { name: second, exact: true });
  await expect(details).toBeVisible();
  await expect(details.getByRole("img", { name: second })).toHaveAttribute(
    "src",
    clothing[1].frontImage!,
  );
  await expect(
    details.getByRole("link", { name: "Shop at Colorful Standard" }),
  ).toHaveAttribute("href", clothing[1].shoppingUrl);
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
  await expect(selected(page, womensJackets[0].name)).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await page.getByRole("button", { name: "Next garment" }).click();
  await expect(selected(page, womensJackets[1].name)).toHaveAttribute(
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
  await expect(selected(page, womensJackets[1].name)).toHaveAttribute(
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

test("Try On Now starts the selected coat once and closing releases media", async ({
  page,
}) => {
  let tokenRequests = 0;
  let failedFrames = 0;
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
          canvas.getContext("2d")!.fillRect(0, 0, 640, 480);
          state.testStream = canvas.captureStream(1);
          return state.testStream;
        },
      },
    });
  });
  await page.route("**/vton/frame/**", (route) => {
    if (failedFrames++ === 0) return route.abort("failed");
    return route.fulfill({
      headers: {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Headers":
          "Content-Type, X-Vton-Session, X-Vton-Frame-Id, X-Vton-Capture",
        "Access-Control-Allow-Methods": "POST, OPTIONS",
        "Access-Control-Expose-Headers": "*",
        "X-Vton-Session": route.request().headers()["x-vton-session"] ?? "",
        "X-Vton-Frame-Id": route.request().headers()["x-vton-frame-id"] ?? "",
        "X-Vton-Capture": route.request().headers()["x-vton-capture"] ?? "",
        "X-Vton-Garment": womensJackets[0].id,
        "X-VTON-Rendered": "true",
      },
      contentType: "image/jpeg",
      body: route.request().postDataBuffer() ?? Buffer.alloc(0),
    });
  });
  await page.goto("/try-on");
  await page
    .getByRole("button", { name: "Women’s Clothing", exact: true })
    .click();
  await selected(page, womensJackets[0].name).click();
  const calls = () =>
    page.evaluate(
      () => (window as unknown as { cameraCalls: number }).cameraCalls,
    );
  expect(await calls()).toBe(0);
  const frame = page.waitForRequest(
    (r) =>
      r.method() === "POST" &&
      r.url().endsWith(`/frame/${womensJackets[0].id}`),
  );
  await page.getByRole("button", { name: "Try On Now" }).click();
  await frame;
  const room = page.getByRole("region", { name: "Thử áo trực tiếp" });
  await expect(room.getByRole("status")).toContainText("Đang thử áo");
  expect(await calls()).toBe(1);
  expect(failedFrames).toBeGreaterThan(1);
  await page.getByRole("button", { name: "Tắt camera" }).click();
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

test("camera permission denial offers retry without a mode picker", async ({
  page,
}) => {
  await page.addInitScript(() =>
    Object.defineProperty(navigator, "mediaDevices", {
      value: {
        getUserMedia: async () => {
          throw new DOMException("Denied", "NotAllowedError");
        },
      },
    }),
  );
  await page.goto("/try-on");
  await page.getByRole("button", { name: `Try on ${first}` }).click();
  await expect(page.getByRole("dialog").getByRole("alert")).toContainText(
    "cho phép",
  );
  await expect(page.getByRole("button", { name: "Thử lại" })).toBeVisible();
  await expect(page.getByLabel("Try-on modes")).toHaveCount(0);
});

test("legacy studio link opens the store and supports CPU try-on with extension attributes", async ({
  page,
}) => {
  const warnings: string[] = [];
  page.on("console", (message) => {
    if (/hydrated|hydration/i.test(message.text()))
      warnings.push(message.text());
  });
  await page.addInitScript(() => {
    const observer = new MutationObserver(() => {
      if (!document.body) return;
      observer.disconnect();
      document.documentElement.classList.add("trancy-vi");
      document.documentElement.dataset.beInstalled = "true";
      document.body.setAttribute("data-liner-extension-version", "7.18.66");
      document.body.setAttribute("data-gr-ext-installed", "");
    });
    observer.observe(document, { childList: true, subtree: true });
  });
  await page.goto("/try-on?view=studio");
  await expect(selected(page, first)).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.locator("html")).toHaveClass(/trancy-vi/);
  await expect(page.locator("body")).toHaveAttribute(
    "data-liner-extension-version",
    "7.18.66",
  );
  await page.getByRole("button", { name: `Try on ${first}` }).click();
  await expect(
    page.getByRole("region", { name: "Thử áo trực tiếp" }),
  ).toBeVisible();
  expect(warnings).toEqual([]);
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
  await expect(
    selected(page, clothing[clothing.length - 1].name),
  ).toHaveAttribute("aria-pressed", "true");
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
  await page.goto("/try-on");
  await page.getByRole("button", { name: `Try on ${first}` }).click();
  const room = page.getByRole("region", { name: "Thử áo trực tiếp" });
  await expect(room.getByRole("status")).toContainText("Đang mở camera");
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
