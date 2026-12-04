import { test, expect } from "@playwright/test";
import {
  LiveAISession,
  type ConnectCallbacks,
  type VideoConnection,
  type LivePhase,
} from "../src/lib/live-ai-session";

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
    .getByRole("button", { name: "Try On Now: Ivory Cotton Tee" })
    .click();
  await page.getByRole("button", { name: "Snap · Áo 3D trực tiếp" }).click();
  await expect(page.getByLabel("Snap 3D fitting pilot")).toBeVisible();
  await page.locator(".ai-fitting .ai-primary").click();
  await expect(page.getByRole("status")).toContainText("Lens");
  await expect(page.locator(".ai-fitting .ai-primary")).toBeEnabled();
});
