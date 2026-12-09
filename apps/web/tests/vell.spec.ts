import { expect, test } from "@playwright/test";
import {
  rosterEverydayGarments,
  rosterShoppingTargets,
} from "../src/lib/vell-roster-shopping";

test("all roster Everyday garments have individual contours and product pages", async ({
  request,
}) => {
  const response = await request.get("/api/v1/vell/models");
  expect(response.ok()).toBe(true);
  const { data } = await response.json();
  const roster = data.filter((entry: { full_body_image_url: string }) =>
    entry.full_body_image_url.includes("/asian-roster/"),
  );
  expect(roster).toHaveLength(20);
  for (const entry of roster) {
    const garments = rosterEverydayGarments(
      entry.presentation,
      entry.display_age,
    );
    const targets = rosterShoppingTargets(
      `model-${entry.model_id}`,
      garments,
      ["everyday"],
      entry.presentation,
      entry.display_age,
    );
    expect(targets.length, entry.name).toBeGreaterThanOrEqual(3);
    expect(targets).toHaveLength(garments.length);
    for (const target of targets) {
      expect(new URL(target.url).pathname).toMatch(
        /\/(?:products\/|productpage\.)/,
      );
      expect(
        target.polygons
          .flat()
          .every(([x, y]) => x >= 0 && x <= 1 && y >= 0 && y <= 1),
      ).toBe(true);
    }
    expect(
      targets.find((target) => target.name === "Closed-toe shoes")?.polygons,
    ).toHaveLength(2);
  }
});

test("all categorized roster garments expose bounded contours and headwear links", async ({
  request,
}) => {
  const response = await request.get("/api/v1/vell/models");
  expect(response.ok()).toBe(true);
  const { data } = await response.json();
  const roster = data.filter((entry: { full_body_image_url: string }) =>
    entry.full_body_image_url.includes("/asian-roster/"),
  );
  let headwear = 0;
  for (const model of roster) {
    for (const look of model.wardrobe_looks) {
      const targets = rosterShoppingTargets(
        look.id,
        look.garments,
        look.categories,
        model.presentation,
        model.display_age,
      );
      expect(targets, `${model.name} · ${look.label}`).toHaveLength(
        look.garments.length,
      );
      for (const target of targets) {
        expect(() => new URL(target.url)).not.toThrow();
        expect(target.polygons.length).toBeGreaterThan(0);
        expect(
          target.polygons
            .flat()
            .every(([x, y]) => x >= 0 && x <= 1 && y >= 0 && y <= 1),
        ).toBe(true);
        if (
          /\b(cap|hat|beanie|visor|fedora|beret|headband)\b/i.test(target.name)
        ) {
          headwear++;
          if (look.categories.includes("athletic")) {
            expect(target.retailer).toBe("Nike");
            expect(target.url).toMatch(/^https:\/\/www\.nike\.com\/w\?/);
          } else {
            expect(target.url).toMatch(
              /^https:\/\/(?:www\.)?(?:gap|nike)\.com\//,
            );
          }
          expect(target.polygons[0].length).toBeGreaterThanOrEqual(8);
        }
      }
    }
  }
  expect(headwear).toBeGreaterThan(0);
});

test("Trang Le Athletic separates cap, leggings and paired shoes", () => {
  const targets = rosterShoppingTargets(
    "roster-female-32-athletic",
    [
      "berry running jacket",
      "cream performance top",
      "black training leggings",
      "berry running shoes",
      "white running cap",
    ],
    ["athletic"],
    "FEMALE",
    32,
  );
  const cap = targets.find((target) => target.name === "white running cap")!;
  const leggings = targets.find(
    (target) => target.name === "black training leggings",
  )!;
  const shoes = targets.find(
    (target) => target.name === "berry running shoes",
  )!;
  expect(cap.url).toContain("nike.com/w?");
  expect(cap.polygons[0].length).toBeGreaterThanOrEqual(8);
  expect(leggings.polygons.flat().every(([, y]) => y <= 0.91)).toBe(true);
  expect(shoes.polygons).toHaveLength(2);
  expect(shoes.polygons.flat().every(([, y]) => y >= 0.9)).toBe(true);
});

test("special silhouettes use skirt, wide-leg and long outerwear contours", () => {
  const party = rosterShoppingTargets(
    "roster-female-32-party",
    ["copper pleated midi skirt", "black velvet top"],
    ["party"],
    "FEMALE",
    32,
  );
  const skirt = party.find((target) => /skirt/.test(target.name))!;
  expect(
    Math.max(...skirt.polygons.flat().map(([x]) => x)),
  ).toBeGreaterThanOrEqual(0.7);
  expect(Math.max(...skirt.polygons.flat().map(([, y]) => y))).toBeLessThan(
    0.9,
  );

  const street = rosterShoppingTargets(
    "roster-female-32-street",
    ["wide-leg jeans", "hoodie"],
    ["street"],
    "FEMALE",
    32,
  );
  const wide = street.find((target) => /wide-leg/.test(target.name))!;
  expect(
    Math.max(...wide.polygons.flat().map(([x]) => x)),
  ).toBeGreaterThanOrEqual(0.68);

  const sleep = rosterShoppingTargets(
    "roster-female-32-sleep",
    ["open robe", "drawstring lounge trousers"],
    ["sleep"],
    "FEMALE",
    32,
  );
  const robe = sleep.find((target) => /robe/.test(target.name))!;
  expect(
    Math.max(...robe.polygons.flat().map(([, y]) => y)),
  ).toBeGreaterThanOrEqual(0.8);
});

test("Trang Le cap hotspot opens its similar Nike search", async ({
  page,
  context,
  isMobile,
}) => {
  await page.goto("/vell");
  await page.getByRole("button", { name: "Choose model" }).click();
  await page
    .getByRole("dialog", { name: "Models" })
    .getByRole("button", { name: /Trang Le/ })
    .click();
  if (isMobile) await page.getByRole("button", { name: /Outfits \d/ }).click();
  await page.getByRole("button", { name: "Athletic", exact: true }).click();
  await page.getByRole("button", { name: "View Berry sprint" }).click();
  const shopping = page.getByLabel("Shop this outfit");
  const cap = shopping.getByRole("link", { name: /white running cap/ });
  await expect(cap).toHaveAttribute("href", /nike\.com\/w\?/);
  await expect(cap.locator("polygon")).toHaveCount(1);
  // The cap sits behind the wide desktop header; the SVG link also supports
  // keyboard focus/activation, including on touch layouts.
  await cap.focus();
  await expect(page.getByRole("tooltip")).toContainText("white running cap");
  await context.route("https://www.nike.com/**", (route) =>
    route.fulfill({ contentType: "text/html", body: "<h1>Nike test</h1>" }),
  );
  const popup = page.waitForEvent("popup");
  await cap.press("Enter");
  const retailer = await popup;
  await expect(retailer).toHaveURL(/nike\.com\/w\?/);
  await retailer.close();
});

test("the former Collection URL opens VELL", async ({ page }) => {
  await page.goto("/shop");
  await expect(page).toHaveURL(/\/vell$/);
  await page.getByRole("button", { name: "Options", exact: true }).click();
  await expect(
    page.getByRole("link", { name: "Home", exact: true }),
  ).toHaveAttribute("href", "/");
  await page.goto("/catalog");
  await expect(page.getByText("PRODUCT CATALOG")).toBeVisible();
});

test("Models can recover from a gateway error without reloading the studio", async ({
  page,
}) => {
  let requests = 0;
  await page.route("**/api/v1/vell/models", (route) => {
    requests++;
    return requests === 1
      ? route.fulfill({
          status: 502,
          contentType: "text/html",
          body: "<h1>Bad Gateway</h1>",
        })
      : route.continue();
  });
  await page.goto("/vell");
  await page.getByRole("button", { name: "Choose model", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Models" });
  await expect(dialog.getByRole("alert")).toContainText(
    "Unable to load models",
  );
  await dialog.getByRole("button", { name: "Reload models" }).click();
  await dialog.getByRole("button", { name: "Alex", exact: true }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.locator(".vell-profile strong")).toContainText("Alex");
  expect(requests).toBe(2);
});

test("VELL switches between studio backdrops and restores the selection", async ({
  page,
}) => {
  await page.goto("/vell");
  const picker = page.getByRole("button", { name: "Change backdrop" });
  const dialog = page.getByRole("dialog", { name: "Backdrops" });
  const backdrop = page.locator(".vell-backdrop");
  await expect(backdrop).toHaveAttribute("data-backdrop", "skyline");
  await picker.click();
  await expect(
    dialog.getByRole("button", { name: "Skyline studio" }),
  ).toHaveAttribute("aria-pressed", "true");
  for (const image of await dialog.locator("img").all()) {
    await expect
      .poll(() =>
        image.evaluate((node) => (node as HTMLImageElement).naturalWidth),
      )
      .toBeGreaterThan(0);
  }
  await dialog.getByRole("button", { name: "Fashion studio" }).click();
  const currentImage = backdrop.locator(".vell-backdrop-current img");
  await expect(currentImage).toHaveAttribute(
    "src",
    /vell-fashion-studio-v2\.png/,
  );
  await expect(dialog).toHaveCount(0);
  await page.reload();
  await expect(backdrop).toHaveAttribute("data-backdrop", "fashion");
  await picker.click();
  await dialog.getByRole("button", { name: "Runway" }).click();
  await expect(currentImage).toHaveAttribute("src", /vell-studio-runway\.webp/);
  for (const [label, id] of [
    ["Party", "party"],
    ["Event", "event"],
    ["Cafe", "cafe"],
    ["Street", "street"],
  ]) {
    await picker.click();
    await dialog
      .getByRole("button", { name: new RegExp(`^${label} ·`) })
      .click();
    await expect(currentImage).toHaveAttribute(
      "src",
      new RegExp(`vell-backdrop-${id}\\.webp`),
    );
  }
  await page.reload();
  await expect(backdrop).toHaveAttribute("data-backdrop", "street");
});

test("VELL shows eight illustrative looks with the compact controls", async ({
  page,
  isMobile,
}) => {
  await page.goto("/vell");
  if (isMobile) await page.getByRole("button", { name: /Outfits 8/ }).click();
  await expect(
    page.getByRole("button", { name: "View Casual streetwear" }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".vell-outfit-card")).toHaveCount(8);
  await expect(page.locator(".vell-categories button")).toHaveCount(7);
  expect(
    await page
      .locator(".vell-categories")
      .evaluate((element) => element.scrollWidth <= element.clientWidth),
  ).toBe(true);
  await expect(page.locator(".vell-groups")).toHaveCount(0);
  await expect(page.locator(".vell-group-items a")).toHaveCount(0);
  await page.getByRole("button", { name: "Formal" }).click();
  await expect(page.locator(".vell-outfit-card")).toHaveCount(3);
  if (isMobile)
    await page.getByRole("button", { name: "Close outfits" }).click();
  await page.getByRole("button", { name: "Reset" }).click();
  if (isMobile) await page.getByRole("button", { name: /Outfits 8/ }).click();
  await expect(
    page.getByRole("button", { name: "View Casual streetwear" }),
  ).toHaveAttribute("aria-pressed", "true");
});

test("demo outfits restore their own similar shopping links", async ({
  page,
  isMobile,
}) => {
  await page.goto("/vell");
  if (isMobile) await page.getByRole("button", { name: /Outfits 8/ }).click();
  await page.getByRole("button", { name: "View City denim" }).click();
  await expect(
    page.getByRole("img", { name: /Illustrative look: City denim/ }),
  ).toBeVisible();
  await page.getByRole("button", { name: /SAVE TO LIBRARY/ }).click();
  await page.reload();
  // Reload returns to the default outfit. Use the compact library shortcut to
  // restore the saved denim look rather than saving that default outfit too.
  if (!isMobile) await page.setViewportSize({ width: 1024, height: 900 });
  await page
    .getByRole("button", { name: "Open saved library", exact: true })
    .click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "City denim" })
    .click();
  await expect(
    page.getByRole("img", { name: /Illustrative look: City denim/ }),
  ).toBeVisible();
  await expect(page.locator(".vell-regions a")).toHaveCount(3);
  await expect(page.locator(".vell-regions a").first()).toHaveAttribute(
    "aria-label",
    /similar product/,
  );
});

test("VELL does not invent products when the real catalog is unavailable", async ({
  page,
  isMobile,
}) => {
  await page.goto("/vell");
  if (isMobile) await page.getByRole("button", { name: /Outfits 8/ }).click();
  await expect(page.getByRole("group", { name: "Nguồn outfit" })).toHaveCount(
    0,
  );
  await expect(page.locator(".vell-grid .vell-outfit-card")).toHaveCount(8);
  await expect(page.locator(".vell-grid .vell-outfit-card.live")).toHaveCount(
    0,
  );
});

test("male presets can be selected in the studio", async ({ page }) => {
  await page.goto("/vell");
  await page.getByRole("button", { name: "Choose model", exact: true }).click();
  await expect(page.locator(".vell-model-picker button")).toHaveCount(28);
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Marcus", exact: true })
    .click();
  await expect(page.locator(".vell-profile strong")).toContainText("Marcus");
  await expect(
    page.locator(".vell-model > .vell-avatar-current"),
  ).toHaveAttribute("src", /marcus-everyday.svg$/);
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("outfit reveal and camera distance controls work", async ({
  page,
  isMobile,
}) => {
  await page.goto("/vell");
  if (isMobile) await page.getByRole("button", { name: /Outfits 8/ }).click();
  await page.getByRole("button", { name: "View City denim" }).click();
  const avatar = page.locator(".vell-avatar-current");
  await expect(avatar).toHaveAttribute("src", /denim.png$/);
  await expect(page.locator(".vell-outfit-glow")).toHaveCount(1);
  await expect(page.locator(".vell-outfit-glow")).toHaveCSS(
    "animation-name",
    "vell-outfit-light",
  );
  await expect(page.locator(".vell-outfit-glow")).toHaveCSS(
    "mask-image",
    "none",
  );
  if (!isMobile) {
    await page.locator(".vell-model").evaluate((element) =>
      element.getAnimations({ subtree: true }).forEach((animation) => {
        animation.pause();
        animation.currentTime = 500;
      }),
    );
    await page.screenshot({
      path: "../../docs/screenshots/vell-outfit-glow.png",
    });
  }
  await expect(page.locator(".vell-profile > img")).toHaveAttribute(
    "src",
    /denim.png$/,
  );
  await expect(page.locator(".vell-avatar-previous")).toHaveCount(0, {
    timeout: 3000,
  });
  await expect(page.locator(".vell-outfit-glow")).toHaveCount(0);
  await expect(page.locator(".vell-zoom")).toHaveCount(0);
  await page.locator(".vell-stage").hover();
  const scale = async () =>
    Number(
      (await page.locator(".vell-model").getAttribute("style"))?.match(
        /scale\(([\d.]+)\)/,
      )?.[1],
    );
  await page.mouse.wheel(0, -400);
  await expect.poll(scale).toBeGreaterThan(1);
  await page.mouse.wheel(0, 800);
  await expect.poll(scale).toBeLessThan(1);
  await page.getByRole("button", { name: "Reset", exact: true }).click();
  await expect(page.locator(".vell-model")).toHaveAttribute(
    "style",
    /scale\(1\)/,
  );
});

test("Studio preserves full image detail without a Realism slider", async ({
  page,
}) => {
  await page.goto("/vell");
  const backdrop = page.locator(".vell-backdrop");
  const cool = await backdrop.evaluate(
    (element) => getComputedStyle(element).filter,
  );
  await page.getByRole("button", { name: "Filter", exact: true }).click();
  await page.getByRole("option", { name: /Warm Studio/ }).click();
  await expect(backdrop).toHaveAttribute("data-filter", "Warm Studio");
  await expect(backdrop).not.toHaveCSS("filter", cool);
  await expect(page.getByRole("slider", { name: "Realism" })).toHaveCount(0);
  const model = page.locator(".vell-model img").first();
  await expect(model).toHaveCSS("filter", /^drop-shadow\(/);
  await page.getByRole("button", { name: "Reset", exact: true }).click();
  await expect(model).toHaveCSS("filter", /^drop-shadow\(/);
  await expect(
    page.getByText("Ảnh sản phẩm giữ màu gốc", { exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByText("Chỉ áp dụng khi dịch vụ AI hỗ trợ", { exact: true }),
  ).toHaveCount(0);
});

test("studio lighting picker supports selection and keyboard dismissal", async ({
  page,
}) => {
  await page.goto("/vell");
  const trigger = page.getByRole("button", { name: "Filter", exact: true });
  await trigger.click();
  await expect(
    page.getByRole("listbox", { name: "Studio lighting" }),
  ).toBeVisible();
  await page.getByRole("option", { name: /Warm Studio/ }).click();
  await expect(trigger).toContainText("Warm Studio");
  await expect(trigger).toHaveAttribute("aria-expanded", "false");
  await expect(page.locator(".vell-backdrop")).toHaveAttribute(
    "data-filter",
    "Warm Studio",
  );
  await trigger.press("ArrowDown");
  await page.getByRole("option", { name: /Warm Studio/ }).press("Home");
  await page.getByRole("option", { name: /Cool Studio/ }).press("Enter");
  await expect(trigger).toContainText("Cool Studio");
  await trigger.click();
  await page.getByRole("option", { name: /Cool Studio/ }).press("Escape");
  await expect(trigger).toBeFocused();
  await expect(page.getByRole("listbox")).toHaveCount(0);
});
import {
  illustrativeShopping,
  safeShoppingUrl,
} from "../src/lib/vell-shopping";

test("shopping suggestions cover all outfits without claiming exact product identity", async () => {
  expect(Object.keys(illustrativeShopping)).toHaveLength(50);
  for (const targets of Object.values(illustrativeShopping)) {
    expect(targets.length).toBeGreaterThan(0);
    const footwear = targets.filter((target) =>
      target.id.endsWith("-footwear"),
    );
    expect(footwear).toHaveLength(1);
    expect(footwear[0].polygons).toHaveLength(2);
    for (const target of targets) {
      expect(target.match).toBe("SIMILAR");
      expect(safeShoppingUrl(target.url)).toBe(true);
      expect(["www2.hm.com", "www.uniqlo.com"]).toContain(
        new URL(target.url).hostname,
      );
      expect(target.url).toMatch(/productpage\.\d+\.html|\/products\/E\d+/);
      expect(
        target.polygons.every(
          (p) =>
            p.length >= 3 &&
            p.every(([x, y]) => x >= 0 && x <= 1 && y >= 0 && y <= 1),
        ),
      ).toBe(true);
    }
  }
  for (const url of [
    "javascript:alert(1)",
    "http://example.com",
    "https://user:password@example.com",
    "not a url",
  ])
    expect(safeShoppingUrl(url)).toBe(false);
});

test("garment hotspots show similarity and open the specific product in a new tab", async ({
  page,
  context,
  isMobile,
}) => {
  await context.route("https://www2.hm.com/**", (route) =>
    route.fulfill({
      contentType: "text/html",
      body: "<h1>Retailer navigation intercepted by test</h1>",
    }),
  );
  await page.goto("/vell");
  const jacket = page.getByRole("link", {
    name: /similar product: Black bomber jacket/,
  });
  await expect(jacket).toBeVisible();
  await expect(page.locator(".vell-avatar-current")).toHaveCount(1);
  await expect(jacket).toHaveAttribute(
    "href",
    "https://www2.hm.com/en_gb/productpage.1323320001.html",
  );
  if (!isMobile) {
    await jacket.locator("circle").first().hover();
    await expect(page.getByRole("tooltip")).toContainText("SIMILAR · H&M");
    await page.screenshot({ path: "../../docs/screenshots/vell-shopping.png" });
  }
  const [popup] = await Promise.all([
    page.waitForEvent("popup", { timeout: 15000 }),
    jacket.locator("circle").first().click(),
  ]);
  await expect(popup).toHaveURL(
    "https://www2.hm.com/en_gb/productpage.1323320001.html",
  );
  expect(await popup.evaluate(() => window.opener === null)).toBe(true);
  await popup.close();
  await expect(page).toHaveURL(/\/vell$/);
  if (isMobile) await page.getByRole("button", { name: /Outfits 8/ }).click();
  await page.getByRole("button", { name: "View City denim" }).click();
  await expect(jacket).toHaveCount(0);
  const tank = page.getByRole("link", {
    name: /similar product: Black tank top/,
  });
  await expect(tank).toBeVisible();
  await expect(page.locator(".vell-avatar-current")).toHaveCount(1);
  await tank.focus();
  await expect(page.getByRole("tooltip")).toContainText("SIMILAR · UNIQLO");
  await tank.press("Escape");
  await expect(page.getByRole("tooltip")).toHaveCount(0);
  await page.mouse.move(10, 400);
  await page.locator(".vell-stage").hover();
  await page.mouse.wheel(0, -200);
  await expect(page.locator(".vell-model")).not.toHaveAttribute(
    "style",
    /scale\(1\)/,
  );
  await expect(page.locator(".vell-shopping-regions")).toHaveAttribute(
    "preserveAspectRatio",
    "xMidYMax meet",
  );
  await page.getByRole("button", { name: "Choose model", exact: true }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Marcus", exact: true })
    .click();
  await expect(page.locator(".vell-regions a")).toHaveCount(3);
});

test("shopping hotspots stay hidden while an outfit image is loading", async ({
  page,
  isMobile,
}) => {
  await page.goto("/vell");
  await expect(page.locator(".vell-regions a")).toHaveCount(4);
  // A failed replacement must never leave the next outfit's links on the old image.
  await page.route("**/images/vell-outfits/denim.png", (route) =>
    route.abort(),
  );
  if (isMobile) await page.getByRole("button", { name: /Outfits 8/ }).click();
  await page.getByRole("button", { name: "View City denim" }).click();
  await expect(page.locator(".vell-regions a")).toHaveCount(0);
  await page.getByRole("button", { name: "Reset", exact: true }).click();
  await expect(page.locator(".vell-regions a")).toHaveCount(4);
});

test("Asian roster models switch between illustrated outfits", async ({
  page,
  isMobile,
}) => {
  await page.goto("/vell");
  await page.getByRole("button", { name: "Choose model", exact: true }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: /Mai Pham/ })
    .click();
  const everydayShopping = page.getByLabel("Shop this outfit");
  await expect(
    everydayShopping.getByRole("link", { name: /Ivory shirt/ }),
  ).toHaveAttribute(
    "href",
    "https://www2.hm.com/en_us/productpage.1253187003.html",
  );
  await expect(
    everydayShopping.getByRole("link", { name: /Charcoal trousers/ }),
  ).toHaveAttribute(
    "href",
    "https://www2.hm.com/en_gb/productpage.1357269005.html",
  );
  const pumps = everydayShopping.getByRole("link", {
    name: /Closed-toe shoes/,
  });
  await expect(pumps).toHaveAttribute(
    "href",
    "https://www.aldoshoes.com/products/stessy2-0-black",
  );
  await expect(pumps.locator("polygon")).toHaveCount(2);
  if (isMobile) await page.getByRole("button", { name: /Outfits 6/ }).click();
  await expect(page.locator(".vell-outfit-card")).toHaveCount(6);
  await page.getByRole("button", { name: "Formal", exact: true }).click();
  const formal = page.getByRole("button", { name: "View Ink and pearl" });
  await expect(formal).toHaveAttribute("title", /pearl silk blouse/);
  await formal.click();
  await expect(page.locator(".vell-avatar-current")).toHaveAttribute(
    "src",
    /female-25-formal\.png$/,
  );
  if (isMobile) await page.getByRole("button", { name: /Outfits 1/ }).click();
  await page.getByRole("button", { name: "Street", exact: true }).click();
  await page.getByRole("button", { name: "View Cherry denim" }).click();
  await expect(page.locator(".vell-avatar-current")).toHaveAttribute(
    "src",
    /female-25-street\.png$/,
  );
  await expect(page.getByText("Mua theo outfit")).toHaveCount(0);
  const shopping = page.getByLabel("Shop this outfit");
  await expect(shopping.getByRole("link")).toHaveCount(5);
  await expect(
    shopping.getByRole("link", { name: /cream sneakers/ }),
  ).toHaveAttribute(
    "href",
    "https://www.aldoshoes.com/collections/womens-sneakers",
  );
  await expect(
    shopping.getByRole("link", { name: /wide-leg jeans/ }),
  ).toHaveAttribute(
    "href",
    /https:\/\/www\.gap\.com\/browse\/search\.do\?searchText=/,
  );
  const jeans = shopping.getByRole("link", { name: /wide-leg jeans/ });
  if (isMobile) await jeans.focus();
  else await jeans.locator(".vell-shopping-ring").hover();
  await expect(page.getByRole("tooltip")).toContainText("SIMILAR");
  await expect(page.getByRole("tooltip")).toContainText("dark wide-leg jeans");
  await page.context().route("https://www.gap.com/**", (route) =>
    route.fulfill({
      contentType: "text/html",
      body: "<title>Retailer test</title>",
    }),
  );
  const popup = page.waitForEvent("popup");
  await jeans.locator(".vell-shopping-ring").click();
  const retailer = await popup;
  await expect(retailer).toHaveURL(
    /https:\/\/www\.gap\.com\/browse\/search\.do/,
  );
  await retailer.close();
});

test("Huy Tran Everyday has traced garments and direct product links", async ({
  page,
}) => {
  await page.goto("/vell");
  await page.getByRole("button", { name: "Choose model", exact: true }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: /Huy Tran/ })
    .click();
  const links = page.getByLabel("Shop this outfit");
  const shirt = links.getByRole("link", { name: /Ivory shirt/ });
  await expect(shirt).toHaveAttribute(
    "href",
    /uniqlo\.com\/vn\/en\/products\/E456630/,
  );
  await expect(shirt.locator("polygon")).toHaveAttribute(
    "points",
    /^(\S+ ){20,}\S+$/,
  );
  await expect(
    links.getByRole("link", { name: /Charcoal trousers/ }),
  ).toHaveAttribute(
    "href",
    "https://www2.hm.com/en_us/productpage.1239185003.html",
  );
  const shoes = links.getByRole("link", { name: /Closed-toe shoes/ });
  await expect(shoes).toHaveAttribute(
    "href",
    "https://www.aldoshoes.com/products/alejandro-black",
  );
  await expect(shoes.locator("polygon")).toHaveCount(2);
});

// Give each model its own image-loading and interaction budget.
for (const name of [
  "Alex",
  "Minh",
  "Marcus",
  "Linh",
  "Amara",
  "Sofia",
  "VELL Utility",
]) {
  test(`each model owns a complete categorized outfit wardrobe: ${name}`, async ({
    page,
    context,
    isMobile,
  }, testInfo) => {
    await page.goto("/vell");
    test.setTimeout(180_000);
    await context.route("https://www2.hm.com/**", (route) =>
      route.fulfill({
        contentType: "text/html",
        body: "<h1>Retailer test</h1>",
      }),
    );
    await page
      .getByRole("button", { name: "Choose model", exact: true })
      .click();
    await page
      .getByRole("dialog")
      .getByRole("button", { name, exact: true })
      .click();
    if (isMobile) await page.getByRole("button", { name: /Outfits 6/ }).click();
    await expect(page.locator(".vell-outfit-card")).toHaveCount(6);
    for (const group of [
      "Everyday",
      "Athletic",
      "Sleep",
      "Formal",
      "Party",
      "Street",
    ]) {
      await page.getByRole("button", { name: group, exact: true }).click();
      const card = page.getByRole("button", {
        name: `View ${name} · ${group}`,
        exact: true,
      });
      await expect(card).toBeVisible();
      await card.click();
      await expect(page.locator(".vell-avatar-current")).toHaveAttribute(
        "src",
        new RegExp(
          `${name === "VELL Utility" ? "male" : name.toLowerCase()}-${group.toLowerCase()}.svg$`,
        ),
      );
      await expect(page.locator(".vell-profile strong")).toContainText(name);
      await expect(page.locator(".vell-profile > img")).toHaveAttribute(
        "src",
        (await page.locator(".vell-avatar-current").getAttribute("src")) || "",
      );
      const slug = name === "VELL Utility" ? "male" : name.toLowerCase();
      const targets = illustrativeShopping[`${slug}-${group.toLowerCase()}`];
      await expect(page.locator(".vell-regions a")).toHaveCount(targets.length);
      const link = page.locator(".vell-regions a").last();
      await link.focus();
      await expect(page.getByRole("tooltip")).toContainText(
        `SIMILAR · ${targets[targets.length - 1].retailer}`,
      );
      await expect(page.getByRole("tooltip")).toContainText(
        targets[targets.length - 1].name,
      );
      const [popup] = await Promise.all([
        page.waitForEvent("popup", { timeout: 15000 }),
        link.locator("circle").first().click({ timeout: 15000 }),
      ]);
      await expect(popup).toHaveURL(targets[targets.length - 1].url);
      expect(await popup.evaluate(() => window.opener === null)).toBe(true);
      await popup.close();
      if (isMobile)
        await page
          .getByRole("button", { name: /Outfits/ })
          .last()
          .click();
    }
    await page.getByRole("button", { name: "All", exact: true }).click();
    await expect(page.locator(".vell-outfit-card")).toHaveCount(6);
    if (isMobile)
      await page.getByRole("button", { name: "Close outfits" }).click();
    await page.screenshot({
      path: testInfo.outputPath("model-outfits.png"),
    });
  });
}

test("runway purchase buttons lead to official brand product pages", async ({
  page,
  context,
}) => {
  const { featuredLooks } = await import("../src/lib/runway");
  const { runwayRetailers } = await import("../src/lib/runway-retailers");
  const products = featuredLooks.flatMap((look) => look.products);
  expect(Object.keys(runwayRetailers).sort()).toEqual(
    products.map((product) => product.id).sort(),
  );
  for (const product of products) {
    const target = runwayRetailers[product.id];
    const url = new URL(target.url);
    expect(url.protocol).toBe("https:");
    expect(["www2.hm.com", "www.uniqlo.com"]).toContain(url.hostname);
    expect(url.pathname).toMatch(/productpage\.\d+\.html|products\/E\d+/);
  }
  await context.route("https://www2.hm.com/**", (route) =>
    route.fulfill({
      contentType: "text/html",
      body: "<h1>Official retailer test</h1>",
    }),
  );
  await page.goto("/outfits/coral-weekend/red-skirt");
  const purchase = page.locator(".runway-shopee");
  await expect(purchase).toContainText("H&M");
  await expect(purchase).not.toContainText("Shopee");
  const [popup] = await Promise.all([
    page.waitForEvent("popup"),
    purchase.click(),
  ]);
  await expect(popup).toHaveURL(runwayRetailers["red-skirt"].url);
  expect(await popup.evaluate(() => window.opener === null)).toBe(true);
  await popup.close();
  await page.goto("/outfits/city-denim/clean-white-tank");
  await expect(page.locator(".runway-shopee")).toContainText("UNIQLO");
  await expect(page.locator(".runway-shopee")).toHaveAttribute(
    "href",
    runwayRetailers["clean-white-tank"].url,
  );
});

for (const viewport of [
  { width: 1911, height: 951 },
  { width: 1016, height: 507 },
  { width: 900, height: 500 },
]) {
  test(`Reference layout survives desktop scaling at ${viewport.width}px`, async ({
    page,
  }) => {
    await page.setViewportSize(viewport);
    await page.goto("/vell");
    const profile = page.locator(".vell-profile");
    await expect(profile).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Talk to VELL", exact: true }),
    ).toBeVisible();
    const bounds = await profile.boundingBox();
    const wide = viewport.width >= 1100;
    if (wide) expect(bounds!.width / viewport.width).toBeCloseTo(0.32, 2);
    else expect(bounds!.width).toBeCloseTo(256, 0);
    const library = page.getByRole("button", {
      name: "Open saved library",
      exact: true,
    });
    if (viewport.width >= 1100) await expect(library).toBeHidden();
    else await expect(library).toBeVisible();
    if (wide) await expect(page.locator(".vell-filter-swatches")).toBeVisible();
    else {
      await expect(page.locator(".vell-right")).toBeHidden();
      await page.getByRole("button", { name: /Outfits 8/ }).click();
      await expect(page.locator(".vell-right")).toBeVisible();
    }
    const panel = page.locator(".vell-right");
    const cards = await page
      .locator(".vell-outfit-card")
      .evaluateAll((elements) =>
        elements.map((e) => {
          const r = e.getBoundingClientRect();
          return { top: r.top, bottom: r.bottom };
        }),
      );
    expect(cards).toHaveLength(8);
    const columns = wide ? 4 : 3;
    expect(cards[0].top).toBeCloseTo(cards[columns - 1].top, 0);
    expect(cards[columns].top).toBeGreaterThan(cards[0].top);
    const grid = panel.locator(".vell-grid");
    await expect(grid).toHaveCSS("overflow-y", "auto");
    if (!wide) {
      expect(
        await grid.evaluate(
          (element) => element.scrollHeight > element.clientHeight,
        ),
      ).toBe(true);
    }
    const lastCard = panel.locator(".vell-outfit-card").last();
    // Align the bottom explicitly: scrollIntoViewIfNeeded can treat a nearly
    // fully visible card as contained despite fractional grid dimensions.
    await lastCard.evaluate((element) =>
      element.scrollIntoView({
        block: "end",
        inline: "nearest",
        behavior: "instant",
      }),
    );
    await expect
      .poll(() =>
        lastCard.evaluate((element) => {
          const cardBounds = element.getBoundingClientRect();
          const gridBounds = element
            .closest(".vell-grid")!
            .getBoundingClientRect();
          const panelBounds = element
            .closest(".vell-right")!
            .getBoundingClientRect();
          // Allow one CSS pixel for fractional layout/scroll rounding.
          return (
            cardBounds.top >= Math.max(gridBounds.top, panelBounds.top) - 1 &&
            cardBounds.bottom <=
              Math.min(gridBounds.bottom, panelBounds.bottom) + 1
          );
        }),
      )
      .toBe(true);
    if (!wide) {
      expect(
        await grid.evaluate((element) => element.scrollTop),
      ).toBeGreaterThan(0);
    }
    if (wide) {
      const figure = await page.locator(".vell-assistant-figure").boundingBox();
      expect(figure!.height / viewport.height).toBeCloseTo(0.43, 2);
    } else {
      await page.getByRole("button", { name: "Close outfits" }).click();
      await expect(page.locator(".vell-right")).toBeHidden();
    }
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
  });
}
