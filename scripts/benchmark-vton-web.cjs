// Exercise the web preview and local CPU server with a moving catalog fixture.
// Does not open a physical camera or record frames.
const { createRequire } = require("node:module");
const { chromium } = createRequire(require.resolve("../apps/web/package.json"))(
  "@playwright/test",
);
(async () => {
  const browser = await chromium.launch();
  try {
    const p = await browser.newPage();
    await p.addInitScript(() => {
      const times = (window.metrics = {
        frames: [],
        cpu: [],
        widths: [],
        starts: [],
      });
      const fetch0 = window.fetch;
      window.fetch = async (...args) => {
        const res = await fetch0(...args);
        if (res.headers.has("X-VTON-Ms"))
          times.cpu.push(+res.headers.get("X-VTON-Ms"));
        return res;
      };
      const draw = CanvasRenderingContext2D.prototype.drawImage;
      CanvasRenderingContext2D.prototype.drawImage = function (
        source,
        ...args
      ) {
        if (source instanceof HTMLVideoElement) {
          times.starts.push(performance.now());
          times.widths.push(this.canvas.width);
        }
        const v = draw.call(this, source, ...args);
        if (source instanceof ImageBitmap)
          times.frames.push([
            performance.now(),
            performance.now() - times.starts.at(-1),
          ]);
        return v;
      };
      Object.defineProperty(navigator, "mediaDevices", {
        value: {
          async getUserMedia() {
            const im = new Image();
            im.src = "/images/vell-outfits/blue.png";
            await im.decode();
            const c = document.createElement("canvas");
            c.width = 640;
            c.height = 480;
            const ctx = c.getContext("2d");
            let i = 0;
            function paint() {
              ctx.fillStyle = "#ddd";
              ctx.fillRect(0, 0, 640, 480);
              const w = (480 * im.width) / im.height;
              ctx.drawImage(
                im,
                320 - w / 2 + Math.round(Math.sin(i++ / 12) * 6),
                0,
                w,
                480,
              );
            }
            paint();
            setInterval(paint, 33);
            return c.captureStream(30);
          },
        },
      });
    });
    await p.goto("http://127.0.0.1:3000/try-on");
    await p.getByRole("button", { name: "Try on Summit Down Puffer" }).click();
    await p.waitForFunction(
      () =>
        window.metrics.frames.length >= 25 || window.metrics.cpu.length >= 40,
      null,
      { timeout: 35000 },
    );
    console.log(
      await p.evaluate(() => {
        const { frames, cpu, widths } = window.metrics;
        const f = frames.slice(5);
        if (f.length < 2)
          throw new Error("Not enough rendered frames after warm-up");
        const median = (a) =>
          Math.round(a.sort((x, y) => x - y)[Math.floor(a.length / 2)]);
        return {
          renders: frames.length,
          requests: cpu.length,
          widths: [...new Set(widths)],
          fps: (1000 * (f.length - 1)) / (f.at(-1)[0] - f[0][0]),
          latencyMs: median(f.map((x) => x[1])),
          cpuMs: median(cpu.slice(5)),
        };
      }),
    );
  } finally {
    await browser.close();
  }
})();
