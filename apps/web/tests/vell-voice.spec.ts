import { test, expect, type Page } from "@playwright/test";
import { executeAdvisorTool } from "../src/components/vell/assistant/advisor-tools";
import { commandMessage } from "../src/components/vell/assistant/command-messages";
import { voiceCommandSchemas } from "../src/components/vell/assistant/voice-command-tools";
import { withSpokenWardrobeCategory } from "../src/components/vell/assistant/style-brief";

for (const [utterance, expected] of [
  ["could you suggest me an outfit for sporty", "athletic"],
  ["An outfit for activewear", "athletic"],
  ["An outfit for stargazing", "all"],
  ["could you suggest me an outfit for a party", "party"],
  ["Could you suggest a casual outfit for a party?", "party"],
  ["I need formal clothes for a birthday party", "party"],
  ["I want a comfortable outfit", "formal"],
  ["Something for coffee", "everyday"],
  ["I want to travel", "everyday"],
  ["An outfit for working out", "athletic"],
  ["For sleeping", "sleep"],
  ["For a night out", "party"],
  ["Streetwear please", "street"],
  ["Not formal, everyday please", "everyday"],
  ["Party instead of formal", "party"],
  ["Formal or party", "all"],
  ["Not formal", "all"],
]) {
  test(`Occasion correction: ${utterance}`, () => {
    expect(
      withSpokenWardrobeCategory(
        "consult_wardrobe",
        { outfit_category: "formal" },
        utterance,
        {
          outfit_category: "formal",
          age_group: "28",
          model_presentation: "FEMALE",
        },
      ),
    ).toEqual({ outfit_category: expected });
  });
}

test("Spoken category survives later age replies and incorrect AI tool arguments", () => {
  const wrong = { outfit_category: "formal", age_group: "28" };
  const category = withSpokenWardrobeCategory(
    "consult_wardrobe",
    wrong,
    "An everyday outfit please",
  ) as any;
  expect(category.outfit_category).toBe("everyday");
  expect(
    (
      withSpokenWardrobeCategory(
        "consult_wardrobe",
        wrong,
        "I am 32",
        category,
      ) as any
    ).outfit_category,
  ).toBe("everyday");
  expect(
    (
      withSpokenWardrobeCategory(
        "consult_wardrobe",
        wrong,
        "Streetwear please",
        category,
      ) as any
    ).outfit_category,
  ).toBe("street");
});

async function mockVoice(page: Page, mode = "normal", initialBrief = {}) {
  let memory: any = null;
  const outfits = new Map<string, any>();
  let jobStatus = "QUEUED";
  let jobPolls = 0;
  const jobId = "00000000-0000-4000-9000-000000000099";
  await page.route("**/api/v1/vell/outfits/*", (route) => {
    const id = route.request().url().split("/").pop()!;
    return outfits.has(id)
      ? route.fulfill({ json: { data: outfits.get(id) } })
      : route.fallback();
  });
  await page.route("**/api/v1/vell/try-ons/*", (route) =>
    route.fulfill({
      json: {
        data: { id: jobId, status: jobStatus, result: null, error: null },
      },
    }),
  );
  await page.route("**/api/v1/vell/conversations**", async (route) => {
    const request = route.request();
    const input = request.method() === "GET" ? {} : request.postDataJSON();
    if (
      request.method() === "POST" &&
      !request.url().endsWith("/actions") &&
      !request.url().endsWith("/commands")
    ) {
      memory = {
        session_id: "00000000-0000-4000-8000-000000000001",
        studio_session_id: "00000000-0000-4000-8000-000000000002",
        version: 1,
        studio_version: 1,
        selected_model_id: input.model_id,
        selected_outfit_id: null,
        selected_reference: null,
        fashion_preferences: initialBrief,
        recommended_outfits: [],
        conversation_state: {},
        current_try_on_job_id: null,
      };
    } else if (!memory)
      return route.fulfill({
        status: 404,
        json: { error: { code: "CONVERSATION_NOT_FOUND" } },
      });
    if (request.url().includes("/jobs/")) {
      jobPolls++;
      jobStatus = jobPolls > 1 ? "SUCCEEDED" : "RUNNING";
      return route.fulfill({
        json: {
          data: {
            job_id: jobId,
            status: jobStatus,
            job_status: jobStatus,
            stale: false,
            generation_complete: jobStatus === "SUCCEEDED",
            review_status: "UNREVIEWED",
            result_ready: false,
            conversation: memory,
            message: "Test-only generated response is pending review.",
          },
        },
      });
    }
    if (request.url().endsWith("/commands")) {
      const { name, arguments: args } = input.command;
      let result: any = { command: name };
      const preferences = { ...memory.fashion_preferences, ...args };
      if (
        name === "consult_wardrobe" &&
        (!preferences.outfit_category ||
          preferences.outfit_category === "all" ||
          !["MALE", "FEMALE"].includes(preferences.model_presentation) ||
          !preferences.age_group ||
          !preferences.height_cm ||
          !preferences.weight_kg)
      ) {
        memory.fashion_preferences = { ...memory.fashion_preferences, ...args };
        result = {
          ...result,
          status: "clarification_required",
          next_question: memory.fashion_preferences.model_presentation
            ? "How old are you, or what age range should I use?"
            : "Should I match outfits for male or female?",
        };
      } else if (name === "select_model") {
        const list = (
          await (
            await page.request.get("/api/v1/vell/models?presentation=MALE")
          ).json()
        ).data;
        memory.selected_model_id = list[0].model_id;
        memory.selected_reference = null;
        memory.selected_outfit_id = null;
        memory.recommended_outfits = [];
        result = { ...result, status: "model_selected", model: list[0] };
      } else if (name === "consult_wardrobe") {
        const ref = { id: "alex-formal", source: "illustrative" };
        memory.fashion_preferences = { ...memory.fashion_preferences, ...args };
        memory.selected_reference = ref;
        memory.recommended_outfits = [ref];
        memory.selected_outfit_id = ref.id;
        memory.conversation_state.view_category = "formal";
        memory.conversation_state.recommendation_source = "advisor";
        result = { ...result, status: "recommended" };
      } else if (name === "recommend_outfits") {
        const refs = [11, 12, 13].map((number) => ({
          id: `00000000-0000-4000-9000-0000000000${number}`,
          source: "catalog",
        }));
        refs.forEach((ref, index) =>
          outfits.set(ref.id, {
            outfit_id: ref.id,
            name: `Test-only travel outfit ${index + 1}`,
            garments: [],
          }),
        );
        memory.recommended_outfits = refs;
        memory.selected_reference = refs[0];
        memory.selected_outfit_id = refs[0].id;
        memory.conversation_state = {
          ...memory.conversation_state,
          recommendation_source: "advisor",
          view_category: "all",
        };
        result = {
          ...result,
          status: "recommended",
          outfits: refs.map((ref) => outfits.get(ref.id)),
        };
      } else if (name === "get_outfit_price")
        result = {
          ...result,
          status: "price_ready",
          total_price_vnd: 900000,
          currency: "VND",
          live_merchant_price_verified: false,
        };
      else if (name === "get_product_link")
        result = {
          ...result,
          status: "link_ready",
          product: {
            name: "Test-only jacket",
            url: "https://example.com/test-only-garment",
          },
        };
      else if (name === "save_outfit")
        result = {
          ...result,
          status: "saved",
          saved_outfit: {
            saved_outfit_id: "00000000-0000-4000-9000-000000000088",
            name: "Test-only saved outfit",
          },
        };
      else if (name === "replace_garment") {
        const previous = memory.selected_reference.id;
        const ref = {
          id: "00000000-0000-4000-9000-000000000014",
          source: "catalog",
        };
        const revised = {
          outfit_id: ref.id,
          name: "Test-only revised trousers",
          garments: [],
        };
        outfits.set(ref.id, revised);
        memory.recommended_outfits = memory.recommended_outfits.map(
          (item: any) => (item.id === previous ? ref : item),
        );
        memory.selected_reference = ref;
        memory.selected_outfit_id = ref.id;
        result = { ...result, status: "outfit_revised", outfit: revised };
      } else if (name === "start_virtual_tryon") {
        if (args.consent_external_processing !== true)
          return route.fulfill({
            status: 422,
            json: { error: { code: "CONSENT_REQUIRED" } },
          });
        const ref = args.outfit_index
          ? memory.recommended_outfits[args.outfit_index - 1]
          : memory.selected_reference;
        memory.selected_reference = ref;
        memory.selected_outfit_id = ref.id;
        memory.current_try_on_job_id = jobId;
        result = {
          ...result,
          status: "submitted",
          job_id: jobId,
          job_status: "QUEUED",
          generation_complete: false,
        };
      }
      memory.version++;
      memory.studio_version++;
      return route.fulfill({
        json: { data: { ...result, conversation: memory } },
      });
    }
    if (request.method() === "PATCH") {
      memory = {
        ...memory,
        ...input,
        version: memory.version + 1,
        fashion_preferences: {
          ...memory.fashion_preferences,
          ...(input.fashion_preferences || {}),
        },
        conversation_state: {
          ...memory.conversation_state,
          view_category:
            input.view_category || memory.conversation_state.view_category,
          recommendation_source:
            input.recommendation_source ||
            memory.conversation_state.recommendation_source,
        },
      };
      if (input.selected_reference)
        memory.selected_outfit_id = input.selected_reference.id;
    }
    if (request.url().endsWith("/actions")) {
      const ref = input.outfit_index
        ? memory.recommended_outfits[input.outfit_index - 1]
        : memory.selected_reference;
      memory.version++;
      if (input.action === "select_outfit") {
        memory.selected_reference = ref;
        memory.selected_outfit_id = ref.id;
        return route.fulfill({
          json: {
            data: { status: "selected", reference: ref, conversation: memory },
          },
        });
      }
      memory.conversation_state = {
        ...memory.conversation_state,
        preserved_slots: input.keep_slots || [],
        pending_edit: { slot: input.slot, color_code: input.color_code },
      };
      return route.fulfill({
        json: {
          data: { status: "catalog_selection_required", conversation: memory },
        },
      });
    }
    return route.fulfill({ json: { data: memory } });
  });
  await page.route("**/api/v1/vell/voice/config", (route) =>
    route.fulfill({
      json: { data: { configured: true, max_session_seconds: 600 } },
    }),
  );
  await page.route("**/api/v1/vell/me", (route) =>
    route.fulfill({ json: { data: { id: "test-user" } } }),
  );
  await page.route("**/api/v1/vell/voice/sessions", (route) =>
    route.fulfill({
      json: {
        data: {
          sdp: "v=0\r\nm=audio 9 UDP/TLS/RTP/SAVPF 111\r\n",
          type: "answer",
        },
      },
    }),
  );
  await page.addInitScript(
    ({ mode }) => {
      const state: any = {
        micRequests: 0,
        stopped: 0,
        closed: 0,
        sent: [],
        track: { enabled: true, onended: null, stop: () => state.stopped++ },
      };
      const media = {
        getTracks: () => [state.track],
        getAudioTracks: () => [state.track],
      };
      (window as any).voiceHarness = state;
      Object.defineProperty(navigator, "mediaDevices", {
        value: {
          getUserMedia: () => {
            state.micRequests++;
            if (mode === "denied")
              return Promise.reject(
                new DOMException("Denied", "NotAllowedError"),
              );
            if (mode === "pending")
              return new Promise((resolve) => {
                state.resolveMic = () => resolve(media);
              });
            return Promise.resolve(media);
          },
        },
      });
      class FakeAudio {
        muted = false;
        srcObject: unknown = null;
        autoplay = false;
        constructor() {
          state.audio = this;
        }
        setAttribute() {}
        removeAttribute() {}
        getAttribute(name: string) {
          return name === "src" ? (this as any).src : null;
        }
        pause() {}
        play() {
          return mode === "blocked"
            ? Promise.reject(new Error("autoplay"))
            : Promise.resolve();
        }
      }
      class FakePeer {
        connectionState = "new";
        ontrack: any;
        onconnectionstatechange: any;
        constructor() {
          state.pc = this;
        }
        addTrack() {}
        createDataChannel() {
          state.channel = {
            readyState: "open",
            send: (data: string) => state.sent.push(JSON.parse(data)),
            close: () => {},
          };
          return state.channel;
        }
        createOffer() {
          return Promise.resolve({
            type: "offer",
            sdp: "v=0\r\nm=audio 9 UDP/TLS/RTP/SAVPF 111\r\n",
          });
        }
        setLocalDescription() {
          return Promise.resolve();
        }
        setRemoteDescription() {
          this.connectionState = "connected";
          queueMicrotask(() => {
            state.channel.onopen();
            this.ontrack?.({ streams: [media] });
          });
          return Promise.resolve();
        }
        close() {
          state.closed++;
          this.connectionState = "closed";
          this.onconnectionstatechange?.();
        }
      }
      Object.defineProperty(window, "RTCPeerConnection", { value: FakePeer });
      Object.defineProperty(window, "Audio", { value: FakeAudio });
    },
    { mode },
  );
}

async function open(page: Page) {
  await page.goto("/vell");
  await expect(page.getByLabel("Mira transcript")).toHaveCount(0);
  await page.getByRole("button", { name: "Talk to VELL", exact: true }).click();
  return page.locator(".vell-assistant");
}
async function event(page: Page, value: object) {
  await page.evaluate(
    (data) =>
      (window as any).voiceHarness.channel.onmessage({
        data: JSON.stringify(data),
      }),
    value,
  );
}

test("All recognized customer speech remains visible after 100 turns and reconnect", async ({
  page,
}) => {
  await mockVoice(page);
  const assistant = await open(page);
  await expect
    .poll(() =>
      page.evaluate(() =>
        Boolean((window as any).voiceHarness.channel?.onmessage),
      ),
    )
    .toBe(true);
  await page.evaluate(() => {
    const channel = (window as any).voiceHarness.channel;
    for (let index = 0; index < 105; index++)
      channel.onmessage({
        data: JSON.stringify({
          type: "conversation.item.input_audio_transcription.completed",
          item_id: `speech-${index}`,
          transcript: `Unrelated sentence ${index}. I had a long day.`,
        }),
      });
  });
  const log = assistant.getByRole("log", { name: "Conversation transcript" });
  await expect(log.locator('[data-role="user"]')).toHaveCount(105);
  await expect(log).toContainText("Unrelated sentence 0.");
  await assistant.getByRole("button", { name: "End Conversation" }).click();
  await expect(log).toBeVisible();
  await assistant
    .getByRole("button", { name: "Talk to VELL", exact: true })
    .click();
  await expect(log.locator('[data-role="user"]')).toHaveCount(105);
});

test("Local speech that never starts falls back without trapping the conversation", async ({
  page,
}) => {
  await mockVoice(page);
  await page.route("**/api/v1/vell/voice/config", (route) =>
    route.fulfill({
      json: {
        data: {
          configured: true,
          provider: "local",
          transport: "push_to_talk",
          max_session_seconds: 600,
        },
      },
    }),
  );
  await page.addInitScript(() => {
    Object.defineProperty(window, "SpeechSynthesisUtterance", {
      value: class {
        constructor(public text: string) {}
      },
    });
    Object.defineProperty(window, "speechSynthesis", {
      value: {
        getVoices: () => [
          { name: "Microsoft Zira", lang: "en-US", localService: true },
        ],
        cancel() {},
        speak() {},
      },
    });
  });
  let speechRequests = 0;
  await page.route("**/api/v1/vell/voice/turns/speech", (route) => {
    speechRequests++;
    return route.fulfill({ json: { data: { audio: "dGVzdA==" } } });
  });
  const assistant = await open(page);
  await expect.poll(() => speechRequests).toBe(1);
  await page.evaluate(() => (window as any).voiceHarness.audio.onended());
  await expect(
    assistant.getByRole("button", { name: "Start speaking" }),
  ).toBeVisible();
});

test("A long recording continues after 20 seconds and submits every segment", async ({
  page,
}) => {
  await mockVoice(page);
  await page.route("**/api/v1/vell/voice/config", (route) =>
    route.fulfill({
      json: {
        data: {
          configured: true,
          transport: "push_to_talk",
          max_session_seconds: 600,
        },
      },
    }),
  );
  await page.addInitScript(() => {
    // Model a customer saying a phrase and then pausing. The old silence
    // monitor closed the mic here before they could resume their sentence.
    class PauseAudioContext {
      started = performance.now();
      createMediaStreamSource() {
        return { connect() {}, disconnect() {} };
      }
      createAnalyser() {
        const started = this.started;
        return {
          fftSize: 2048,
          getFloatTimeDomainData(samples: Float32Array) {
            const time = performance.now() - started;
            samples.fill(time < 800 || (time > 7000 && time < 8000) ? 0.1 : 0);
          },
        };
      }
      resume() {
        return Promise.resolve();
      }
      close() {
        return Promise.resolve();
      }
    }
    Object.defineProperty(window, "AudioContext", { value: PauseAudioContext });
    class Recorder {
      static isTypeSupported() {
        return true;
      }
      state = "inactive";
      ondataavailable?: (event: { data: Blob }) => void;
      onstop?: () => void;
      start() {
        this.state = "recording";
      }
      stop() {
        this.state = "inactive";
        queueMicrotask(() => {
          this.ondataavailable?.({ data: new Blob(["recorded segment"]) });
          this.onstop?.();
        });
      }
    }
    Object.defineProperty(window, "MediaRecorder", { value: Recorder });
  });
  let transcriptions = 0;
  await page.route("**/api/v1/vell/voice/turns/transcribe", (route) => {
    transcriptions++;
    return route.fulfill({
      json: {
        data: {
          text:
            transcriptions === 1
              ? "Hello, I had a long day."
              : "Could you suggest an outfit for a small party?",
        },
      },
    });
  });
  await page.route("**/api/v1/vell/voice/turns/chat", (route) => {
    expect(route.request().postDataJSON().messages.at(-1).content).toBe(
      "Hello, I had a long day.\nCould you suggest an outfit for a small party?",
    );
    return route.fulfill({
      json: {
        data: {
          role: "assistant",
          content: "For your party outfit, should I match male or female?",
        },
      },
    });
  });
  await page.route("**/api/v1/vell/voice/turns/speech", (route) =>
    route.fulfill({ json: { data: { audio: "dGVzdA==" } } }),
  );
  const assistant = await open(page);
  await expect(assistant).toHaveAttribute("data-state", "speaking");
  await page.evaluate(() => (window as any).voiceHarness.audio.onended());
  await page.clock.install();
  await assistant.getByRole("button", { name: "Start speaking" }).click();
  await expect(assistant.getByRole("status")).toContainText(
    "Take pauses freely",
  );
  await page.clock.fastForward(6500);
  await expect(
    assistant.getByRole("button", { name: "Send message" }),
  ).toBeVisible();
  expect(transcriptions).toBe(0);
  await page.clock.fastForward(13501);
  await expect(
    assistant.getByRole("button", { name: "Send message" }),
  ).toBeVisible();
  expect(transcriptions).toBe(0);
  await assistant.getByRole("button", { name: "Send message" }).click();
  const log = assistant.getByRole("log");
  await expect(log).toContainText("Hello, I had a long day.");
  await expect(log).toContainText(
    "Could you suggest an outfit for a small party?",
  );
  expect(transcriptions).toBe(2);
});

for (const intake of [
  { text: "male", category: "everyday", gender: "MALE" },
  { text: "female", category: "everyday", gender: "FEMALE" },
  {
    text: "could you suggest me an outfit for a party",
    category: "party",
    gender: null,
  },
  {
    text: "could you suggest me an outfit for a small party",
    category: "party",
    gender: null,
  },
  {
    text: "Actually an everyday outfit",
    category: "everyday",
    gender: null,
    typed: true,
  },
]) {
  test(`Intake reply ${intake.text} speaks only the missing question`, async ({
    page,
  }) => {
    await mockVoice(
      page,
      "normal",
      intake.typed
        ? { outfit_category: "formal" }
        : intake.gender
          ? { outfit_category: "everyday" }
          : {},
    );
    const expectedQuestion = intake.gender
      ? "How old are you, or what age range should I use?"
      : `For your ${intake.category} outfit. Should I match outfits for male or female?`;
    await page.route("**/api/v1/vell/voice/config", (route) =>
      route.fulfill({
        json: {
          data: {
            configured: true,
            max_session_seconds: 600,
            transport: "push_to_talk",
          },
        },
      }),
    );
    await page.addInitScript(() => {
      class Recorder {
        static isTypeSupported() {
          return true;
        }
        state = "inactive";
        ondataavailable?: (event: { data: Blob }) => void;
        onstop?: () => void;
        start() {
          this.state = "recording";
        }
        stop() {
          this.state = "inactive";
          queueMicrotask(() => {
            this.ondataavailable?.({ data: new Blob(["test audio"]) });
            this.onstop?.();
          });
        }
      }
      Object.defineProperty(window, "MediaRecorder", { value: Recorder });
    });
    let transcriptions = 0;
    await page.route("**/api/v1/vell/voice/turns/transcribe", (route) => {
      transcriptions++;
      expect(route.request().postDataJSON().conversation_id).toBe(
        "00000000-0000-4000-8000-000000000001",
      );
      return route.fulfill({ json: { data: { text: intake.text } } });
    });
    await page.route("**/api/v1/vell/voice/turns/chat", (route) => {
      expect(route.request().postDataJSON().messages.at(-1).content).toBe(
        intake.text,
      );
      return route.fulfill({
        json: {
          data: {
            role: "assistant",
            content: "",
            tool_calls: [
              {
                id: "gender",
                type: "function",
                function: {
                  name: "consult_wardrobe",
                  arguments: JSON.stringify({
                    outfit_category: intake.category,
                    ...(intake.gender
                      ? { model_presentation: intake.gender }
                      : {}),
                  }),
                },
              },
            ],
          },
        },
      });
    });
    const spoken: string[] = [];
    await page.route("**/api/v1/vell/voice/turns/speech", (route) => {
      spoken.push(route.request().postDataJSON().text);
      return route.fulfill({ json: { data: { audio: "dGVzdA==" } } });
    });
    const assistant = await open(page);
    await expect(assistant).toHaveAttribute("data-state", "speaking");
    await page.evaluate(() => (window as any).voiceHarness.audio.onended());
    if (intake.typed) {
      await assistant
        .getByLabel("Type a message or correct what Mira heard")
        .fill(intake.text);
      await assistant
        .getByRole("button", { name: "Send text", exact: true })
        .click();
    } else {
      await assistant.getByRole("button", { name: "Start speaking" }).click();
      await assistant.getByRole("button", { name: "Send message" }).click();
    }
    await expect(assistant.getByLabel("Mira transcript")).toHaveText(
      expectedQuestion,
    );
    await expect(assistant.getByLabel("Your last voice message")).toHaveText(
      `You said: ${intake.text}`,
    );
    await expect(assistant.getByLabel("Understood occasion")).toContainText(
      intake.category,
    );
    expect(transcriptions).toBe(intake.typed ? 0 : 1);
    expect(spoken.at(-1)).toBe(expectedQuestion);
    if (intake.text.includes("small party")) {
      await page.evaluate(() => (window as any).voiceHarness.audio.onended());
      await page.screenshot({ path: test.info().outputPath("mira-chat.png") });
    }
  });
}

test("OpenRouter records a turn and presents the spoken reply", async ({
  page,
}) => {
  await mockVoice(page);
  await page.route("**/api/v1/vell/voice/config", (route) =>
    route.fulfill({
      json: {
        data: {
          configured: true,
          max_session_seconds: 600,
          transport: "push_to_talk",
        },
      },
    }),
  );
  await page.addInitScript(() => {
    class TestRecorder {
      static isTypeSupported() {
        return true;
      }
      state = "inactive";
      ondataavailable?: (event: { data: Blob }) => void;
      onstop?: () => void;
      start() {
        this.state = "recording";
      }
      stop() {
        this.state = "inactive";
        queueMicrotask(() => {
          this.ondataavailable?.({ data: new Blob(["test audio"]) });
          this.onstop?.();
        });
      }
    }
    Object.defineProperty(window, "MediaRecorder", { value: TestRecorder });
  });
  const recordings: string[] = [];
  await page.route("**/api/v1/vell/voice/turns/transcribe", (route) => {
    recordings.push(route.request().postDataJSON().data);
    expect(route.request().postDataJSON().format).toBe("webm");
    expect(route.request().postDataJSON().conversation_id).toBe(
      "00000000-0000-4000-8000-000000000001",
    );
    if (recordings.length === 1)
      return route.fulfill({
        status: 502,
        contentType: "text/html",
        body: "<h1>Bad Gateway</h1>",
      });
    return route.fulfill({ json: { data: { text: "Hello Mira" } } });
  });
  await page.route("**/api/v1/vell/voice/turns/chat", (route) => {
    expect(route.request().postDataJSON().messages.at(-1).content).toBe(
      "Hello Mira",
    );
    return route.fulfill({
      json: { data: { role: "assistant", content: "Hello, how can I help?" } },
    });
  });
  const spokenTexts: string[] = [];
  await page.route("**/api/v1/vell/voice/turns/speech", (route) => {
    spokenTexts.push(route.request().postDataJSON().text);
    return route.fulfill({ json: { data: { audio: "dGVzdA==" } } });
  });
  await page.goto("/vell");
  const assistant = page.locator(".vell-assistant");
  const avatar = assistant.locator(".vell-assistant-figure");
  const avatarStage = avatar.locator(".mira-video-stage");
  const idleBounds = (await avatarStage.boundingBox())!;
  await assistant.getByRole("button", { name: "Talk to VELL" }).click();
  await expect(assistant).toHaveAttribute("data-state", "speaking");
  const stageSpeech = assistant.getByLabel("Mira transcript");
  await expect(stageSpeech).toContainText("I'm Mira");
  const activeBounds = (await avatarStage.boundingBox())!;
  for (const dimension of ["x", "y", "width", "height"] as const) {
    expect(activeBounds[dimension]).toBeCloseTo(idleBounds[dimension], 0);
  }
  expect(activeBounds.height).toBeGreaterThan(240);
  await expect(avatar).toHaveAttribute("data-motion", "greeting");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(avatar.locator("video")).toHaveCount(0);
  await expect(avatar.locator("img")).toBeVisible();
  await page.emulateMedia({ reducedMotion: "no-preference" });
  expect(
    await page.evaluate(() => (window as any).voiceHarness.micRequests),
  ).toBe(0);
  expect(
    await page.evaluate(() => (window as any).voiceHarness.audio.src),
  ).toBe("data:audio/mpeg;base64,dGVzdA==");
  expect(spokenTexts).toEqual([
    "Hi, I'm Mira, your VELL stylist. What occasion are you dressing for?",
  ]);
  const conversation = assistant.locator(".mira-conversation");
  const panelBounds = (await conversation.boundingBox())!;
  const figureBounds = (await avatar.boundingBox())!;
  expect(panelBounds.x).toBeGreaterThan(figureBounds.x + figureBounds.width);
  expect(panelBounds.x + panelBounds.width).toBeLessThanOrEqual(
    await page.evaluate(() => window.innerWidth),
  );
  const outfitToggle = await page.locator(".vell-mobile-toggle").boundingBox();
  if (outfitToggle) {
    expect(panelBounds.y + panelBounds.height).toBeLessThan(outfitToggle.y);
  }
  await expect(
    conversation.getByText("Speaking", { exact: true }),
  ).toBeVisible();
  await expect(conversation.getByLabel("Mira transcript")).toBeVisible();
  await expect(
    conversation.getByRole("button", { name: "End Conversation" }),
  ).toBeVisible();
  await expect(
    conversation.getByText("Voice options", { exact: true }),
  ).toBeVisible();
  await conversation.getByRole("button", { name: "Shrink chat" }).click();
  await expect(stageSpeech).toBeHidden();
  const collapsedBounds = (await conversation.boundingBox())!;
  expect(collapsedBounds.height).toBeLessThan(panelBounds.height);
  await conversation.getByRole("button", { name: "Expand chat" }).click();
  await expect(assistant).toHaveAttribute("data-chat-expanded", "true");
  const expandedBounds = (await conversation.boundingBox())!;
  expect(expandedBounds.width).toBeCloseTo(panelBounds.width, 0);
  expect(expandedBounds.height).toBeGreaterThan(collapsedBounds.height);
  const profileBounds = (await page.locator(".vell-profile").boundingBox())!;
  expect(expandedBounds.y).toBeGreaterThan(
    profileBounds.y + profileBounds.height,
  );
  await expect(stageSpeech).toBeVisible();
  await conversation.getByRole("button", { name: "Shrink chat" }).click();
  await expect(assistant).toHaveAttribute("data-chat-expanded", "false");
  expect((await conversation.boundingBox())!.height).toBeCloseTo(
    collapsedBounds.height,
    0,
  );
  await expect(
    assistant.getByRole("button", { name: "Start speaking" }),
  ).toHaveCount(0);
  await page.evaluate(() => (window as any).voiceHarness.audio.onended());
  await expect(stageSpeech).toHaveCount(0);
  await expect(avatar).toHaveAttribute("data-motion", "idle");
  await assistant.getByRole("button", { name: "Start speaking" }).click();
  await expect(avatar).toHaveAttribute("data-motion", "listening");
  await assistant.getByRole("button", { name: "Send message" }).click();
  await expect
    .poll(() => page.evaluate(() => (window as any).voiceHarness.stopped))
    .toBe(1);
  await expect(assistant).toHaveAttribute("data-state", "speaking");
  await expect(stageSpeech).toHaveText("Hello, how can I help?");
  expect(spokenTexts[1]).toBe("Hello, how can I help?");
  await expect(assistant.getByLabel("Your last voice message")).toHaveText(
    "You said: Hello Mira",
  );
  expect(recordings).toHaveLength(2);
  expect(recordings[0]).toBe(recordings[1]);
  await expect(
    assistant.getByRole("button", { name: "Start speaking" }),
  ).toHaveCount(0);
  await page.evaluate(() => (window as any).voiceHarness.audio.onended());
  await expect(stageSpeech).toHaveCount(0);
  await expect(
    assistant.getByRole("button", { name: "Start speaking" }),
  ).toBeVisible();
  await assistant.getByRole("button", { name: "End Conversation" }).click();
  await expect(assistant).toHaveAttribute("data-state", "disconnected");
});

test("Conversation memory starts fresh after reload", async ({ page }) => {
  let created = 0;
  page.on("request", (request) => {
    if (
      request.method() === "POST" &&
      request.url().endsWith("/vell/conversations")
    )
      created++;
  });
  await mockVoice(page);
  let assistant = await open(page);
  await expect(assistant).toHaveAttribute("data-state", "listening");
  const call = async (id: string, name: string, args: unknown) => {
    await event(page, { type: "response.created", response: { id } });
    await event(page, {
      type: "response.done",
      response: {
        id,
        status: "completed",
        output: [
          {
            type: "function_call",
            name,
            call_id: id,
            arguments: JSON.stringify(args),
          },
        ],
      },
    });
  };
  await call("remember", "update_style_brief", {
    occasion: "date",
    style: "Korean",
    colors: ["white", "beige"],
    budget_max: 1500000,
    currency: "VND",
  });
  await expect(assistant.locator(".assistant-brief")).toContainText("1500000");
  await call("spokenOrder", "remember_outfit_recommendations", {
    outfits: [
      { id: "cream", source: "illustrative" },
      { id: "denim", source: "illustrative" },
    ],
  });
  await call("spokenSecond", "contextual_outfit_action", {
    action: "select_outfit",
    outfit_index: 2,
  });
  await expect(
    page.getByRole("img", { name: "Illustrative look: City denim" }),
  ).toBeVisible();
  await call("choose2", "contextual_outfit_action", {
    action: "select_outfit",
    outfit_index: 2,
  });
  await expect(
    page.getByRole("img", { name: "Illustrative look: City denim" }),
  ).toBeVisible();
  await assistant.getByRole("button", { name: "End Conversation" }).click();
  await expect(assistant).toHaveAttribute("data-state", "disconnected");
  await page.reload();
  assistant = page.locator(".vell-assistant");
  await assistant
    .getByRole("button", { name: "Talk to VELL", exact: true })
    .click();
  await expect(assistant).toHaveAttribute("data-state", "listening");
  await expect(assistant.locator(".assistant-brief")).toHaveCount(0);
  expect(created).toBe(2);
  await call("changeBottom", "contextual_outfit_action", {
    action: "edit_garment",
    slot: "BOTTOM",
    color_code: "BLACK",
    keep_slots: ["INNER_TOP", "SHOES"],
  });
  await expect
    .poll(() =>
      page.evaluate(() => {
        const item = (window as any).voiceHarness.sent.find(
          (item: any) => item.item?.call_id === "changeBottom",
        );
        return item ? JSON.parse(item.item.output).status : null;
      }),
    )
    .toBe("catalog_selection_required");
});

test("Seven voice functions control the studio and report asynchronous job status", async ({
  page,
}) => {
  await mockVoice(page, "commands");
  const assistant = await open(page);
  await expect(assistant).toHaveAttribute("data-state", "listening");
  const run = async (id: string, name: string, args: object) => {
    await event(page, { type: "input_audio_buffer.speech_started" });
    await event(page, { type: "input_audio_buffer.speech_stopped" });
    await event(page, { type: "response.created", response: { id } });
    await event(page, {
      type: "response.done",
      response: {
        id,
        status: "completed",
        output: [
          {
            type: "function_call",
            name,
            call_id: id,
            arguments: JSON.stringify(args),
          },
        ],
      },
    });
    await expect
      .poll(() =>
        page.evaluate(
          (callId) =>
            !!(window as any).voiceHarness.sent.find(
              (item: any) => item.item?.call_id === callId,
            ),
          id,
        ),
      )
      .toBe(true);
    const result = await page.evaluate(
      (callId) =>
        JSON.parse(
          (window as any).voiceHarness.sent.find(
            (item: any) => item.item?.call_id === callId,
          ).item.output,
        ),
      id,
    );
    await event(page, {
      type: "response.created",
      response: { id: `ack_${id}` },
    });
    await event(page, {
      type: "response.done",
      response: { id: `ack_${id}`, status: "completed", output: [] },
    });
    return result;
  };
  expect(
    (await run("male", "select_model", { presentation: "MALE" })).status,
  ).toBe("model_selected");
  await expect(page.locator(".vell-profile strong")).toContainText("Alex");
  expect(
    (
      await run("wardrobe", "consult_wardrobe", {
        model_name: "Alex",
        model_presentation: "MALE",
        age_group: "30s",
        height_cm: 188,
        weight_kg: 83,
        outfit_category: "formal",
      })
    ).status,
  ).toBe("recommended");
  await expect(page.locator(".vell-profile img")).toHaveAttribute(
    "src",
    "/images/vell-outfits/models/alex-formal.svg",
  );
  expect(
    (
      await run("travel", "recommend_outfits", {
        occasion: "TRAVEL",
        style: "CASUAL",
        budget_max_vnd: 1500000,
      })
    ).status,
  ).toBe("recommended");
  expect((await run("price", "get_outfit_price", {})).total_price_vnd).toBe(
    900000,
  );
  expect(
    (await run("link", "get_product_link", { slot: "OUTERWEAR" })).status,
  ).toBe("link_ready");
  await expect(
    assistant.getByRole("link", { name: /Test-only jacket/ }),
  ).toHaveAttribute("href", "https://example.com/test-only-garment");
  await expect(
    assistant.getByRole("link", { name: /Test-only jacket/ }),
  ).toHaveAttribute("rel", "noopener noreferrer");
  expect(
    (
      await run("pants", "replace_garment", {
        slot: "BOTTOM",
        color_code: "BLACK",
        keep_slots: ["INNER_TOP", "SHOES"],
      })
    ).status,
  ).toBe("outfit_revised");
  expect(
    (await run("save", "save_outfit", { name: "Test-only saved outfit" }))
      .status,
  ).toBe("saved");
  expect(
    (await run("noConsent", "start_virtual_tryon", { outfit_index: 3 })).code,
  ).toBe("CONSENT_REQUIRED");
  await assistant.getByText("Voice options", { exact: true }).click();
  await assistant
    .getByRole("checkbox", {
      name: "Allow model and product images to be sent to the AI try-on service",
    })
    .check();
  const queued = await run("tryThird", "start_virtual_tryon", {
    outfit_index: 3,
  });
  expect(queued.status).toBe("submitted");
  expect(queued.conversation.selected_outfit_id).toBe(
    "00000000-0000-4000-9000-000000000013",
  );
  expect(queued.generation_complete).toBe(false);
  await expect
    .poll(
      () =>
        page.evaluate(() =>
          (window as any).voiceHarness.sent.some(
            (item: any) =>
              item.item?.role === "system" &&
              item.item.content?.[0]?.text.includes("VELL_ASYNC_JOB_UPDATE"),
          ),
        ),
      { timeout: 15000 },
    )
    .toBe(true);
  await expect(assistant.locator(".assistant-command-receipt")).toContainText(
    "The image is ready and awaiting review.",
  );
  await assistant.getByRole("button", { name: "End Conversation" }).click();
  await expect(assistant).toHaveAttribute("data-state", "disconnected");
});

test("Voice saved outfits appear in the owned library and can be restored", async ({
  page,
  isMobile,
}) => {
  const model = (
    await (await page.request.get("/api/v1/vell/models")).json()
  ).data.find((item: any) => item.name === "Han Seo-yeon");
  const saved = {
    saved_outfit_id: "00000000-0000-4000-9000-000000000088",
    name: "Voice library fixture",
    model_id: model.model_id,
    reference: { id: "street", source: "illustrative" },
  };
  await page.route("**/api/v1/auth/me", (route) =>
    route.fulfill({
      json: {
        data: {
          id: "test-only-user",
          role: "USER",
          display_name: "Test",
          email: "test@example.com",
        },
      },
    }),
  );
  await page.route("**/api/v1/vell/sessions", (route) =>
    route.fulfill({
      json: {
        data: {
          session_id: "test-only-session",
          model_id: model.model_id,
          version: 1,
          outfit_id: null,
        },
      },
    }),
  );
  await page.route("**/api/v1/vell/recommendations", (route) =>
    route.fulfill({ json: { data: { outfits: [] } } }),
  );
  await page.route("**/api/v1/vell/saved-looks", (route) =>
    route.fulfill({ json: { data: [] } }),
  );
  await page.route("**/api/v1/vell/saved-outfits", (route) =>
    route.fulfill({ json: { data: [saved] } }),
  );
  await page.route("**/api/v1/vell/saved-outfits/*", (route) =>
    route.fulfill({ json: { data: { ...saved, model, outfit: null } } }),
  );
  await page.goto("/vell");
  if (isMobile) {
    await page
      .getByRole("button", { name: "Open saved library", exact: true })
      .click();
  } else {
    await page
      .getByRole("button", { name: "SAVE TO LIBRARY", exact: true })
      .click();
    await page
      .getByRole("button", { name: "SAVED TO LIBRARY", exact: true })
      .click();
  }
  const library = page.getByRole("dialog", { name: "Library", exact: true });
  await expect(library).toBeVisible();
  await library
    .getByRole("button", { name: "Voice library fixture · Illustrative" })
    .click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.locator(".vell-profile strong")).toContainText(
    "Han Seo-yeon",
  );
});

test("Voice WebRTC handles real event sequence, interruption, captions and cleanup", async ({
  page,
}) => {
  await mockVoice(page);
  const assistant = await open(page);
  await expect(assistant).toHaveAttribute("data-state", "listening");
  await expect(
    assistant.getByRole("button", { name: "Turn on microphone", exact: true }),
  ).toHaveCount(0);
  await event(page, { type: "response.created", response: { id: "r1" } });
  await event(page, { type: "output_audio_buffer.started", response_id: "r1" });
  await expect(assistant).toHaveAttribute("data-state", "speaking");
  await event(page, {
    type: "response.output_audio_transcript.delta",
    response_id: "r1",
    item_id: "a1",
    delta: "Hello, I'm Mira.",
  });
  await expect(assistant.getByLabel("Mira transcript")).toContainText(
    "Hello, I'm Mira.",
  );
  await event(page, { type: "input_audio_buffer.speech_started" });
  await expect(assistant).toHaveAttribute("data-state", "listening");
  await event(page, {
    type: "response.output_audio_transcript.done",
    response_id: "r1",
    item_id: "a1",
    transcript: "Hello, I'm Mira. How can I help?",
  });
  await expect(assistant.getByLabel("Mira transcript")).toHaveCount(0);
  await event(page, { type: "input_audio_buffer.speech_stopped" });
  await expect(assistant).toHaveAttribute("data-state", "thinking");
  await event(page, {
    type: "conversation.item.input_audio_transcription.completed",
    item_id: "u1",
    transcript: "What should I wear to dinner?",
  });
  await event(page, { type: "response.created", response: { id: "r2" } });
  await event(page, { type: "output_audio_buffer.started", response_id: "r2" });
  await event(page, {
    type: "response.done",
    response: { id: "r2", status: "completed" },
  });
  await expect(assistant).toHaveAttribute("data-state", "speaking"); // generation finished != playback finished
  await event(page, { type: "output_audio_buffer.stopped", response_id: "r2" });
  await expect(assistant).toHaveAttribute("data-state", "listening");
  await assistant.getByText("Voice options", { exact: true }).click();
  await assistant.getByRole("button", { name: "Speaker", exact: true }).click();
  expect(
    await page.evaluate(() => (window as any).voiceHarness.audio.muted),
  ).toBe(true);
  await assistant
    .getByRole("button", { name: "Turn on microphone", exact: true })
    .click();
  expect(
    await page.evaluate(() => (window as any).voiceHarness.track.enabled),
  ).toBe(true);
  const download = page.waitForEvent("download");
  await assistant
    .getByRole("button", { name: "Download transcript (2)", exact: true })
    .click();
  expect((await download).suggestedFilename()).toBe("vell-conversation.json");
  await assistant.getByRole("button", { name: "End Conversation" }).click();
  await expect(assistant).toHaveAttribute("data-state", "disconnected");
  expect(await page.evaluate(() => (window as any).voiceHarness.stopped)).toBe(
    1,
  );
  expect(await page.evaluate(() => (window as any).voiceHarness.closed)).toBe(
    1,
  );
});

test("Voice opens sign-in and returns to VELL after authentication", async ({
  page,
}) => {
  await mockVoice(page);
  await page.route("**/api/v1/vell/me", (route) =>
    route.fulfill({ status: 401, json: { error: { code: "AUTH_REQUIRED" } } }),
  );
  await page.route("**/api/v1/auth/refresh", (route) =>
    route.fulfill({
      status: 401,
      json: { error: { code: "SESSION_EXPIRED" } },
    }),
  );
  let signedIn = false;
  await page.unroute("**/api/v1/vell/me");
  await page.route("**/api/v1/vell/me", (route) =>
    signedIn
      ? route.fulfill({ json: { data: { id: "test-user" } } })
      : route.fulfill({
          status: 401,
          json: { error: { code: "AUTH_REQUIRED" } },
        }),
  );
  await page.route("**/api/v1/auth/login", (route) => {
    signedIn = true;
    return route.fulfill({
      json: { data: { id: "test-user", display_name: "Mira test" } },
    });
  });
  await page.route("**/api/v1/auth/me", (route) =>
    signedIn
      ? route.fulfill({
          json: { data: { id: "test-user", display_name: "Mira test" } },
        })
      : route.fulfill({
          status: 401,
          json: { error: { code: "AUTH_REQUIRED" } },
        }),
  );
  await open(page);
  await expect(page).toHaveURL(/\/login\?returnTo=%2Fvell$/);
  await page.locator('input[type="email"]').fill("mira-test@example.com");
  await page.locator('input[type="password"]').fill("Voice-test-password1!");
  await page.locator("form").getByRole("button").click();
  await expect(page).toHaveURL(/\/vell$/);
  await page.getByRole("button", { name: "Talk to VELL", exact: true }).click();
  await expect(page.locator(".vell-assistant")).toHaveAttribute(
    "data-state",
    "listening",
  );
});

test("Voice renews an expired access token even when the CSRF token is stale", async ({
  page,
}) => {
  await mockVoice(page);
  await page.route("**/api/v1/auth/me", (route) =>
    route.fulfill({ json: { data: { id: "test-user" } } }),
  );
  let csrfRequests = 0;
  let refreshed = false;
  await page.route("**/api/v1/auth/csrf", (route) =>
    route.fulfill({
      json: { data: { csrf_token: ++csrfRequests === 1 ? "stale" : "fresh" } },
    }),
  );
  await page.route("**/api/v1/auth/refresh", (route) => {
    if (route.request().headers()["x-csrf-token"] !== "fresh") {
      return route.fulfill({
        status: 403,
        json: { error: { code: "CSRF_INVALID" } },
      });
    }
    refreshed = true;
    return route.fulfill({ json: { data: { id: "test-user" } } });
  });
  await page.route("**/api/v1/vell/me", (route) =>
    refreshed
      ? route.fulfill({ json: { data: { id: "test-user" } } })
      : route.fulfill({
          status: 401,
          json: { error: { code: "SESSION_EXPIRED" } },
        }),
  );
  const assistant = await open(page);
  await expect(assistant).toHaveAttribute("data-state", "listening");
  expect(csrfRequests).toBe(2);
});

test("Voice refuses to simulate a session when provider configuration is missing", async ({
  page,
}) => {
  await page.route("**/api/v1/vell/voice/config", (route) =>
    route.fulfill({ json: { data: { configured: false } } }),
  );
  const assistant = await open(page);
  await expect(assistant).toHaveAttribute("data-state", "error");
  await expect(assistant.getByRole("alert")).toContainText("not configured");
  await expect(
    assistant.getByRole("button", { name: "Talk to VELL", exact: true }),
  ).toBeEnabled();
});

test("Voice handles microphone denial", async ({ page }) => {
  await mockVoice(page, "denied");
  const assistant = await open(page);
  await expect(assistant.getByRole("alert")).toContainText("access was denied");
});

test("Voice stops late microphone permission after end", async ({ page }) => {
  await mockVoice(page, "pending");
  const assistant = await open(page);
  await expect
    .poll(() => page.evaluate(() => !!(window as any).voiceHarness.resolveMic))
    .toBe(true);
  await assistant.getByRole("button", { name: "End Conversation" }).click();
  await page.evaluate(() => (window as any).voiceHarness.resolveMic());
  await expect
    .poll(() => page.evaluate(() => (window as any).voiceHarness.stopped))
    .toBe(1);
  await expect(assistant).toHaveAttribute("data-state", "disconnected");
});

test("Advisor tool contract preserves brief and queued job truth", async () => {
  expect(
    commandMessage(
      "clarification_required",
      "Which outfit category would you like to explore?",
    ),
  ).toBe("Which outfit category would you like to explore?");
  expect(
    JSON.stringify(
      voiceCommandSchemas.get_outfit_price.parse({ outfit_index: null }),
    ),
  ).toBe("{}");
  expect(
    voiceCommandSchemas.select_model.parse({
      presentation: "MALE",
      model_id: null,
    }).presentation,
  ).toBe("MALE");
  expect(
    voiceCommandSchemas.start_virtual_tryon.safeParse({
      consent_external_processing: true,
    }).success,
  ).toBe(false);
  const first = await executeAdvisorTool(
    "update_style_brief",
    { occasion: "office", outfit_category: "formal" },
    {},
  );
  expect(first.result).toMatchObject({
    next_question: "Should I match outfits for male or female?",
  });
  const second = await executeAdvisorTool(
    "update_style_brief",
    { model_presentation: "MALE" },
    first.brief,
  );
  expect(second.result).toMatchObject({
    next_question: "How old are you?",
  });
  const third = await executeAdvisorTool(
    "update_style_brief",
    { age_group: "30s", outfit_category: "street" },
    second.brief,
  );
  expect(third.result).toMatchObject({
    next_question: "What is your height in centimeters?",
  });
  const fourth = await executeAdvisorTool(
    "update_style_brief",
    { height_cm: 188 },
    third.brief,
  );
  expect(fourth.result).toMatchObject({
    next_question: "What is your weight in kilograms?",
  });
  const complete = await executeAdvisorTool(
    "update_style_brief",
    { weight_kg: 83 },
    fourth.brief,
  );
  expect(complete.result).toMatchObject({ next_question: null });
  let submitted = 0;
  const bridge = {
    context: () => ({ try_on_ready: true }),
    requestTryOn: async () => {
      submitted++;
      return {
        status: "submitted",
        job_id: "test-only-job",
        generation_complete: false,
      };
    },
  };
  const result = await executeAdvisorTool(
    "request_try_on",
    {},
    third.brief,
    bridge,
  );
  expect(result.result).toEqual({
    status: "submitted",
    job_id: "test-only-job",
    generation_complete: false,
  });
  expect(submitted).toBe(1);
  await executeAdvisorTool(
    "request_try_on",
    { consent: true },
    third.brief,
    bridge,
  );
  expect(submitted).toBe(1);
  expect(
    (await executeAdvisorTool("purchase", {}, third.brief, bridge)).result,
  ).toMatchObject({ code: "UNKNOWN_TOOL" });
  expect(
    (
      await executeAdvisorTool(
        "update_style_brief",
        { budget_max: -1 },
        third.brief,
      )
    ).brief,
  ).toEqual(third.brief);
});

test("Voice disconnects on network failure and end", async ({ page }) => {
  await mockVoice(page);
  const assistant = await open(page);
  await expect(assistant).toHaveAttribute("data-state", "listening");
  await page.evaluate(() => {
    const h = (window as any).voiceHarness;
    h.pc.connectionState = "failed";
    h.pc.onconnectionstatechange();
  });
  await expect(assistant).toHaveAttribute("data-state", "error");
  await assistant
    .getByRole("button", { name: "Talk to VELL", exact: true })
    .click();
  await expect(assistant).toHaveAttribute("data-state", "listening");
  const figure = assistant.locator(".vell-assistant-figure");
  const figureSize = await figure.boundingBox();
  expect(figureSize?.height).toBeGreaterThan(0);
  await assistant.getByRole("button", { name: "End Conversation" }).click();
  await expect(assistant).toHaveAttribute("data-state", "disconnected");
  await expect(assistant.locator("#mira-panel")).toHaveCount(0);
  await expect(figure.locator("img")).toHaveAttribute(
    "src",
    "/images/vell-assistant/mira-video/poster.webp",
  );
  expect(await figure.boundingBox()).toEqual(figureSize);
});

test("Voice offers a playback recovery control when autoplay is blocked", async ({
  page,
}) => {
  await mockVoice(page, "blocked");
  const assistant = await open(page);
  await expect(
    assistant.getByRole("button", { name: "Play audio", exact: true }),
  ).toBeVisible();
  await event(page, { type: "error", error: { code: "quota_exceeded" } });
  await expect(assistant).toHaveAttribute("data-state", "error");
});

test("Advisor remembers corrections, rejects fabricated fields and blocks unsafe try-on", async ({
  page,
}) => {
  await mockVoice(page);
  const assistant = await open(page);
  await expect(assistant).toHaveAttribute("data-state", "listening");
  const call = async (
    id: string,
    name: string,
    args: unknown,
    status = "completed",
  ) => {
    await event(page, { type: "response.created", response: { id } });
    await event(page, {
      type: "response.done",
      response: {
        id,
        status,
        output: [
          {
            type: "function_call",
            call_id: id,
            name,
            arguments: JSON.stringify(args),
          },
        ],
      },
    });
  };
  const output = (id: string) =>
    page.evaluate((callId) => {
      const sent = (window as any).voiceHarness.sent.find(
        (item: any) => item.item?.call_id === callId,
      );
      return sent ? JSON.parse(sent.item.output) : null;
    }, id);
  await call("brief1", "update_style_brief", {
    occasion: "wedding guest",
    style: "minimal",
    budget_max: 150,
    currency: "USD",
  });
  await expect
    .poll(() => output("brief1"))
    .toMatchObject({
      status: "remembered",
      brief: { occasion: "wedding guest", budget_max: 150, currency: "USD" },
    });
  await call("brief2", "update_style_brief", {
    budget_max: 100,
    preferences: "no heels",
  });
  await expect
    .poll(() => output("brief2"))
    .toMatchObject({
      brief: {
        occasion: "wedding guest",
        style: "minimal",
        budget_max: 100,
        preferences: "no heels",
      },
    });
  await call("bad", "update_style_brief", { price: 49, brand: "Invented" });
  await expect
    .poll(() => output("bad"))
    .toMatchObject({ code: "INVALID_STYLE_BRIEF" });
  await call("context", "get_studio_context", {});
  await expect
    .poll(() => output("context"))
    .toMatchObject({
      selection_type: "illustrative",
      try_on_ready: false,
      brief: { budget_max: 100 },
    });
  await event(page, { type: "input_audio_buffer.speech_started" });
  await event(page, { type: "input_audio_buffer.speech_stopped" });
  await call("try", "request_try_on", {});
  await expect.poll(() => output("try")).toMatchObject({ status: "blocked" });
  await call("repeat", "request_try_on", {});
  await expect
    .poll(() => output("repeat"))
    .toMatchObject({ code: "NEW_USER_REQUEST_REQUIRED" });
  await event(page, { type: "input_audio_buffer.speech_started" });
  await event(page, { type: "input_audio_buffer.speech_stopped" });
  await call("extra", "request_try_on", { product_id: "forged" });
  await expect
    .poll(() => output("extra"))
    .toMatchObject({ code: "INVALID_ARGUMENTS" });
  await call(
    "cancelled",
    "update_style_brief",
    { occasion: "cancelled action" },
    "cancelled",
  );
  expect(await output("cancelled")).toBeNull();
  await call("context2", "get_studio_context", {});
  await expect
    .poll(() => output("context2"))
    .toMatchObject({ brief: { occasion: "wedding guest", budget_max: 100 } });
  await call("brief1", "update_style_brief", { budget_max: 999 });
  expect(
    await page.evaluate(
      () =>
        (window as any).voiceHarness.sent.filter(
          (item: any) => item.item?.call_id === "brief1",
        ).length,
    ),
  ).toBe(1);
});
