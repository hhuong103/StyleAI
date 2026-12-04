import { expect, test, type Page } from "@playwright/test";

// Fixtures exercise the real API boundary without inventing production products.
const product = (
  id: string,
  name: string,
  category: string,
  slot: string,
  enabled = true,
) => ({
  id,
  name,
  category,
  color: "NAVY",
  price_vnd: 349000,
  price_source: "REAL",
  available: true,
  image: { url: "/images/try-on/navy-puffer.png", alt_text: name },
  variants: [{ active: true, available: true, size_code: "M" }],
  description: `Details for ${name}`,
  rack_assets: enabled
    ? {
        arAsset: "/images/try-on/navy-puffer.png",
        tryOnEnabled: true,
        metadata: {
          slot,
          x: 50,
          y: 45,
          width: 40,
          anchorX: 50,
          anchorY: 50,
          zIndex: 2,
        },
      }
    : {},
});
const products = [
  product("top-a", "Oxford shirt", "SHIRT", "top"),
  product("top-b", "Linen shirt", "SHIRT", "top"),
  product("pants-a", "Wide trousers", "TROUSERS", "bottom"),
  product("dress-a", "Evening dress", "DRESS", "dress"),
  product("coat-a", "Wool coat", "COAT", "outerwear", false),
];

async function mockCamera(page: Page, denied = false) {
  await page.addInitScript((deny) => {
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
          if (deny) throw new DOMException("Denied", "NotAllowedError");
          const canvas = document.createElement("canvas");
          canvas.width = 640;
          canvas.height = 480;
          state.testStream = canvas.captureStream(1);
          return state.testStream;
        },
      },
    });
  }, denied);
}

test.beforeEach(async ({ page }) => {
  await page.route("**/api/v1/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    return route.fulfill({
      json: {
        data: path.endsWith("/products") ? products : null,
        meta: { total: products.length },
      },
    });
  });
});

test("catalog selection, keyboard, details, category restoration and layout", async ({
  page,
}) => {
  await page.goto("/try-on");
  await expect(
    page.getByRole("heading", { name: "Oxford shirt" }),
  ).toBeVisible();
  const rack = page.getByRole("region", { name: "Clothing rack" });
  await rack.focus();
  await page.keyboard.press("ArrowRight");
  await expect(
    page.getByRole("heading", { name: "Linen shirt" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "View Details" }).click();
  await expect(page.getByRole("dialog")).toContainText("Available sizes: M");
  await expect(
    page.getByRole("link", { name: "Open product page" }),
  ).toHaveAttribute("href", "/shop/top-b");
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Hoodies", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "No garments in this category yet" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "All garments", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Linen shirt" }),
  ).toBeVisible();
  await expect(
    page.locator(".rack-garment[data-selected=true]"),
  ).toHaveAttribute("aria-label", "Select Linen shirt");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  await page.screenshot({
    path: `test-results/rack-${test.info().project.name}.png`,
    fullPage: true,
  });
});

test("drag snaps, click selects and center opens details", async ({ page }) => {
  await page.goto("/try-on");
  const rack = page.getByRole("region", { name: "Clothing rack" });
  await expect(
    page.getByRole("heading", { name: "Oxford shirt" }),
  ).toBeVisible();
  const box = (await rack.boundingBox())!;
  await page.mouse.move(box.x + box.width / 2, box.y + 150);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 - 120, box.y + 150, { steps: 8 });
  await page.mouse.up();
  await expect(
    page.getByRole("heading", { name: "Linen shirt" }),
  ).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.locator(".rack-garment[data-selected=true]").click();
  await expect(page.getByRole("dialog")).toBeVisible();
});

test("camera preserves layers, replaces conflicts and stops media", async ({
  page,
}) => {
  await mockCamera(page);
  await page.goto("/try-on");
  await page.getByRole("button", { name: "Try On Now: Oxford shirt" }).click();
  await expect(
    page.locator('.fitting-overlay[data-product-id="top-a"]'),
  ).toBeVisible();
  await page.getByRole("slider", { name: "Size Oxford shirt" }).fill("70");
  await expect(page.locator(".fitting-overlay")).toHaveAttribute(
    "style",
    /width: 70%/,
  );
  await page.getByRole("button", { name: "Pants", exact: true }).click();
  await page.getByRole("button", { name: "Try On Now: Wide trousers" }).click();
  await expect(page.locator(".fitting-overlay")).toHaveCount(2);
  await page.getByRole("button", { name: "Shirts", exact: true }).click();
  await page.getByRole("button", { name: "Next garment" }).click();
  await page.getByRole("button", { name: "Try On Now: Linen shirt" }).click();
  await expect(
    page.locator('.fitting-overlay[data-product-id="top-b"]'),
  ).toBeVisible();
  await expect(
    page.locator('.fitting-overlay[data-product-id="pants-a"]'),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => (window as unknown as { cameraCalls: number }).cameraCalls,
    ),
  ).toBe(1);
  await page.getByRole("button", { name: "Dresses", exact: true }).click();
  await page.getByRole("button", { name: "Try On Now: Evening dress" }).click();
  await expect(page.locator(".fitting-overlay")).toHaveCount(1);
  await expect(page.locator(".fitting-overlay")).toHaveAttribute(
    "data-product-id",
    "dress-a",
  );
  await page.getByRole("button", { name: "Close camera" }).click();
  expect(
    await page.evaluate(() =>
      (window as unknown as { testStream: MediaStream }).testStream
        .getTracks()
        .every((t) => t.readyState === "ended"),
    ),
  ).toBeTruthy();
});

test("camera denial and unavailable AR asset are honest", async ({ page }) => {
  await mockCamera(page, true);
  await page.goto("/try-on");
  await page.getByRole("button", { name: "Outerwear", exact: true }).click();
  await page.getByRole("button", { name: "Try On Now: Wool coat" }).click();
  await expect(page.locator(".fitting-error[role=status]")).toContainText(
    "verified hanger-free AR asset",
  );
  expect(
    await page.evaluate(
      () => (window as unknown as { cameraCalls: number }).cameraCalls,
    ),
  ).toBe(0);
  await page.getByRole("button", { name: "Shirts", exact: true }).click();
  await page.getByRole("button", { name: "Try On Now: Oxford shirt" }).click();
  await expect(page.locator(".fitting-error[role=alert]")).toContainText(
    "Camera access was denied",
  );
});

test("loading, server error, retry and broken image", async ({ page }) => {
  let fail = true;
  await page.route("**/api/v1/products?**", async (route) => {
    if (fail) {
      await route.fulfill({
        status: 503,
        json: { error: { message: "Unavailable" } },
      });
    } else
      await route.fulfill({
        json: {
          data: [{ ...products[0], image: { url: "/missing-image.png" } }],
          meta: { total: 1 },
        },
      });
  });
  await page.goto("/try-on");
  await expect(page.locator(".rack-state[role=alert]")).toContainText(
    "couldn’t load",
  );
  fail = false;
  await page.getByRole("button", { name: "Retry collection" }).click();
  await expect(page.getByText("Image unavailable")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Next garment" }),
  ).toBeDisabled();
});

test("legacy route and reduced motion", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/vell/fitting-room");
  await expect(page).toHaveURL(/\/try-on$/);
  await expect(page.locator(".rack-garment").first()).toBeVisible();
  expect(
    await page
      .locator(".rack-garment")
      .first()
      .evaluate((el) => getComputedStyle(el).transitionDuration),
  ).toBe("0s");
});

test("touch swipe snaps and a side garment moves into focus", async ({
  page,
  context,
}) => {
  await page.goto("/try-on");
  await expect(
    page.getByRole("heading", { name: "Oxford shirt" }),
  ).toBeVisible();
  const rack = page.getByRole("region", { name: "Clothing rack" });
  const box = (await rack.boundingBox())!;
  const session = await context.newCDPSession(page);
  const x = box.x + box.width / 2,
    y = box.y + 150;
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
  await expect(
    page.getByRole("heading", { name: "Linen shirt" }),
  ).toBeVisible();
  const side = page.getByRole("button", {
    name: "Select Oxford shirt",
    exact: true,
  });
  const bounds = (await side.boundingBox())!;
  await page.mouse.click(
    Math.max(box.x + 5, bounds.x + bounds.width / 2),
    bounds.y + bounds.height / 2,
  );
  await expect(
    page.getByRole("heading", { name: "Oxford shirt" }),
  ).toBeVisible();
});

test("pagination loads later products and preserves supplied side images", async ({
  page,
}) => {
  await page.route("**/api/v1/products?**", (route) => {
    const secondPage =
      new URL(route.request().url()).searchParams.get("page") === "2";
    const first = {
      ...products[0],
      rack_assets: {
        ...products[0].rack_assets,
        leftImage: "/images/try-on/orange-shell.png",
        rightImage: "/images/try-on/green-hoodie.png",
      },
    };
    return route.fulfill({
      json: { data: secondPage ? [products[1]] : [first], meta: { total: 2 } },
    });
  });
  await page.goto("/try-on");
  await expect(page.locator(".fitting-count")).toContainText("1 / 2");
  await page.getByRole("button", { name: "Next garment" }).click();
  await expect(
    page.getByRole("heading", { name: "Linen shirt" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Select Oxford shirt" }).locator("img"),
  ).toHaveAttribute("src", "/images/try-on/orange-shell.png");
});

test("closing during permission request stops a late camera stream", async ({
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
  await page.getByRole("button", { name: "Try On Now: Oxford shirt" }).click();
  await expect(page.getByText("Waiting for camera permission…")).toBeVisible();
  await page.getByRole("button", { name: "Close camera" }).click();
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
    .toBeTruthy();
  await expect(page.getByLabel("Live camera preview")).toHaveCount(0);
});
