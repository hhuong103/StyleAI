import { test, expect } from "@playwright/test";
import { ApiError } from "../src/lib/api";
import { providerMessage } from "../src/lib/decart-live";
import {
  LiveAISession,
  type ConnectCallbacks,
  type VideoConnection,
  type LivePhase,
} from "../src/lib/live-ai-session";

test("Live AI API errors use English messages instead of backend text", () => {
  for (const [status, code, expected] of [
    [401, "UNAUTHORIZED", "Sign in to Vell before starting Live AI."],
    [503, "LIVE_NOT_CONFIGURED", "Live AI is not enabled on the server yet."],
    [
      429,
      "LIVE_RATE_LIMITED",
      "You have opened too many sessions. Try again later.",
    ],
    [
      503,
      "LIVE_PROVIDER_AUTH",
      "The server does not have access to Live AI yet.",
    ],
    [503, "LIVE_PROVIDER_CREDITS", "The Live AI account needs more credits."],
    [
      502,
      "LIVE_PROVIDER_UNAVAILABLE",
      "Could not connect to Live AI. Try again.",
    ],
    [500, "UNKNOWN", "Could not start Live AI. Try again later."],
  ] as const) {
    expect(
      providerMessage(new ApiError(status, code, "Backend error text")),
    ).toBe(expected);
  }
});

function fakeStream() {
  let stopped = false;
  const track = {
    stop: () => {
      stopped = true;
    },
    addEventListener() {},
  };
  return {
    stream: {
      getTracks: () => [track],
      getVideoTracks: () => [track],
    } as unknown as MediaStream,
    stopped: () => stopped,
  };
}

test("late AI connection is closed after stop, and stale output is never displayed", async () => {
  const camera = fakeStream(),
    remote = fakeStream();
  let resolve!: (connection: VideoConnection) => void;
  let callbacks!: ConnectCallbacks;
  let disconnected = false;
  let displayed = false;
  const session = new LiveAISession(
    {
      camera: async () => camera.stream,
      connect: async (_s, _r, cb) => {
        callbacks = cb;
        return new Promise((r) => {
          resolve = r;
        });
      },
    },
    {
      local() {},
      remote: (s) => {
        displayed = !!s;
      },
      state() {},
      quality() {},
      elapsed() {},
    },
  );
  await session.openCamera();
  const pending = session.start({ image: new Blob(), prompt: "shirt" }, 120);
  session.stop();
  callbacks.remote(remote.stream);
  resolve({
    disconnect: () => {
      disconnected = true;
    },
    setImage: async () => {},
  });
  await pending;
  expect(camera.stopped()).toBe(true);
  expect(remote.stopped()).toBe(true);
  expect(disconnected).toBe(true);
  expect(displayed).toBe(false);
  session.dispose();
});

test("AI becomes live only when output plays and changing garment reuses connection", async () => {
  const camera = fakeStream(),
    remote = fakeStream();
  let phase: LivePhase = "off",
    changes = 0,
    connects = 0;
  const session = new LiveAISession(
    {
      camera: async () => camera.stream,
      connect: async (_s, _r, cb) => {
        connects++;
        cb.remote(remote.stream);
        return {
          disconnect() {},
          setImage: async () => {
            changes++;
          },
        };
      },
    },
    {
      local() {},
      remote() {},
      state: (p) => {
        phase = p;
      },
      quality() {},
      elapsed() {},
    },
  );
  await session.openCamera();
  const ref = { image: new Blob(), prompt: "shirt" };
  await session.start(ref, 120);
  expect(phase).toBe("connecting");
  session.markRendered();
  expect(phase).toBe("live");
  expect(await session.change(ref)).toBe(true);
  expect(changes).toBe(1);
  expect(connects).toBe(1);
  session.dispose();
  expect(camera.stopped()).toBe(true);
  expect(remote.stopped()).toBe(true);
});

test("pending camera permission cannot leak a camera after closing", async () => {
  const camera = fakeStream();
  let resolve!: (s: MediaStream) => void;
  const session = new LiveAISession(
    {
      camera: () =>
        new Promise((r) => {
          resolve = r;
        }),
      connect: async () => {
        throw new Error("must not connect");
      },
    },
    { local() {}, remote() {}, state() {}, quality() {}, elapsed() {} },
  );
  const pending = session.openCamera();
  session.dispose();
  resolve(camera.stream);
  await pending;
  expect(camera.stopped()).toBe(true);
});

test("Snap pilot reports missing Lens", async ({ page }) => {
  await page.route("**/try-on/snap-config", (route) =>
    route.fulfill({ json: { configured: false } }),
  );
  await page.goto("/try-on");
  await page
    .getByRole("button", { name: "Open fitting room", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Try On Now: Ivory Cotton Tee" })
    .click();
  await page.getByRole("button", { name: "Snap · Live 3D garment" }).click();
  await expect(page.getByLabel("Snap 3D fitting pilot")).toBeVisible();
  await page.locator(".ai-fitting .ai-primary").click();
  await expect(
    page.getByLabel("Snap 3D fitting pilot").getByRole("status"),
  ).toContainText("Lens");
  await expect(page.locator(".ai-fitting .ai-primary")).toBeEnabled();
});

test("try-on opens AI with the selected garment without requesting camera or tokens", async ({
  page,
}) => {
  let tokenRequests = 0;
  let cameraRequests = 0;
  await page.exposeFunction("recordCameraRequest", () => cameraRequests++);
  await page.route("**/api/v1/vell/live-try-on/token", (route) =>
    route.fulfill({
      status: 500,
      json: { error: { message: "Unexpected token request" } },
    }),
  );
  await page.route("**/api/v1/vell/live-try-on/status", (route) =>
    route.fulfill({
      json: { data: { configured: false, maxSessionSeconds: 120 } },
    }),
  );
  page.on("request", (request) => {
    if (request.url().endsWith("/live-try-on/token")) tokenRequests++;
  });
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: {
        getUserMedia: () => {
          void (
            window as unknown as { recordCameraRequest: () => Promise<void> }
          ).recordCameraRequest();
          throw new Error("Unexpected camera access");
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
    .getByRole("button", { name: "Live AI try-on", exact: true })
    .click();
  const room = page.getByRole("region", { name: "Live AI fitting room" });
  await expect(room).toBeVisible();
  await expect(room).toContainText("Live AI is not enabled yet");
  await expect(room.locator(".ai-selected")).toContainText("Ivory Cotton Tee");
  await expect(
    room.getByRole("button", { name: "Start Live AI" }),
  ).toBeDisabled();
  await page
    .getByRole("region", { name: "The Fitting Room", exact: true })
    .getByRole("button", { name: "Next garment", exact: true })
    .click();
  const selectedName = await page
    .locator(".rack-product-information h1")
    .innerText();
  await expect(room.locator(".ai-selected")).toContainText(selectedName);
  await room
    .getByRole("button", { name: "Ivory Cotton Tee", exact: true })
    .click();
  await expect(page.locator(".rack-product-information h1")).toHaveText(
    "Ivory Cotton Tee",
  );
  expect(tokenRequests).toBe(0);
  expect(cameraRequests).toBe(0);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: test.info().outputPath(`ai-room-${test.info().project.name}.png`),
    fullPage: true,
  });
  await room.getByRole("button", { name: "Close fitting room" }).click();
  await expect(room).toHaveCount(0);
});

test("AI camera denial is recoverable and never starts generation", async ({
  page,
}) => {
  let tokenRequests = 0;
  page.on("request", (request) => {
    if (request.url().includes("/live-try-on/token")) tokenRequests++;
  });
  await page.route("**/api/v1/vell/live-try-on/token", (route) =>
    route.fulfill({
      status: 500,
      json: { error: { message: "Unexpected token request" } },
    }),
  );
  await page.route("**/api/v1/vell/live-try-on/status", (route) =>
    route.fulfill({
      json: { data: { configured: true, maxSessionSeconds: 120 } },
    }),
  );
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
  await page
    .getByRole("button", { name: "Open fitting room", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Try On Now: Ivory Cotton Tee" })
    .click();
  await page
    .getByRole("button", { name: "Live AI try-on", exact: true })
    .click();
  const room = page.getByRole("region", { name: "Live AI fitting room" });
  await room.getByRole("button", { name: "Open camera", exact: true }).click();
  await expect(room.getByRole("alert")).toContainText(
    "Could not open the camera",
  );
  expect(tokenRequests).toBe(0);
  await expect(
    room.getByRole("button", { name: "Open camera", exact: true }),
  ).toBeEnabled();
  await expect(
    room.getByRole("button", { name: "Start Live AI" }),
  ).toBeDisabled();
});

test("photo AI uploads, generates, compares and downloads", async ({
  page,
}) => {
  const image =
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=";
  let generationRequests = 0;
  await page.route("**/api/v1/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/photo-try-on/status"))
      return route.fulfill({ json: { data: { configured: true } } });
    if (path.endsWith("/auth/csrf"))
      return route.fulfill({ json: { data: { csrf_token: "test" } } });
    if (path.endsWith("/photo-try-on")) {
      generationRequests++;
      expect(route.request().method()).toBe("POST");
      expect(route.request().postDataJSON()).toMatchObject({
        consent: true,
        person: image,
        garment: expect.stringMatching(/^data:image\/png;base64,/),
      });
      return route.fulfill({ json: { data: { image } } });
    }
    return route.fulfill({ json: { data: null } });
  });
  await page.goto("/try-on");
  await page
    .getByRole("button", { name: "Open fitting room", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Try On Now: Ivory Cotton Tee" })
    .click();
  await page
    .getByRole("button", { name: "AI Photo · High quality", exact: true })
    .click();
  const room = page.getByRole("region", { name: "AI photo try-on" });
  const generate = room.getByRole("button", {
    name: "Generate AI try-on image",
    exact: true,
  });
  await expect(generate).toBeDisabled();
  await room
    .locator("input[type=file]")
    .first()
    .setInputFiles({
      name: "person.png",
      mimeType: "image/png",
      buffer: Buffer.from(image.split(",")[1], "base64"),
    });
  await expect(room.getByAltText("Your original photo")).toBeVisible();
  await expect(generate).toBeDisabled();
  expect(generationRequests).toBe(0);
  await room.getByRole("checkbox").check();
  await generate.click();
  await expect(
    room.getByRole("link", { name: "Download result image" }),
  ).toHaveAttribute("href", image);
  await room.getByRole("button", { name: "Compare before / after" }).click();
  await expect(room.locator(".photo-original")).toBeHidden();
  expect(generationRequests).toBe(1);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: test.info().outputPath(`photo-ai-${test.info().project.name}.png`),
    fullPage: true,
  });
});

test("free demo is opt-in and imports real image files for comparison", async ({
  page,
}) => {
  let paidCalls = 0;
  page.on("request", (r) => {
    if (
      r.url().includes("/photo-try-on") ||
      r.url().includes("/live-try-on/token")
    )
      paidCalls++;
  });
  await page.route("https://fashn-ai-fashn-vton-1-5.hf.space/**", (r) =>
    r.fulfill({
      contentType: "text/html",
      body: "<h1>Mock community demo</h1>",
    }),
  );
  await page.goto("/try-on");
  await page
    .getByRole("button", { name: "Open fitting room", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Try On Now: Ivory Cotton Tee" })
    .click();
  const room = page.getByRole("region", { name: "Free AI try-on" });
  await expect(room).toBeVisible();
  await expect(room.locator("iframe")).toHaveCount(0);
  await expect(
    room.getByRole("link", { name: "Download the selected garment image" }),
  ).toHaveAttribute("href", "/images/ar-dataset/v1/tshirt.png");
  await room
    .getByRole("button", { name: "Open the demo on this page" })
    .click();
  await expect(room.locator("iframe")).toHaveAttribute(
    "src",
    "https://fashn-ai-fashn-vton-1-5.hf.space",
  );
  await room.getByRole("button", { name: "Close the embedded demo" }).click();
  await room
    .getByLabel("Choose an original photo to compare")
    .setInputFiles("public/images/ar-dataset/v1/tshirt.png");
  await expect(room.getByAltText("Your original photo")).toBeVisible();
  await room
    .getByLabel("Import the result image from the demo")
    .setInputFiles("public/images/ar-dataset/v1/shirt.png");
  await expect(
    room.getByAltText("Try-on image imported from the demo"),
  ).toBeVisible();
  await room.getByRole("button", { name: "Compare before / after" }).click();
  await expect(room.locator(".photo-original")).toBeHidden();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: test.info().outputPath(`free-demo-${test.info().project.name}.png`),
    fullPage: true,
  });
  await room
    .getByRole("button", { name: "Clear photos from the fitting room" })
    .click();
  await expect(
    room.getByAltText("Try-on image imported from the demo"),
  ).toHaveCount(0);
  expect(paidCalls).toBe(0);
});
