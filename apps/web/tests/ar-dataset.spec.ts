import { test, expect } from "@playwright/test";
test("fitting room loads the AR dataset without catalog requests and serves transparent assets", async ({
  page,
}) => {
  let catalogRequests = 0;
  page.on("request", (r) => {
    if (r.url().includes("/api/v1/products")) catalogRequests++;
  });
  await page.goto("/try-on");
  await expect(
    page.getByRole("button", {
      name: "Try on Summit Down Puffer",
      exact: true,
    }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Open fitting room", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Ivory Cotton Tee" }),
  ).toBeVisible();
  await expect(page.locator(".fitting-count")).toHaveText("1 / 6");
  await page.getByRole("button", { name: "View Details", exact: true }).click();
  await expect(
    page.getByRole("dialog", { name: "Ivory Cotton Tee", exact: true }),
  ).toContainText("AI-generated AR asset");
  await expect(
    page.getByRole("link", { name: "Download transparent PNG" }),
  ).toHaveAttribute("href", "/images/ar-dataset/v1/tshirt.png");
  const asset = await page.evaluate(async () => {
    const response = await fetch("/images/ar-dataset/v1/tshirt.png");
    const bitmap = await createImageBitmap(await response.blob());
    const canvas = document.createElement("canvas");
    canvas.width = bitmap.width;
    canvas.height = bitmap.height;
    const ctx = canvas.getContext("2d")!;
    ctx.drawImage(bitmap, 0, 0);
    const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
    let transparent = false,
      opaque = false;
    for (let i = 3; i < pixels.length; i += 4) {
      transparent ||= pixels[i] === 0;
      opaque ||= pixels[i] === 255;
    }
    bitmap.close();
    return {
      ok: response.ok,
      width: canvas.width,
      height: canvas.height,
      transparent,
      opaque,
    };
  });
  expect(asset).toEqual({
    ok: true,
    width: 1086,
    height: 1448,
    transparent: true,
    opaque: true,
  });
  // Close the nested product panel explicitly; Escape also reaches the
  // enclosing showroom dialog and dismisses the entire fitting room.
  await page
    .getByRole("dialog", { name: "Ivory Cotton Tee", exact: true })
    .locator(".modal-header button")
    .click();
  await expect(
    page.getByRole("dialog", { name: "Ivory Cotton Tee", exact: true }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Pants", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Charcoal Tailored Trousers" }),
  ).toBeVisible();
  expect(catalogRequests).toBe(0);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  await page.screenshot({
    path: test.info().outputPath(`ar-dataset-${test.info().project.name}.png`),
    fullPage: true,
  });
});
