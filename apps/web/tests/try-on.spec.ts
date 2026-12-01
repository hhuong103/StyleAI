import { expect, test } from "@playwright/test";
test("camera overlay resizes and closes its media tracks", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: {
        getUserMedia: async () => {
          const canvas = document.createElement("canvas");
          canvas.width = 640;
          canvas.height = 480;
          const media = canvas.captureStream(1);
          (window as unknown as { testStream: MediaStream }).testStream = media;
          return media;
        },
      },
    });
  });
  await page.goto("/try-on");
  await page.getByRole("button", { name: "Try it on" }).click();
  await expect(page.getByLabel("Live camera preview")).toBeVisible();
  await page.getByRole("slider", { name: "Garment size" }).fill("80");
  await expect(page.locator(".fitting-overlay")).toHaveAttribute(
    "style",
    /height: 80%/,
  );
  await page.getByRole("button", { name: "Close camera" }).click();
  await expect(page.getByLabel("Live camera preview")).toHaveCount(0);
  expect(
    await page.evaluate(() =>
      (window as unknown as { testStream: MediaStream }).testStream
        .getTracks()
        .every((track) => track.readyState === "ended"),
    ),
  ).toBeTruthy();
});
test("separate fitting room selects garments and handles camera denial", async ({
  page,
}) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: {
        getUserMedia: async () => {
          throw new DOMException("Denied", "NotAllowedError");
        },
      },
    });
  });
  await page.goto("/try-on");
  await expect(
    page.getByRole("heading", { name: "The Alpine Puffer" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Next garment" }).click();
  await expect(
    page.getByRole("heading", { name: "The Everyday Hoodie" }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Download transparent garment" }),
  ).toHaveAttribute("href", "/images/try-on/green-hoodie.png");
  await page.getByRole("button", { name: "Try it on" }).click();
  await expect(page.locator(".fitting-error")).toContainText(
    "Camera access was denied",
  );
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  for (const img of await page.locator(".fitting-garment img").all())
    expect(
      await img.evaluate(
        (el: HTMLImageElement) => el.complete && el.naturalWidth > 0,
      ),
    ).toBeTruthy();
  await page.screenshot({
    path: `../../docs/screenshots/try-on-${test.info().project.name}.png`,
    fullPage: true,
  });
  await page.goto("/vell/fitting-room");
  await expect(page).toHaveURL(/\/try-on$/);
});
