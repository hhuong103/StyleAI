import { test, expect } from "@playwright/test";
test("AR dataset replaces catalog and provides working transparent assets", async ({
  page,
}) => {
  let catalogRequests = 0;
  page.on("request", (r) => {
    if (r.url().includes("/api/v1/products")) catalogRequests++;
  });
  await page.goto("/try-on");
  await expect(
    page.getByRole("heading", { name: "Ivory Cotton Tee" }),
  ).toBeVisible();
  await expect(page.locator(".fitting-count")).toHaveText("1 / 6");
  await page.getByRole("button", { name: "View Details" }).click();
  await expect(page.getByRole("dialog")).toContainText("AI-generated AR asset");
  await expect(
    page.getByRole("link", { name: "Download transparent PNG" }),
  ).toHaveAttribute("href", "/images/ar-dataset/v1/tshirt.png");
  await page.keyboard.press("Escape");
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
    path: `test-results/ar-dataset-${test.info().project.name}.png`,
    fullPage: true,
  });
});
