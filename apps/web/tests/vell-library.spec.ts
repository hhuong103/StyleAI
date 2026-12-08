import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  // The compact desktop layout exposes the library/favorites shortcut.
  // Wide desktop intentionally hides it; its saved footer entry is covered below.
  if (page.viewportSize()!.width >= 1100)
    await page.setViewportSize({ width: 1024, height: 900 });
  await page.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/vell/models")) {
      await route.fulfill({
        json: {
          data: [
            {
              model_id: "han",
              name: "Han Seo-yeon",
              presentation: "FEMALE",
              display_age: 23,
              full_body_image_url: "/images/vell-model.png",
              portrait_url: "/images/vell-model.png",
            },
          ],
        },
      });
    } else {
      await route.fulfill({
        status: 401,
        json: { error: { code: "UNAUTHORIZED", message: "Login required" } },
      });
    }
  });
  await page.goto("/vell");
  await expect(page.locator(".vell-profile strong")).toContainText(
    "Han Seo-yeon",
  );
});

test("favorites and library persist independently and can be restored and removed", async ({
  page,
}) => {
  const favorite = page.getByRole("button", {
    name: "Add outfit to favorites",
    exact: true,
  });
  await favorite.click();
  const heart = page.locator(".vell-favorite-icon");
  await expect(heart).toHaveCSS("fill", "rgb(251, 113, 133)");
  await expect(heart).toHaveCSS("stroke", "rgb(251, 113, 133)");
  await expect(
    page.getByRole("button", {
      name: "Remove outfit from favorites",
      exact: true,
    }),
  ).toHaveAttribute("aria-pressed", "true");
  await page
    .getByRole("button", { name: "SAVE TO LIBRARY", exact: true })
    .click();
  await page.reload();
  await expect(heart).toHaveCSS("fill", "rgb(251, 113, 133)");
  await expect(
    page.getByRole("button", {
      name: "Remove outfit from favorites",
      exact: true,
    }),
  ).toHaveAttribute("aria-pressed", "true");
  await page
    .getByRole("button", { name: "SAVED TO LIBRARY", exact: true })
    .click();
  const library = page.getByRole("dialog", { name: "Library", exact: true });
  await expect(
    library.getByRole("heading", { name: "Favorites (1)", exact: true }),
  ).toBeVisible();
  await expect(
    library
      .locator(".vell-library")
      .nth(1)
      .getByRole("button", { name: "Remove", exact: true }),
  ).toHaveCount(1);
  await library
    .getByRole("button", { name: /^Remove from favorites / })
    .click();
  await expect(
    library.getByText("No favorites yet.", { exact: false }),
  ).toBeVisible();
  await library
    .locator(".vell-library")
    .nth(1)
    .getByRole("button", { name: "Remove", exact: true })
    .click();
  await expect(
    library.getByText("No illustrative looks saved yet."),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(library).toBeHidden();
  await expect(favorite).toHaveAttribute("aria-pressed", "false");
  await expect(heart).toHaveCSS("fill", "none");
  await expect(heart).toHaveCSS("stroke", "rgb(255, 255, 255)");
  await expect(
    page.getByRole("button", { name: "SAVE TO LIBRARY", exact: true }),
  ).toBeVisible();
  await favorite.click();
  await page
    .getByRole("button", { name: "Open saved library", exact: true })
    .click();
  await library
    .locator(".vell-library")
    .first()
    .getByRole("button", { name: "Casual streetwear", exact: true })
    .click();
  await expect(library).toBeHidden();
  await expect(
    page.getByRole("button", {
      name: "Remove outfit from favorites",
      exact: true,
    }),
  ).toBeVisible();
});

test("storage failure does not report a successful favorite or save", async ({
  page,
}) => {
  await page.evaluate(() => {
    Storage.prototype.setItem = () => {
      throw new DOMException("Storage blocked", "QuotaExceededError");
    };
  });
  await page
    .getByRole("button", { name: "Add outfit to favorites", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Add outfit to favorites", exact: true }),
  ).toHaveAttribute("aria-pressed", "false");
  await expect(page.locator(".toast")).toContainText(
    "Unable to save favorites",
  );
  await page
    .getByRole("button", { name: "SAVE TO LIBRARY", exact: true })
    .click();
  await expect(page.locator(".toast")).toContainText(
    "Unable to save your library",
  );
  await expect(
    page.getByRole("button", { name: "SAVE TO LIBRARY", exact: true }),
  ).toBeVisible();
});

test("heart color follows the selected outfit", async ({ page }) => {
  await page
    .getByRole("button", { name: "Add outfit to favorites", exact: true })
    .click();
  await expect(page.locator(".vell-favorite-icon")).toHaveCSS(
    "fill",
    "rgb(251, 113, 133)",
  );
  const outfits = page.getByRole("button", { name: /Outfits 8/ });
  if (await outfits.isVisible()) await outfits.click();
  await page
    .getByRole("button", { name: "View Sage satin", exact: true })
    .click();
  await expect(page.locator(".vell-favorite-icon")).toHaveCSS("fill", "none");
  await page
    .getByRole("button", { name: "Add outfit to favorites", exact: true })
    .click();
  await expect(page.locator(".vell-favorite-icon")).toHaveCSS(
    "fill",
    "rgb(251, 113, 133)",
  );
  await page
    .getByRole("button", { name: "Remove outfit from favorites", exact: true })
    .click();
  await expect(page.locator(".vell-favorite-icon")).toHaveCSS("fill", "none");
});

test("library preserves existing saves and displays English labels and empty states", async ({
  page,
}, testInfo) => {
  await page.route("**/api/v1/auth/me", (route) =>
    route.fulfill({ json: { data: { id: "user-1" } } }),
  );
  await page.route("**/api/v1/vell/saved-looks", (route) =>
    route.fulfill({ json: { data: [] } }),
  );
  await page.route("**/api/v1/vell/saved-outfits", (route) =>
    route.fulfill({ json: { data: [] } }),
  );
  await page.evaluate(() =>
    localStorage.setItem(
      "vell-demo-library",
      JSON.stringify(["sage", "marcus-party"]),
    ),
  );
  await page.reload();
  await page
    .getByRole("button", { name: "Open saved library", exact: true })
    .click();
  const library = page.getByRole("dialog", { name: "Library", exact: true });
  await expect(
    library.getByRole("button", { name: "Sage satin", exact: true }),
  ).toBeVisible();
  await expect(
    library.getByRole("button", { name: "Marcus · Party", exact: true }),
  ).toBeVisible();
  await expect(
    library.getByText("No outfits saved with the assistant yet."),
  ).toBeVisible();
  await expect(library.getByText("No try-on images saved yet.")).toBeVisible();
  const ui = await page
    .locator(".vell-shell")
    .evaluate((root) =>
      [
        (root as HTMLElement).innerText,
        ...Array.from(
          root.querySelectorAll("[aria-label], [title]"),
          (element) =>
            `${element.getAttribute("aria-label") || ""} ${element.getAttribute("title") || ""}`,
        ),
      ].join("\n"),
    );
  expect(ui).not.toMatch(/[ĂăĐđĨĩŨũƠơƯư\u1ea0-\u1ef9]/u);
  await page.screenshot({ path: testInfo.outputPath("library-english.png") });
  await library
    .getByRole("button", { name: "Remove", exact: true })
    .first()
    .click();
  await library
    .getByRole("button", { name: "Remove", exact: true })
    .first()
    .click();
  await expect(
    library.getByText("No illustrative looks saved yet."),
  ).toBeVisible();
});

test("server errors are displayed in English", async ({ page }) => {
  await page.route("**/api/v1/auth/me", (route) =>
    route.fulfill({ json: { data: { id: "user-1" } } }),
  );
  await page.route("**/api/v1/vell/saved-looks", (route) =>
    route.fulfill({
      status: 503,
      json: {
        error: {
          code: "UNAVAILABLE",
          message: "Máy chủ tạm thời không phản hồi.",
        },
      },
    }),
  );
  await page.reload();
  await page
    .getByRole("button", { name: "Open saved library", exact: true })
    .click();
  await expect(page.getByRole("dialog").getByRole("alert")).toHaveText(
    "The service is temporarily unavailable. Please try again.",
  );
});

test("saving a generated look sends one request and updates the library", async ({
  page,
}) => {
  await page.route("**/api/v1/auth/me", (route) =>
    route.fulfill({ json: { data: { id: "user-1" } } }),
  );
  await page.route("**/api/v1/auth/csrf", (route) =>
    route.fulfill({ json: { data: { csrf_token: "test" } } }),
  );
  await page.route("**/api/v1/vell/sessions", (route) =>
    route.fulfill({
      json: {
        data: {
          session_id: "session-1",
          model_id: "han",
          version: 1,
          outfit_id: null,
        },
      },
    }),
  );
  await page.route("**/api/v1/vell/recommendations", (route) =>
    route.fulfill({ json: { data: { outfits: [] } } }),
  );
  await page.route("**/api/v1/vell/saved-outfits", (route) =>
    route.fulfill({ json: { data: [] } }),
  );
  let requests = 0;
  let release!: () => void;
  const pending = new Promise<void>((resolve) => {
    release = resolve;
  });
  const saved = {
    saved_look_id: "saved-1",
    result_id: "job-1",
    name: "Generated look",
  };
  await page.route("**/api/v1/vell/saved-looks", async (route) => {
    if (route.request().method() === "POST") {
      requests++;
      expect(route.request().postDataJSON()).toEqual({
        result_id: "job-1",
        name: "Generated look",
      });
      await pending;
      await route.fulfill({ status: 201, json: { data: saved } });
    } else {
      await route.fulfill({ json: { data: requests ? [saved] : [] } });
    }
  });
  await page.evaluate(() => {
    localStorage.setItem(
      "vell-favorites-v1",
      JSON.stringify([
        {
          key: "live:Han Seo-yeon:outfit-1",
          selection: "outfit-1",
          mode: "live",
          name: "Generated look",
          image: "/images/vell-model.png",
          model: {
            model_id: "han",
            name: "Han Seo-yeon",
            presentation: "FEMALE",
            display_age: 23,
            full_body_image_url: "/images/vell-model.png",
            portrait_url: "/images/vell-model.png",
          },
          outfit: {
            outfit_id: "outfit-1",
            name: "Generated look",
            garments: [],
          },
          job: {
            id: "job-1",
            status: "SUCCEEDED",
            error: null,
            result: {
              model_id: "han",
              outfit_id: "outfit-1",
              quality_status: "PASSED",
              views: [{ view: "FRONT", url: "/images/vell-model.png" }],
            },
          },
        },
      ]),
    );
  });
  await page.reload();
  await page
    .getByRole("button", { name: "Open saved library", exact: true })
    .click();
  const library = page.getByRole("dialog", { name: "Library", exact: true });
  await library
    .getByRole("button", { name: "Generated look", exact: true })
    .click();
  await page.locator(".vell-save").evaluate((button: HTMLButtonElement) => {
    button.click();
    button.click();
  });
  await expect(
    page.getByRole("button", { name: "SAVING…", exact: true }),
  ).toBeDisabled();
  release();
  await page
    .getByRole("button", { name: "SAVED TO LIBRARY", exact: true })
    .click();
  await expect(
    library
      .locator(".vell-saved-row")
      .getByRole("button", { name: "Generated look", exact: true }),
  ).toBeVisible();
  expect(requests).toBe(1);
});
