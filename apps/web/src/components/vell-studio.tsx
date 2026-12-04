"use client";

import Link from "next/link";
import {
  ArrowUpRight,
  ChevronDown,
  Check,
  Cloud,
  Dice5,
  Grid2X2,
  Heart,
  Images,
  Menu,
  Moon,
  MoreHorizontal,
  Redo2,
  RotateCcw,
  Save,
  Shirt,
  ShoppingBag,
  ShoppingCart,
  SlidersHorizontal,
  Sparkles,
  Undo2,
  X,
  Smile,
  Scissors,
  Brush,
  PersonStanding,
  Globe,
  Flower2,
  Pencil,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useRef, useState, useId, type CSSProperties } from "react";
import { flushSync } from "react-dom";
import { api, ApiError, idempotency, json } from "@/lib/api";
import type { Product } from "@/lib/types";
import { useToast, useUser } from "./providers";
import { illustrativeShopping, type ShoppingTarget } from "@/lib/vell-shopping";
import {
  rosterEverydayGarments,
  rosterShoppingTargets,
} from "@/lib/vell-roster-shopping";
import { VellShoppingOverlay } from "./vell-shopping-overlay";
import { VellAIAssistant } from "./vell/assistant/VellAIAssistant";
import type { ConversationMemory } from "./vell/assistant/conversation-client";

type Category = {
  id: string;
  label: string;
  occasion: string;
  style: string;
  icon: LucideIcon;
};
type DemoItem = { name: string; group: string };
type DemoLook = {
  modelName?: string;
  id: string;
  title: string;
  image: string;
  categories: string[];
  items: DemoItem[];
};
type Model = {
  model_id: string;
  name: string;
  presentation: string;
  display_age: number | null;
  height_cm?: number | null;
  weight_kg?: number | null;
  full_body_image_url: string;
  portrait_url: string;
  wardrobe_looks?: {
    id: string;
    label: string;
    image_url: string;
    categories: string[];
    garments: string[];
  }[];
};
type Session = {
  session_id: string;
  model_id: string;
  version: number;
  outfit_id: string | null;
};
type Garment = {
  garment_id: string;
  slot: string;
  product: Product & { verification_status: string };
};
type Outfit = { outfit_id: string; name: string; garments: Garment[] };
type Result = {
  views: { view: string; url: string }[];
  model_id: string;
  outfit_id: string;
  quality_status: string;
};
type Job = {
  id: string;
  status: string;
  result: Result | null;
  error: { message: string } | null;
};
type Region = {
  region_id: string;
  product_name: string;
  retailer_name: string;
  layer_priority: number;
  verified_product_url: string;
  polygon: [number, number][];
  valid_until: string;
};
type History = { selection: string; category: string; filter: string };
type Favorite = {
  key: string;
  selection: string;
  mode: "demo" | "live";
  name: string;
  image: string;
  model: Model | null;
  outfit: Outfit | null;
  job: Job | null;
};
const categories: Category[] = [
  {
    id: "all",
    label: "All",
    occasion: "DAILY",
    style: "CASUAL",
    icon: Grid2X2,
  },
  {
    id: "everyday",
    label: "Everyday",
    occasion: "DAILY",
    style: "CASUAL",
    icon: Shirt,
  },
  {
    id: "athletic",
    label: "Athletic",
    occasion: "ATHLETIC",
    style: "SPORTY",
    icon: SlidersHorizontal,
  },
  {
    id: "sleep",
    label: "Sleep",
    occasion: "SLEEP",
    style: "CASUAL",
    icon: Moon,
  },
  {
    id: "formal",
    label: "Formal",
    occasion: "OFFICE",
    style: "FORMAL",
    icon: PersonStanding,
  },
  {
    id: "party",
    label: "Party",
    occasion: "PARTY",
    style: "FORMAL",
    icon: Sparkles,
  },
  {
    id: "street",
    label: "Street",
    occasion: "STREET",
    style: "STREETWEAR",
    icon: ShoppingBag,
  },
];
const item = (name: string, group: string): DemoItem => ({ name, group });
const hanLooks: DemoLook[] = [
  {
    id: "denim",
    title: "City denim",
    image: "/images/vell-outfits/denim.png",
    categories: ["everyday", "street"],
    items: [
      item("Black sleeveless top", "TOPS"),
      item("Denim midi skirt", "BOTTOMS"),
      item("Black boots", "SHOES"),
    ],
  },
  {
    id: "cream",
    title: "Soft ivory",
    image: "/images/vell-outfits/cream.png",
    categories: ["everyday"],
    items: [
      item("Ivory blouse", "TOPS"),
      item("Ivory trousers", "BOTTOMS"),
      item("Neutral shoes", "SHOES"),
    ],
  },
  {
    id: "grey",
    title: "Everyday ease",
    image: "/images/vell-outfits/grey.png",
    categories: ["everyday", "athletic"],
    items: [
      item("White long-sleeved top", "TOPS"),
      item("Grey trousers", "BOTTOMS"),
      item("Neutral shoes", "SHOES"),
    ],
  },
  {
    id: "lavender",
    title: "Lavender tailoring",
    image: "/images/vell-outfits/lavender.png",
    categories: ["formal", "party"],
    items: [
      item("Lavender blazer", "TOPS"),
      item("White top", "TOPS"),
      item("Lavender trousers", "BOTTOMS"),
      item("White shoes", "SHOES"),
    ],
  },
  {
    id: "blue",
    title: "Blue lounge",
    image: "/images/vell-outfits/blue.png",
    categories: ["sleep"],
    items: [
      item("Satin pajama shirt", "TOPS"),
      item("Satin pajama trousers", "BOTTOMS"),
      item("Slippers", "SHOES"),
    ],
  },
  {
    id: "formal",
    title: "Black tailoring",
    image: "/images/vell-outfits/formal.png",
    categories: ["formal"],
    items: [
      item("Black blazer", "TOPS"),
      item("White top", "TOPS"),
      item("Black trousers", "BOTTOMS"),
      item("Black shoes", "SHOES"),
    ],
  },
  {
    id: "sage",
    title: "Sage satin",
    image: "/images/vell-outfits/sage.png",
    categories: ["party", "formal"],
    items: [
      item("Sage satin dress", "FULL BODY"),
      item("Neutral shoes", "SHOES"),
    ],
  },
  {
    id: "street",
    title: "Casual streetwear",
    image: "/images/vell-model.png",
    categories: ["everyday", "street"],
    items: [
      item("Black leather bomber", "TOPS"),
      item("White cropped T-shirt", "TOPS"),
      item("Olive cargo trousers", "BOTTOMS"),
      item("Black boots", "SHOES"),
    ],
  },
];
const modelSlugs: Record<string, string> = {
  Alex: "alex",
  Minh: "minh",
  Marcus: "marcus",
  Linh: "linh",
  Amara: "amara",
  Sofia: "sofia",
  "VELL Utility": "male",
};
const outfitGroups = [
  "everyday",
  "athletic",
  "sleep",
  "formal",
  "party",
  "street",
];
const extraLooks: DemoLook[] = Object.entries(modelSlugs).flatMap(
  ([name, slug]) =>
    outfitGroups.map((group) => ({
      id: `${slug}-${group}`,
      title: `${name} · ${group[0].toUpperCase()}${group.slice(1)}`,
      modelName: name,
      image: `/images/vell-outfits/models/${slug}-${group}.svg`,
      categories: [group],
      items: [],
    })),
);
const message = (cause: unknown) => {
  if (cause instanceof ApiError) {
    const messages: Record<number, string> = {
      0: "Unable to reach the server. Your current outfit has been kept. Please try again.",
      401: "Please sign in to continue.",
      403: "Your session could not be verified. Refresh the page and try again.",
      404: "This item is no longer available.",
      409: "Unable to complete this action. Refresh the page and try again.",
      422: "Please check your selection and try again.",
      429: "Too many requests. Please wait a moment and try again.",
    };
    return (
      messages[cause.status] ||
      "The service is temporarily unavailable. Please try again."
    );
  }
  return cause instanceof Error
    ? cause.message
    : "Unable to complete your request. Please try again.";
};

const studioBackdrops = [
  {
    id: "fashion",
    name: "Fashion studio",
    image: "/images/vell-fashion-studio-v2.png",
  },
  { id: "skyline", name: "Skyline studio", image: "/images/vell-studio.png" },
  {
    id: "editorial",
    name: "Editorial studio",
    image: "/images/vell-studio-editorial.webp",
  },
  { id: "runway", name: "Runway", image: "/images/vell-studio-runway.webp" },
] as const;
const venueBackdrops = [
  {
    id: "party",
    name: "Party · Cocktail lounge",
    image: "/images/vell-backdrop-party.webp",
  },
  {
    id: "event",
    name: "Event · Gala hall",
    image: "/images/vell-backdrop-event.webp",
  },
  {
    id: "cafe",
    name: "Cafe · Espresso bar",
    image: "/images/vell-backdrop-cafe.webp",
  },
  {
    id: "street",
    name: "Street · Fashion district",
    image: "/images/vell-backdrop-street.webp",
  },
] as const;
const backdropGroups = [
  { name: "Locations", entries: venueBackdrops },
  { name: "Studio", entries: studioBackdrops },
] as const;
const allBackdrops = [...venueBackdrops, ...studioBackdrops];
const backdropStorageKey = "vell-studio-backdrop";
type StudioBackdrop = (typeof allBackdrops)[number];

export function VellStudio() {
  const toast = useToast();
  const user = useUser();
  const [category, setCategory] = useState("all");
  const [selection, setSelection] = useState("street");
  const [mode, setMode] = useState<"demo" | "live">("demo");
  const [filter, setFilter] = useState("Cool Studio");
  const [backdrop, setBackdrop] = useState<StudioBackdrop>(studioBackdrops[1]);
  const [previousBackdrop, setPreviousBackdrop] =
    useState<StudioBackdrop | null>(null);
  const [zoom, setZoom] = useState(100);

  const stageRef = useRef<HTMLElement>(null);
  const redoLabelRef = useRef<HTMLSpanElement>(null);
  const backdropButtonRef = useRef<HTMLButtonElement>(null);

  const [, setSection] = useState("Outfits");
  const [panel, setPanel] = useState<string | null>(null);
  useEffect(() => {
    if (!panel) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setPanel(null);
      if (panel === "Backdrops") backdropButtonRef.current?.focus();
    };
    document.addEventListener("keydown", closeOnEscape);
    return () => document.removeEventListener("keydown", closeOnEscape);
  }, [panel]);
  const [mobilePanel, setMobilePanel] = useState(false);
  const [models, setModels] = useState<Model[]>([]);
  const rosterLooks: DemoLook[] = models
    .filter((entry) =>
      entry.full_body_image_url.startsWith(
        "/media/uploads/vell-models/asian-roster/",
      ),
    )
    .flatMap((entry) => [
      {
        id: `model-${entry.model_id}`,
        title: "Everyday studio look",
        modelName: entry.name,
        image: entry.full_body_image_url,
        categories: ["everyday"],
        items: rosterEverydayGarments(
          entry.presentation,
          entry.display_age,
        ).map((name) => ({ name, group: "" })),
      },
      ...(entry.wardrobe_looks ?? []).map((look) => ({
        id: look.id,
        title: look.label,
        modelName: entry.name,
        image: look.image_url,
        categories: look.categories,
        items: look.garments.map((name) => ({ name, group: "" })),
      })),
    ]);
  const allLooks = [...hanLooks, ...extraLooks, ...rosterLooks];
  const [modelsStatus, setModelsStatus] = useState<
    "loading" | "ready" | "error"
  >("loading");
  const [modelsAttempt, setModelsAttempt] = useState(0);
  const [model, setModel] = useState<Model | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const [outfits, setOutfits] = useState<Outfit[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [consent, setConsent] = useState(false);
  const [job, setJob] = useState<Job | null>(null);
  const [regions, setRegions] = useState<Region[]>([]);
  const [regionsFor, setRegionsFor] = useState("");
  const [saved, setSaved] = useState<string[]>([]);
  const [favorites, setFavorites] = useState<Favorite[]>([]);
  const [saving, setSaving] = useState(false);
  const savePending = useRef(false);
  const [savedResults, setSavedResults] = useState<string[]>([]);
  const [serverSaved, setServerSaved] = useState<
    { saved_look_id: string; name: string; result_id: string }[]
  >([]);
  const [savedOutfits, setSavedOutfits] = useState<
    {
      saved_outfit_id: string;
      name: string;
      model_id: string;
      reference: { id: string; source: "catalog" | "illustrative" };
    }[]
  >([]);
  const [bag, setBag] = useState<
    { id: string; product: Product & { verification_status: string } }[]
  >([]);
  const [history, setHistory] = useState<History[]>([]);
  const [future, setFuture] = useState<History[]>([]);
  const requestVersion = useRef(0);
  const restoredView = useRef<string | null>(null);
  const looks =
    model && model.name !== "Han Seo-yeon"
      ? allLooks.filter((look) => look.modelName === model.name)
      : hanLooks;
  const currentDemo = looks.find((look) => look.id === selection) || looks[0];
  const currentLive = outfits.find((outfit) => outfit.outfit_id === selection);
  const activeSelection =
    mode === "demo" ? currentDemo?.id : currentLive?.outfit_id;
  const favoriteKey = `${mode}:${model?.name || "Han Seo-yeon"}:${activeSelection}`;
  const isFavorite = favorites.some((entry) => entry.key === favoriteKey);
  const isSaved =
    mode === "demo"
      ? saved.includes(activeSelection || "")
      : !!job && savedResults.includes(job.id);
  const result =
    job?.status === "SUCCEEDED" &&
    job.result?.model_id === model?.model_id &&
    job.result?.outfit_id === currentLive?.outfit_id
      ? job.result
      : null;
  const visible = looks.filter(
    (look) => category === "all" || look.categories.includes(category),
  );
  const shownImage =
    mode === "demo"
      ? currentDemo?.image ||
        model?.full_body_image_url ||
        "/images/vell-model.png"
      : result?.views.find((view) => view.view === "FRONT")?.url ||
        model?.full_body_image_url ||
        "/images/vell-model.png";

  useEffect(() => {
    try {
      const savedBackdrop = localStorage.getItem(backdropStorageKey);
      const match = allBackdrops.find((entry) => entry.id === savedBackdrop);
      if (match) setBackdrop(match);
    } catch {
      // The default backdrop remains available when browser storage is blocked.
    }
  }, []);
  useEffect(() => {
    try {
      const stored: unknown = JSON.parse(
        localStorage.getItem("vell-favorites-v1") || "[]",
      );
      if (Array.isArray(stored)) {
        setFavorites(
          stored.filter(
            (entry): entry is Favorite =>
              entry &&
              typeof entry.key === "string" &&
              typeof entry.selection === "string" &&
              typeof entry.name === "string" &&
              typeof entry.image === "string" &&
              (entry.mode === "demo" ||
                (entry.mode === "live" && entry.model && entry.outfit)),
          ),
        );
      }
    } catch {
      // A malformed or unavailable store starts with an empty favorites list.
    }
  }, []);
  useEffect(() => {
    if (!previousBackdrop) return;
    const timer = window.setTimeout(() => setPreviousBackdrop(null), 200);
    return () => window.clearTimeout(timer);
  }, [previousBackdrop, backdrop.id]);
  useEffect(() => {
    const stage = stageRef.current;
    const label = redoLabelRef.current;
    const redo = label?.closest("button");
    if (!stage || !label || !redo) return;

    const alignModel = () => {
      const text = label.getBoundingClientRect();
      const anchor = text.width ? text : redo.getBoundingClientRect();
      const center = anchor.left + anchor.width / 2;
      stage.style.setProperty(
        "--vell-model-center",
        `${center - stage.getBoundingClientRect().left}px`,
      );
    };
    const observer = new ResizeObserver(alignModel);
    observer.observe(stage);
    observer.observe(redo);
    observer.observe(label);
    window.addEventListener("resize", alignModel);
    alignModel();
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", alignModel);
    };
  }, []);

  useEffect(() => {
    const stage = stageRef.current;
    if (!stage) return;
    const wheel = (event: WheelEvent) => {
      const target = event.target as Element;
      if (
        event.ctrlKey ||
        target.closest("button, input, label") ||
        (target.closest("a") && !target.closest(".vell-shopping-regions"))
      )
        return;
      event.preventDefault();
      const delta =
        event.deltaY *
        (event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? 400 : 1);
      setZoom((current) => Math.max(80, Math.min(155, current - delta * 0.08)));
    };
    stage.addEventListener("wheel", wheel, { passive: false });
    return () => stage.removeEventListener("wheel", wheel);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const timeout = AbortSignal.timeout(20000);
    api<Model[]>("/vell/models", {
      signal: AbortSignal.any([controller.signal, timeout]),
    })
      .then(({ data }) => {
        if (controller.signal.aborted) return;
        if (!Array.isArray(data)) throw new Error("Invalid model list");
        setModels(data);
        setModel(
          (current) =>
            data.find((entry) => entry.model_id === current?.model_id) ||
            data.find((entry) => entry.name === "Han Seo-yeon") ||
            data[0] ||
            null,
        );
        setModelsStatus("ready");
      })
      .catch(() => {
        if (!controller.signal.aborted) setModelsStatus("error");
      });
    return () => controller.abort();
  }, [modelsAttempt]);
  useEffect(() => {
    try {
      const stored = JSON.parse(
        localStorage.getItem("vell-demo-library") || "[]",
      );
      if (Array.isArray(stored))
        setSaved(stored.filter((id) => typeof id === "string"));
    } catch {
      /* empty library */
    }
  }, []);
  useEffect(() => {
    if (!job || !["QUEUED", "RUNNING"].includes(job.status)) return;
    const timer = window.setTimeout(() => {
      api<Job>(`/vell/try-ons/${job.id}`)
        .then(({ data }) =>
          setJob((current) => (current?.id === data.id ? data : current)),
        )
        .catch((cause) => setError(message(cause)));
    }, 2000);
    return () => window.clearTimeout(timer);
  }, [job]);
  useEffect(() => {
    setRegions([]);
    setRegionsFor("");
    if (mode !== "live" || !result || !job) return;
    let active = true;
    api<{ regions: Region[] }>(
      `/vell/try-on-results/${job.id}/shopping-regions`,
    )
      .then(({ data }) => {
        if (active) {
          setRegions(data.regions);
          setRegionsFor(job.id);
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [result, job, mode]);
  const remember = (next: History) => {
    setHistory((old) => [...old.slice(-29), { selection, category, filter }]);
    setFuture([]);
    setSelection(next.selection);
    setCategory(next.category);
    setFilter(next.filter);
  };
  const selectDemo = (id: string) => {
    setMode("demo");
    remember({ selection: id, category, filter });
    setMobilePanel(false);
  };
  const changeCategory = (id: string) => {
    const first = looks.find(
      (look) => id === "all" || look.categories.includes(id),
    );
    remember({
      selection: mode === "demo" ? first?.id || "street" : selection,
      category: id,
      filter,
    });
  };
  const traverse = (direction: "undo" | "redo") => {
    const source = direction === "undo" ? history : future;
    const previous = source[source.length - 1];
    if (!previous) return;
    const snapshot = { selection, category, filter };
    if (direction === "undo") {
      setHistory(source.slice(0, -1));
      setFuture([...future, snapshot]);
    } else {
      setFuture(source.slice(0, -1));
      setHistory([...history, snapshot]);
    }
    setMode(
      allLooks.some((look) => look.id === previous.selection) ? "demo" : "live",
    );
    setSelection(previous.selection);
    setCategory(previous.category);
    setFilter(previous.filter);
  };
  async function ensureSession(): Promise<Session> {
    if (!user.data)
      throw new Error("Sign in to browse real products and use AI try-on.");
    if (!model) throw new Error("No VELL models are available yet.");
    if (session && session.model_id === model.model_id) return session;
    const created = (
      await api<Session>("/vell/sessions", {
        method: "POST",
        body: json({ model_id: model.model_id }),
      })
    ).data;
    setSession(created);
    return created;
  }
  async function loadLive(id = category) {
    const version = ++requestVersion.current;

    setError("");
    setBusy(true);
    setOutfits([]);
    setJob(null);
    try {
      const active = await ensureSession();
      const selected =
        categories.find((entry) => entry.id === id) || categories[0];
      const response = await api<{ outfits: Outfit[] }>(
        "/vell/recommendations",
        {
          method: "POST",
          body: json({
            session_id: active.session_id,
            occasion: selected.occasion,
            style: selected.style,
            budget_max_vnd: 10000000,
            preferred_colors: [],
          }),
        },
      );
      if (version !== requestVersion.current) return;
      setOutfits(response.data.outfits);
    } catch (cause) {
      if (version === requestVersion.current) setError(message(cause));
    } finally {
      if (version === requestVersion.current) setBusy(false);
    }
  }
  useEffect(() => {
    if (!user.data || !model) return;
    if (restoredView.current === `${model.model_id}:${category}`) {
      restoredView.current = null;
      return;
    }
    restoredView.current = null;
    void loadLive(category);
    return () => {
      requestVersion.current++;
    };
  }, [user.data?.id, model?.model_id, category]);
  async function generate() {
    if (!currentLive || !consent || busy)
      return { status: "blocked", code: "TRY_ON_NOT_READY" };
    setBusy(true);
    setError("");
    setJob(null);
    try {
      let active = await ensureSession();
      active = (
        await api<Session>(`/vell/sessions/${active.session_id}`, {
          method: "PATCH",
          body: json({
            version: active.version,
            outfit_id: currentLive.outfit_id,
          }),
        })
      ).data;
      setSession(active);
      const submitted = (
        await api<Job>("/vell/try-ons", {
          method: "POST",
          headers: idempotency(),
          body: json({
            session_id: active.session_id,
            session_version: active.version,
            try_on_mode: "MULTI_GARMENT",
            consent_external_processing: true,
          }),
        })
      ).data;
      setJob(submitted);
      return {
        status: "submitted",
        job_id: submitted.id,
        message:
          "Request submitted; generation and review are pending. This is not a completed result.",
      };
    } catch (cause) {
      setError(message(cause));
      return { status: "error", message: message(cause) };
    } finally {
      setBusy(false);
    }
  }
  function updateFavorites(next: Favorite[]) {
    try {
      localStorage.setItem("vell-favorites-v1", JSON.stringify(next));
      setFavorites(next);
      return true;
    } catch {
      toast(
        "Unable to save favorites on this device. Please check your browser storage.",
      );
      return false;
    }
  }
  function toggleFavorite() {
    if (!activeSelection) return;
    const next = isFavorite
      ? favorites.filter((entry) => entry.key !== favoriteKey)
      : [
          ...favorites,
          {
            key: favoriteKey,
            selection: activeSelection,
            mode,
            name:
              (mode === "demo" ? currentDemo?.title : currentLive?.name) ||
              "VELL look",
            image: shownImage,
            model,
            outfit: currentLive || null,
            job: mode === "live" ? job : null,
          },
        ];
    if (updateFavorites(next))
      toast(
        isFavorite
          ? "Removed from favorites."
          : "Added to favorites on this device.",
      );
  }
  function restoreFavorite(entry: Favorite) {
    requestVersion.current++;
    const owner =
      entry.model || models.find((item) => item.name === "Han Seo-yeon");
    if (owner) {
      restoredView.current = `${owner.model_id}:all`;
      setModel(owner);
    }
    setSession(null);
    setCategory("all");
    setMode(entry.mode);
    setSelection(entry.selection);
    setOutfits(entry.outfit ? [entry.outfit] : []);
    setJob(entry.job);
    setPanel(null);
  }
  async function save() {
    if (savePending.current) return;
    if (isSaved) {
      await openPanel("Library");
      return;
    }
    if (mode === "demo") {
      if (!activeSelection) return;
      const next = [...saved, activeSelection];
      try {
        localStorage.setItem("vell-demo-library", JSON.stringify(next));
        setSaved(next);
        toast("Illustrative look saved on this device.");
      } catch {
        toast(
          "Unable to save your library on this device. Please check your browser storage.",
        );
      }
      return;
    }
    if (!result || !job) {
      toast("Generate a try-on image before saving.");
      return;
    }
    savePending.current = true;
    setSaving(true);
    try {
      const { data } = await api<(typeof serverSaved)[number]>(
        "/vell/saved-looks",
        {
          method: "POST",
          body: json({
            result_id: job.id,
            name: currentLive?.name || "VELL look",
          }),
        },
      );
      setSavedResults((current) => [...new Set([...current, job.id])]);
      setServerSaved((current) => [
        ...current.filter(
          (entry) => entry.saved_look_id !== data.saved_look_id,
        ),
        data,
      ]);
      toast("Try-on image saved to your library.");
    } catch (cause) {
      toast(message(cause));
    } finally {
      savePending.current = false;
      setSaving(false);
    }
  }
  async function openPanel(name: string) {
    setPanel(name);
    setError("");
    if (name === "Library" && user.data)
      try {
        const entries = (await api<typeof serverSaved>("/vell/saved-looks"))
          .data;
        setServerSaved(entries);
        setSavedResults(entries.map((entry) => entry.result_id));
        setSavedOutfits(
          (await api<typeof savedOutfits>("/vell/saved-outfits")).data,
        );
      } catch (cause) {
        setError(message(cause));
      }
    if (name === "Shopping bag" && user.data)
      try {
        setBag((await api<typeof bag>("/vell/shopping-bag")).data);
      } catch (cause) {
        setError(message(cause));
      }
  }
  async function restoreSaved(id: string) {
    try {
      const { data } = await api<{
        result: Result;
        outfit: Outfit;
        model: Model;
      }>(`/vell/saved-looks/${id}`);
      setModel(data.model);
      setSession(null);
      setOutfits([data.outfit]);
      setSelection(data.outfit.outfit_id);
      setJob({
        id: serverSaved.find((entry) => entry.saved_look_id === id)!.result_id,
        status: "SUCCEEDED",
        result: data.result,
        error: null,
      });
      setMode("live");
      setPanel(null);
    } catch (cause) {
      setError(message(cause));
    }
  }
  async function restoreSavedOutfit(id: string) {
    try {
      const data = (
        await api<{
          model: Model;
          reference: { id: string; source: "catalog" | "illustrative" };
          outfit: Outfit | null;
        }>(`/vell/saved-outfits/${id}`)
      ).data;
      chooseModel(data.model);
      setCategory("all");
      if (data.reference.source === "catalog" && data.outfit) {
        setOutfits([data.outfit]);
        setMode("live");
      }
      setSelection(data.reference.id);
      setPanel(null);
    } catch (cause) {
      setError(message(cause));
    }
  }
  function randomize() {
    const entries = mode === "demo" ? visible : outfits;
    if (!entries.length) return;
    const chosen = entries[Math.floor(Math.random() * entries.length)];
    if ("id" in chosen) selectDemo(chosen.id);
    else {
      setSelection(chosen.outfit_id);
      setJob(null);
    }
  }
  async function applyConversationMemory(
    saved: ConversationMemory,
    suppliedOutfit?: unknown,
  ) {
    const nextModel = models.find(
      (entry) => entry.model_id === saved.selected_model_id,
    );
    if (!nextModel)
      throw new Error("The model for this session is no longer available.");
    requestVersion.current++;
    const ref = saved.selected_reference;
    if (
      ref?.source === "illustrative" &&
      !allLooks.some(
        (look) =>
          look.id === ref.id &&
          (look.modelName || "Han Seo-yeon") === nextModel.name,
      )
    )
      throw new Error("This outfit does not belong to the selected model.");
    const loaded: Outfit[] = [];
    for (const entry of saved.recommended_outfits.filter(
      (entry) => entry.source === "catalog",
    )) {
      const cached = outfits.find((outfit) => outfit.outfit_id === entry.id);
      const supplied = suppliedOutfit as Outfit | undefined;
      loaded.push(
        supplied?.outfit_id === entry.id
          ? supplied
          : cached || (await api<Outfit>(`/vell/outfits/${entry.id}`)).data,
      );
    }
    if (
      ref?.source === "catalog" &&
      !loaded.some((outfit) => outfit.outfit_id === ref.id)
    )
      loaded.push((await api<Outfit>(`/vell/outfits/${ref.id}`)).data);
    const restoredJob = saved.current_try_on_job_id
      ? (await api<Job>(`/vell/try-ons/${saved.current_try_on_job_id}`)).data
      : null;
    restoredView.current = `${saved.selected_model_id}:${saved.conversation_state.view_category || category}`;
    flushSync(() => {
      setModel(nextModel);
      setSession({
        session_id: saved.studio_session_id,
        model_id: saved.selected_model_id,
        version: saved.studio_version,
        outfit_id: ref?.source === "catalog" ? ref.id : null,
      });
      if (loaded.length) setOutfits(loaded);
      if (ref) {
        setMode(ref.source === "catalog" ? "live" : "demo");
        setSelection(ref.id);
      } else {
        setMode("demo");
        setOutfits([]);
        setCategory("all");
        setSelection(
          nextModel.name === "Han Seo-yeon"
            ? "street"
            : allLooks.find((look) => look.modelName === nextModel.name)?.id ||
                "street",
        );
      }
      if (saved.conversation_state.view_category)
        setCategory(saved.conversation_state.view_category);
      setJob(restoredJob);
    });
  }
  function chooseModel(next: Model) {
    requestVersion.current++;
    setModel(next);
    setSession(null);
    setJob(null);
    setOutfits([]);
    setMode("demo");
    setSelection(
      next.name === "Han Seo-yeon"
        ? "street"
        : rosterLooks.find((look) => look.modelName === next.name)?.id ||
            `${modelSlugs[next.name]}-everyday`,
    );
    setCategory("all");
    setHistory([]);
    setFuture([]);
    setPanel(null);
    setError("");
  }
  const validRegions = (
    mode === "live" && result && regionsFor === job?.id ? regions : []
  ).filter(
    (region) =>
      Date.parse(region.valid_until) > Date.now() &&
      region.polygon.length >= 3 &&
      region.polygon.every(([x, y]) => x >= 0 && x <= 1 && y >= 0 && y <= 1),
  );
  return (
    <div className="vell-shell">
      <div
        className="vell-backdrop"
        data-filter={filter}
        data-backdrop={backdrop.id}
      >
        {previousBackdrop && (
          <div
            key={`prev-${previousBackdrop.id}`}
            className="vell-backdrop-layer vell-backdrop-previous"
          >
            <img
              className="vell-backdrop-img"
              src={previousBackdrop.image}
              alt=""
            />
          </div>
        )}
        <div
          key={backdrop.id}
          className={`vell-backdrop-layer vell-backdrop-current${previousBackdrop ? " vell-backdrop-enter" : ""}`}
        >
          <img className="vell-backdrop-img" src={backdrop.image} alt="" />
        </div>
        {previousBackdrop && (
          <div
            key={`sweep-${backdrop.id}`}
            className="vell-backdrop-sweep"
            aria-hidden="true"
          />
        )}
      </div>
      <header className="vell-header">
        <div className="vell-header-actions">
          <Link
            href="/vell/fitting-room"
            aria-label="Fitting room"
            title="Fitting room"
          >
            <Shirt size={20} />
          </Link>
          <Link href="/catalog" aria-label="Open shop">
            <ShoppingCart size={20} />
          </Link>
          <button
            type="button"
            className="vell-favorite-button"
            aria-label={
              isFavorite
                ? "Remove outfit from favorites"
                : "Add outfit to favorites"
            }
            aria-pressed={isFavorite}
            disabled={!activeSelection}
            title={
              isFavorite ? "Remove from favorites" : "Add outfit to favorites"
            }
            onClick={toggleFavorite}
          >
            <Heart className="vell-favorite-icon" size={20} />
          </button>
          <button
            aria-label="Open saved library"
            title="Library and favorites"
            onClick={() => void openPanel("Library")}
          >
            <Save size={20} />
          </button>
          <button
            aria-label="Open shopping bag"
            onClick={() => void openPanel("Shopping bag")}
          >
            <ShoppingBag size={19} />
          </button>
          <button aria-label="Options" onClick={() => void openPanel("Menu")}>
            <MoreHorizontal size={22} />
          </button>
          <button
            ref={backdropButtonRef}
            type="button"
            aria-label="Change backdrop"
            aria-haspopup="dialog"
            title="Change backdrop"
            onClick={() => setPanel("Backdrops")}
          >
            <Images size={20} />
          </button>
        </div>
      </header>
      <div className="vell-profile glass">
        <img src={shownImage} alt="" />
        <div>
          <strong>
            {mode === "demo"
              ? model?.name || "Han Seo-yeon"
              : model?.name || "VELL model"}{" "}
            <button
              className="vell-edit"
              aria-label="Choose model"
              onClick={() => void openPanel("Models")}
            >
              <Pencil size={14} />
            </button>
          </strong>
          <small>
            {mode === "demo" && currentDemo && !currentDemo.modelName ? (
              <>
                23 &nbsp;|&nbsp; Seoul, KR &nbsp;|&nbsp; <Cloud size={15} />{" "}
                14°C
              </>
            ) : model?.display_age ? (
              `${model.display_age} years old · Illustrative model`
            ) : (
              "Illustrative model"
            )}
          </small>
          <small>
            Height:{" "}
            {model?.height_cm ? `${model.height_cm} cm` : "Not specified"}
            {" · "}Weight:{" "}
            {model?.weight_kg ? `${model.weight_kg} kg` : "Not specified"}
          </small>
        </div>
        <button aria-label="Shuffle outfits" onClick={randomize}>
          <Dice5 size={17} />
        </button>
      </div>
      <VellAIAssistant
        outfitKey={`${mode}:${selection}`}
        bridge={{
          memoryReady: !!model,
          setExternalProcessingConsent: setConsent,
          memoryView: () => {
            if (!model)
              throw new Error(
                "Please wait for the models to load, then try again.",
              );
            return {
              model_id: model.model_id,
              view_category: category,
              recommended_outfits:
                mode === "demo"
                  ? visible.map((look) => ({
                      id: look.id,
                      source: "illustrative" as const,
                    }))
                  : outfits.map((outfit) => ({
                      id: outfit.outfit_id,
                      source: "catalog" as const,
                    })),
              selected_reference:
                mode === "demo" && currentDemo
                  ? { id: currentDemo.id, source: "illustrative" as const }
                  : currentLive
                    ? { id: currentLive.outfit_id, source: "catalog" as const }
                    : undefined,
            };
          },
          applyMemory: applyConversationMemory,
          context: () => ({
            model_name: model?.name || null,
            selection_type: mode === "demo" ? "illustrative" : "catalog",
            outfit_id: mode === "live" ? currentLive?.outfit_id || null : null,
            try_on_ready:
              !!user.data &&
              mode === "live" &&
              !!currentLive &&
              consent &&
              !busy,
            external_processing_consent: consent,
            signed_in: !!user.data,
            generation_status: job?.status || null,
            catalog_prices_verified: false,
          }),
          requestTryOn: async () => {
            if (!user.data)
              return { status: "blocked", code: "LOGIN_REQUIRED" };
            if (mode !== "live" || !currentLive)
              return {
                status: "blocked",
                code: "SELECT_REAL_OUTFIT",
                message:
                  "Select a complete catalog outfit first. Illustrative and spoken concepts cannot be sent as real garments.",
              };
            if (!consent)
              return {
                status: "blocked",
                code: "CONSENT_REQUIRED",
                message:
                  "Enable external image processing consent in the studio first.",
              };
            if (busy) return { status: "blocked", code: "STUDIO_BUSY" };
            return generate();
          },
        }}
      />
      <section ref={stageRef} className="vell-stage" aria-label="Avatar stage">
        <div
          className={`vell-model ${result ? "generated" : ""}`}
          style={{ transform: `translateX(-50%) scale(${zoom / 100})` }}
        >
          <AnimatedAvatar
            src={shownImage}
            alt={
              mode === "demo"
                ? `Illustrative look: ${currentDemo?.title || model?.name}`
                : result
                  ? "AI try-on image"
                  : "VELL model"
            }
            shoppingTargets={
              mode === "demo" && currentDemo
                ? rosterLooks.includes(currentDemo)
                  ? rosterShoppingTargets(
                      currentDemo.id,
                      currentDemo.items.map(({ name }) => name),
                      currentDemo.categories,
                      model?.presentation,
                      model?.display_age,
                    )
                  : illustrativeShopping[currentDemo.id] || []
                : [...validRegions]
                    .sort((a, b) => a.layer_priority - b.layer_priority)
                    .map((region) => ({
                      id: region.region_id,
                      name: region.product_name,
                      retailer: region.retailer_name,
                      url: region.verified_product_url,
                      match: "VERIFIED" as const,
                      validUntil: region.valid_until,
                      polygons: [region.polygon],
                      marker: region.polygon.reduce<[number, number]>(
                        (sum, [x, y]) => [
                          sum[0] + x / region.polygon.length,
                          sum[1] + y / region.polygon.length,
                        ],
                        [0, 0],
                      ),
                    }))
            }
            onExpired={() => {
              setRegions([]);
              toast("Product verification has expired.");
            }}
          />
        </div>
        {mode === "live" && currentLive && !result && (
          <div className="vell-tryon-callout glass">
            <strong>{currentLive.name}</strong>
            <span>
              {currentLive.garments.length} products · No try-on image generated
              yet
            </span>
            <label>
              <input
                type="checkbox"
                checked={consent}
                onChange={(event) => setConsent(event.target.checked)}
              />{" "}
              Allow model and product images to be sent to the AI service
            </label>
            <button
              disabled={
                !consent ||
                busy ||
                (!!job && ["QUEUED", "RUNNING"].includes(job.status))
              }
              onClick={() => void generate()}
            >
              {job && ["QUEUED", "RUNNING"].includes(job.status)
                ? "Processing…"
                : busy
                  ? "Submitting…"
                  : "Generate try-on"}
            </button>
            {job?.status === "FAILED" && (
              <p role="alert">Try-on generation failed. Please try again.</p>
            )}
            {job && ["QUEUED", "RUNNING"].includes(job.status) && (
              <button
                onClick={() =>
                  void api<Job>(`/vell/try-ons/${job.id}/cancel`, {
                    method: "POST",
                  })
                    .then(({ data }) => setJob(data))
                    .catch((cause) => setError(message(cause)))
                }
              >
                Cancel request
              </button>
            )}
          </div>
        )}
      </section>
      <aside
        className={`vell-right glass ${mobilePanel ? "mobile-open" : ""}`}
        aria-label="Outfit recommendations"
      >
        <div className="vell-panel-head">
          <div>
            <span>OUTFITS</span>
            <small>{visible.length + outfits.length} looks</small>
          </div>
          <button
            className="vell-mobile-close"
            onClick={() => setMobilePanel(false)}
            aria-label="Close outfits"
          >
            <X size={19} />
          </button>
        </div>
        <div className="vell-categories" aria-label="Outfit occasions">
          {categories.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              className={category === id ? "active" : ""}
              aria-pressed={category === id}
              onClick={() => changeCategory(id)}
            >
              <span>
                <Icon size={18} />
              </span>
              <small>{label}</small>
            </button>
          ))}
        </div>
        {error && (
          <div className="vell-error" role="alert">
            {error}
            {!user.data && mode === "live" && (
              <Link href="/login?returnTo=%2Fvell">
                Sign in <ArrowUpRight size={13} />
              </Link>
            )}
          </div>
        )}
        <div className="vell-grid" aria-busy={busy}>
          {visible.map((look) => (
            <button
              key={look.id}
              className={`vell-outfit-card ${selection === look.id ? "active" : ""}`}
              onClick={() => selectDemo(look.id)}
              aria-label={`View ${look.title}`}
              title={
                look.items.length
                  ? look.items.map(({ name }) => name).join(" · ")
                  : undefined
              }
              aria-pressed={selection === look.id}
            >
              <img src={look.image} alt="" />
              <span>{look.title}</span>
            </button>
          ))}
          {outfits.map((outfit) => (
            <button
              key={outfit.outfit_id}
              className={`vell-outfit-card live ${selection === outfit.outfit_id ? "active" : ""}`}
              onClick={() => {
                setMode("live");
                setSelection(outfit.outfit_id);
                setJob(null);
                setMobilePanel(false);
              }}
              aria-label={`Try on ${outfit.name}`}
            >
              <div className="vell-product-collage">
                {outfit.garments.map(
                  ({ product }) =>
                    product.image && (
                      <img key={product.id} src={product.image.url} alt="" />
                    ),
                )}
              </div>
              <span>{outfit.name}</span>
            </button>
          ))}
        </div>
      </aside>
      <div className="vell-mobile-toggle">
        <button onClick={() => setMobilePanel(true)}>
          <Menu size={17} /> Outfits{" "}
          <span>{visible.length + outfits.length}</span>
        </button>
      </div>
      <footer className="vell-toolbar">
        <div className="vell-toolbar-bottom">
          <div className="vell-actions glass">
            <button onClick={() => traverse("undo")} disabled={!history.length}>
              <Undo2 size={18} /> Undo
            </button>
            <button onClick={() => traverse("redo")} disabled={!future.length}>
              <Redo2 size={18} /> <span ref={redoLabelRef}>Redo</span>
            </button>
            <button
              onClick={() => {
                requestVersion.current++;
                setHistory([]);
                setFuture([]);
                setSelection(
                  model?.name && modelSlugs[model.name]
                    ? `${modelSlugs[model.name]}-everyday`
                    : "street",
                );
                setCategory("all");
                setMode("demo");
                setHistory([]);
                setFuture([]);
                setFilter("Cool Studio");
                setConsent(false);
                setMobilePanel(false);
                setSection("Outfits");
                setPanel(null);
                setError("");
                setJob(null);
                setZoom(100);
              }}
            >
              <RotateCcw size={18} /> Reset
            </button>
          </div>
          <StudioFilter
            value={filter}
            image={shownImage}
            onChange={(next) => remember({ selection, category, filter: next })}
          />
          <button
            className="vell-save glass"
            disabled={saving || !activeSelection}
            aria-busy={saving}
            title={isSaved ? "Open saved library" : "Save to library"}
            onClick={() => void save()}
          >
            {isSaved ? <Check size={17} /> : <Save size={17} />}{" "}
            {saving
              ? "SAVING…"
              : isSaved
                ? "SAVED TO LIBRARY"
                : "SAVE TO LIBRARY"}
          </button>
        </div>
      </footer>
      {panel && (
        <div className="vell-dialog-backdrop" onClick={() => setPanel(null)}>
          <section
            className={`vell-dialog glass${panel === "Backdrops" ? " vell-backdrop-dialog" : ""}`}
            role="dialog"
            aria-modal="true"
            aria-label={panel}
            onClick={(event) => event.stopPropagation()}
          >
            <button
              className="vell-dialog-close"
              onClick={() => {
                setPanel(null);
                if (panel === "Backdrops") backdropButtonRef.current?.focus();
              }}
              aria-label="Close"
            >
              <X size={20} />
            </button>
            <h2>{panel}</h2>
            {panel === "Backdrops" ? (
              <div className="vell-backdrop-groups">
                {backdropGroups.map((group) => (
                  <section key={group.name} aria-label={group.name}>
                    <h3>{group.name}</h3>
                    <div className="vell-backdrop-picker">
                      {group.entries.map((entry) => (
                        <button
                          key={entry.id}
                          type="button"
                          aria-pressed={backdrop.id === entry.id}
                          onClick={() => {
                            if (entry.id !== backdrop.id) {
                              setPreviousBackdrop(backdrop);
                              setBackdrop(entry);
                            }
                            try {
                              localStorage.setItem(
                                backdropStorageKey,
                                entry.id,
                              );
                            } catch {
                              // The selected backdrop still works for this visit.
                            }
                            setPanel(null);
                            backdropButtonRef.current?.focus();
                          }}
                        >
                          <img src={entry.image} alt="" />
                          <span>
                            {entry.name}
                            {backdrop.id === entry.id && <Check size={15} />}
                          </span>
                        </button>
                      ))}
                    </div>
                  </section>
                ))}
              </div>
            ) : panel === "Library" ? (
              <>
                <h3>Favorites ({favorites.length})</h3>
                <p>Favorites are saved on this device.</p>
                <div className="vell-library">
                  {favorites.length ? (
                    favorites.map((entry) => (
                      <div key={entry.key}>
                        <button onClick={() => restoreFavorite(entry)}>
                          <img src={entry.image} alt="" />
                          {entry.name}
                        </button>
                        <button
                          aria-label={`Remove from favorites ${entry.name}`}
                          onClick={() =>
                            updateFavorites(
                              favorites.filter(
                                (item) => item.key !== entry.key,
                              ),
                            )
                          }
                        >
                          <Heart size={14} fill="currentColor" /> Remove from
                          favorites
                        </button>
                      </div>
                    ))
                  ) : (
                    <p>
                      No favorites yet. Tap the heart to add the current outfit.
                    </p>
                  )}
                </div>
                <h3>Illustrative looks</h3>
                <p>Illustrative looks saved on this device</p>
                <div className="vell-library">
                  {saved.length ? (
                    saved.map((id) => {
                      const look = allLooks.find((entry) => entry.id === id);
                      return (
                        look && (
                          <div key={id}>
                            <button
                              onClick={() => {
                                const owner = models.find(
                                  (entry) =>
                                    entry.name ===
                                    (look.modelName || "Han Seo-yeon"),
                                );
                                if (owner) {
                                  chooseModel(owner);
                                }
                                setMode("demo");
                                setCategory("all");
                                setSelection(id);
                                setPanel(null);
                              }}
                            >
                              <img src={look.image} alt="" />
                              {look.title}
                            </button>
                            <button
                              onClick={() => {
                                const next = saved.filter(
                                  (entry) => entry !== id,
                                );
                                try {
                                  localStorage.setItem(
                                    "vell-demo-library",
                                    JSON.stringify(next),
                                  );
                                  setSaved(next);
                                } catch {
                                  toast(
                                    "Unable to update the library on this device.",
                                  );
                                }
                              }}
                            >
                              Remove
                            </button>
                          </div>
                        )
                      );
                    })
                  ) : (
                    <p>No illustrative looks saved yet.</p>
                  )}
                </div>
                {user.data && (
                  <>
                    <h3>Outfits saved with the assistant</h3>
                    {savedOutfits.length ? (
                      savedOutfits.map((entry) => (
                        <div
                          key={entry.saved_outfit_id}
                          className="vell-saved-row"
                        >
                          <button
                            onClick={() =>
                              void restoreSavedOutfit(entry.saved_outfit_id)
                            }
                          >
                            {entry.name} ·{" "}
                            {entry.reference.source === "illustrative"
                              ? "Illustrative"
                              : "Catalog"}
                          </button>
                          <button
                            onClick={() =>
                              void api(
                                `/vell/saved-outfits/${entry.saved_outfit_id}`,
                                { method: "DELETE" },
                              )
                                .then(() =>
                                  setSavedOutfits((current) =>
                                    current.filter(
                                      (item) =>
                                        item.saved_outfit_id !==
                                        entry.saved_outfit_id,
                                    ),
                                  ),
                                )
                                .catch((cause) => setError(message(cause)))
                            }
                          >
                            Remove
                          </button>
                        </div>
                      ))
                    ) : (
                      <p>No outfits saved with the assistant yet.</p>
                    )}
                    <h3>Saved try-on images</h3>
                    {serverSaved.length ? (
                      serverSaved.map((entry) => (
                        <div
                          key={entry.saved_look_id}
                          className="vell-saved-row"
                        >
                          <button
                            onClick={() =>
                              void restoreSaved(entry.saved_look_id)
                            }
                          >
                            {entry.name}
                          </button>
                          <button
                            onClick={() =>
                              void api(
                                `/vell/saved-looks/${entry.saved_look_id}`,
                                { method: "DELETE" },
                              )
                                .then(() => {
                                  setSavedResults((current) =>
                                    current.filter(
                                      (id) => id !== entry.result_id,
                                    ),
                                  );
                                  setServerSaved((current) =>
                                    current.filter(
                                      (item) =>
                                        item.saved_look_id !==
                                        entry.saved_look_id,
                                    ),
                                  );
                                })
                                .catch((cause) => setError(message(cause)))
                            }
                          >
                            Remove
                          </button>
                        </div>
                      ))
                    ) : (
                      <p>No try-on images saved yet.</p>
                    )}
                    <Link href="/my-looks">
                      Open library <ArrowUpRight size={13} />
                    </Link>
                  </>
                )}
              </>
            ) : panel === "Models" || panel === "DNA" || panel === "Face" ? (
              <>
                <p>
                  Choose an available model. Face and hair customization is not
                  supported yet.
                </p>
                {models.length ? (
                  <div className="vell-model-picker">
                    {models.map((entry) => (
                      <button
                        key={entry.model_id}
                        onClick={() => chooseModel(entry)}
                      >
                        <img src={entry.portrait_url} alt="" />
                        <span>{entry.name}</span>
                      </button>
                    ))}
                  </div>
                ) : (
                  <div className="vell-model-state">
                    <p role={modelsStatus === "error" ? "alert" : "status"}>
                      {modelsStatus === "loading"
                        ? "Loading models…"
                        : modelsStatus === "error"
                          ? "Unable to load models. Please try again."
                          : "No models are available in the studio yet."}
                    </p>
                    {modelsStatus !== "loading" && (
                      <button
                        type="button"
                        className="vell-dialog-button"
                        onClick={() => {
                          setModelsStatus("loading");
                          setModelsAttempt((attempt) => attempt + 1);
                        }}
                      >
                        Reload models
                      </button>
                    )}
                  </div>
                )}
              </>
            ) : panel === "Menu" ? (
              <div className="vell-dialog-links">
                <Link href="/">Home</Link>
                <Link href="/catalog">Collection</Link>
                <Link href="/my-looks">My looks</Link>
                <Link href="/stylist">AI Stylist</Link>
              </div>
            ) : panel === "Shopping bag" ? (
              <>
                {!user.data ? (
                  <p>
                    Sign in to view your shopping bag.{" "}
                    <Link href="/login?returnTo=%2Fvell">Sign in</Link>
                  </p>
                ) : bag.length ? (
                  bag.map(({ product }) => (
                    <div className="vell-saved-row" key={product.id}>
                      <span>{product.name}</span>
                      <button
                        onClick={() =>
                          void api(`/vell/shopping-bag/items/${product.id}`, {
                            method: "DELETE",
                          })
                            .then(() =>
                              setBag((current) =>
                                current.filter(
                                  (item) => item.product.id !== product.id,
                                ),
                              ),
                            )
                            .catch((cause) => setError(message(cause)))
                        }
                      >
                        Remove
                      </button>
                    </div>
                  ))
                ) : (
                  <p>Your shopping bag is empty.</p>
                )}
                <Link href="/catalog">
                  Open collection <ArrowUpRight size={14} />
                </Link>
              </>
            ) : (
              <>
                <p>
                  Editing tools for {panel} are not available yet. Choose an
                  outfit or switch to an available model.
                </p>
                <button
                  className="vell-dialog-button"
                  onClick={() => setPanel("Models")}
                >
                  Choose model
                </button>
                <button
                  className="vell-dialog-button"
                  onClick={() => {
                    setPanel(null);
                    setSection("Outfits");
                    setMobilePanel(true);
                  }}
                >
                  View outfits
                </button>
              </>
            )}
            {error && <p role="alert">{error}</p>}
          </section>
        </div>
      )}
    </div>
  );
}

function AnimatedAvatar({
  src,
  alt,
  shoppingTargets,
  onExpired,
}: {
  src: string;
  alt: string;
  shoppingTargets: ShoppingTarget[];
  onExpired: () => void;
}) {
  const [loaded, setLoaded] = useState({ src: "", width: 1, height: 1 });
  const [frame, setFrame] = useState({ src, previous: "" });
  useEffect(() => {
    let cancelled = false;
    const incoming = new window.Image();
    incoming.src = src;
    incoming
      .decode()
      .then(() => {
        if (!cancelled) {
          // Also handles an SSR image that loaded before React attached onLoad.
          setLoaded({
            src,
            width: incoming.naturalWidth,
            height: incoming.naturalHeight,
          });
          setFrame((current) =>
            current.src === src ? current : { src, previous: current.src },
          );
        }
      })
      .catch(() => {
        /* Keep the last valid image if loading fails. */
      });
    return () => {
      cancelled = true;
    };
  }, [src]);
  useEffect(() => {
    if (!frame.previous) return;
    const timer = window.setTimeout(
      () => setFrame((current) => ({ ...current, previous: "" })),
      window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 200,
    );
    return () => window.clearTimeout(timer);
  }, [frame.src, frame.previous]);
  return (
    <>
      {frame.previous && (
        <img
          src={frame.previous}
          alt=""
          aria-hidden="true"
          className="vell-avatar-previous"
        />
      )}
      <img
        key={frame.src}
        src={frame.src}
        alt={alt}
        className={`vell-avatar-current ${frame.previous ? "vell-avatar-enter" : ""}`}
      />
      {frame.src === src && loaded.src === src && !frame.previous && (
        <VellShoppingOverlay
          key={`shopping-${src}`}
          targets={shoppingTargets}
          width={loaded.width}
          height={loaded.height}
          onExpired={onExpired}
        />
      )}
      {frame.previous && (
        <span
          key={`glow-${frame.src}`}
          className="vell-outfit-glow"
          aria-hidden="true"
        />
      )}
    </>
  );
}

const studioFilters = [
  { name: "Cool Studio", description: "Cool · Crisp", tone: "cool" },
  {
    name: "Neutral Studio",
    description: "Balanced · Natural",
    tone: "neutral",
  },
  { name: "Warm Studio", description: "Warm · Soft", tone: "warm" },
];
function StudioFilter({
  value,
  image,
  onChange,
}: {
  value: string;
  image: string;
  onChange: (value: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const menuId = useId();
  useEffect(() => {
    if (!open) return;
    root.current
      ?.querySelector<HTMLElement>('[role="option"][aria-selected="true"]')
      ?.focus();
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);
  function choose(name: string) {
    onChange(name);
    setOpen(false);
    trigger.current?.focus();
  }
  return (
    <div
      className="vell-filter glass"
      ref={root}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          setOpen(false);
          trigger.current?.focus();
        }
        if (!open) {
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            setOpen(true);
          }
          return;
        }
        const options = Array.from(
          root.current?.querySelectorAll<HTMLButtonElement>(
            '[role="option"]',
          ) || [],
        );
        const index = options.indexOf(
          document.activeElement as HTMLButtonElement,
        );
        let next = index;
        if (event.key === "ArrowDown") next = (index + 1) % options.length;
        else if (event.key === "ArrowUp")
          next = (index - 1 + options.length) % options.length;
        else if (event.key === "Home") next = 0;
        else if (event.key === "End") next = options.length - 1;
        else return;
        event.preventDefault();
        options[next]?.focus();
      }}
    >
      <div className="vell-filter-heading">
        <span>STUDIO LIGHTING</span>
        <button
          ref={trigger}
          className="vell-filter-trigger"
          aria-label="Filter"
          aria-haspopup="listbox"
          aria-expanded={open}
          aria-controls={open ? menuId : undefined}
          onClick={() => setOpen(!open)}
        >
          <span
            className="vell-filter-tone"
            data-tone={
              studioFilters.find((entry) => entry.name === value)?.tone
            }
          />
          <span>{value}</span>
          <ChevronDown size={14} />
        </button>
      </div>
      <div className="vell-filter-swatches" aria-label="Lighting presets">
        {studioFilters.map(({ name }) => (
          <button
            key={name}
            data-filter={name}
            aria-label={name}
            aria-pressed={value === name}
            onClick={() => choose(name)}
          >
            <img src={image} alt="" />
          </button>
        ))}
      </div>
      {open && (
        <div
          className="vell-light-menu"
          id={menuId}
          role="listbox"
          aria-label="Studio lighting"
        >
          {studioFilters.map(({ name, description, tone }) => (
            <button
              key={name}
              role="option"
              aria-selected={value === name}
              onClick={() => choose(name)}
            >
              <span className="vell-light-preview" data-tone={tone} />
              <span className="vell-light-copy">
                <strong>{name}</strong>
                <small>{description}</small>
              </span>
              {value === name && <Check size={16} />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
