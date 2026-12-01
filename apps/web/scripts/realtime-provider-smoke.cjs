/* Explicit live-provider smoke: fake microphone, text input, no website mutations. */
const { chromium } = require("@playwright/test");
const { spawnSync } = require("node:child_process");

(async () => {
  const origin = process.env.E2E_BASE_URL || "http://localhost:3002";
  const models = (await (await fetch(`${origin}/api/v1/vell/models`)).json())
    .data;
  const male = models.filter((model) => model.presentation === "MALE");
  if (!male.length) throw new Error("NO_REGISTERED_MALE_MODEL");
  const browser = await chromium.launch({
    args: [
      "--use-fake-ui-for-media-stream",
      "--use-fake-device-for-media-stream",
    ],
  });
  try {
    const context = await browser.newContext({ permissions: ["microphone"] });
    const page = await context.newPage();
    await page.goto(`${origin}/vell`);
    const offer = await page.evaluate(async () => {
      const pc = new RTCPeerConnection();
      const media = await navigator.mediaDevices.getUserMedia({ audio: true });
      media.getTracks().forEach((track) => pc.addTrack(track, media));
      const dc = pc.createDataChannel("oai-events");
      window.__vellSmoke = { pc, media, dc, events: [] };
      dc.onmessage = (event) => {
        try {
          window.__vellSmoke.events.push(JSON.parse(event.data));
        } catch {}
      };
      const sdp = await pc.createOffer();
      await pc.setLocalDescription(sdp);
      return sdp.sdp;
    });
    const python =
      "import asyncio,json,sys\nfrom app.modules.vell.voice_service import get_provider\nfrom app.core.errors import AppError\ntry:\n answer=asyncio.run(get_provider().connect(sys.stdin.read()))\n print(json.dumps({'sdp':answer,'type':'answer'}))\nexcept AppError as exc:\n print(json.dumps({'error':exc.code}));sys.exit(1)";
    const exchange = spawnSync(
      "docker",
      ["compose", "exec", "-T", "api", "python", "-c", python],
      { cwd: "../..", input: offer, encoding: "utf8", timeout: 35000 },
    );
    let answer;
    try {
      answer = JSON.parse(exchange.stdout);
    } catch {
      throw new Error("SIGNALING_COMMAND_FAILED");
    }
    if (answer.error) throw new Error(answer.error);
    const result = await page.evaluate(
      async ({ answer, models }) => {
        const { pc, dc, events } = window.__vellSmoke;
        await pc.setRemoteDescription(answer);
        const deadline = Date.now() + 30000;
        while (dc.readyState !== "open") {
          if (Date.now() > deadline) throw new Error("CHANNEL_TIMEOUT");
          await new Promise((resolve) => setTimeout(resolve, 100));
        }
        dc.send(
          JSON.stringify({
            type: "conversation.item.create",
            item: {
              type: "message",
              role: "user",
              content: [
                {
                  type: "input_text",
                  text: "Please select a male model for me.",
                },
              ],
            },
          }),
        );
        dc.send(JSON.stringify({ type: "response.create" }));
        const answered = new Set();
        while (Date.now() < deadline) {
          for (const event of events.splice(0)) {
            if (event.type === "error")
              throw new Error("REALTIME_PROVIDER_EVENT_ERROR");
            if (
              event.type !== "response.done" ||
              event.response?.status !== "completed"
            )
              continue;
            for (const item of event.response.output || []) {
              if (item.type !== "function_call" || answered.has(item.call_id))
                continue;
              answered.add(item.call_id);
              const args = JSON.parse(item.arguments || "{}");
              if (item.name === "select_model") {
                const isMale =
                  args.presentation === "MALE" ||
                  models.some(
                    (model) =>
                      model.presentation === "MALE" &&
                      (model.model_id === args.model_id ||
                        model.name === args.model_name),
                  );
                return {
                  ok: isMale,
                  tool: item.name,
                  actual_provider: true,
                  website_mutated: false,
                  microphone: "synthetic",
                  input: "text",
                };
              }
              if (item.name !== "get_studio_context")
                throw new Error("UNEXPECTED_TOOL:" + item.name);
              dc.send(
                JSON.stringify({
                  type: "conversation.item.create",
                  item: {
                    type: "function_call_output",
                    call_id: item.call_id,
                    output: JSON.stringify({
                      status: "ok",
                      model_options: models.map((model) => ({
                        model_id: model.model_id,
                        name: model.name,
                        presentation: model.presentation,
                      })),
                      signed_in: true,
                    }),
                  },
                }),
              );
              dc.send(JSON.stringify({ type: "response.create" }));
            }
          }
          await new Promise((resolve) => setTimeout(resolve, 100));
        }
        throw new Error("FUNCTION_SELECTION_TIMEOUT");
      },
      { answer, models },
    );
    console.log(JSON.stringify(result));
    if (!result.ok) process.exitCode = 1;
  } finally {
    for (const context of browser.contexts())
      for (const page of context.pages()) {
        await page
          .evaluate(() => {
            const smoke = window.__vellSmoke;
            smoke?.media.getTracks().forEach((track) => track.stop());
            smoke?.dc.close();
            smoke?.pc.close();
          })
          .catch(() => {});
      }
    await browser.close();
  }
})().catch((error) => {
  console.error(JSON.stringify({ ok: false, error: error.message }));
  process.exitCode = 1;
});
