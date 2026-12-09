"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, Camera } from "lucide-react";
import { loadARDataset } from "@/lib/ar-dataset";
import {
  rackCategories,
  rackPrice,
  selectForTryOn,
  updateOutfit,
  type GarmentSlot,
  type Outfit,
  type RackProduct,
  type TryOnEngine,
} from "@/lib/clothing-rack";
import { Modal } from "@/components/catalog-screen";
import { ClothingCarousel, GarmentImage } from "./clothing-carousel";
import { LiveFittingPreview } from "./live-fitting-preview";
import { SnapFittingPreview } from "./snap-fitting-preview";
import { FreeFittingPreview } from "./free-fitting-preview";
import { PhotoFittingPreview } from "./photo-fitting-preview";
import { LiveAIFittingPreview } from "./live-ai-fitting-preview";

export function CategoryNavigation({
  categories,
  selected,
  onSelect,
}: {
  categories: { id: string; label: string }[];
  selected: string;
  onSelect: (id: string) => void;
}) {
  return (
    <nav className="rack-categories" aria-label="Garment categories">
      {categories.map((category) => (
        <button
          key={category.id}
          aria-pressed={selected === category.id}
          onClick={() => onSelect(category.id)}
        >
          {category.label}
        </button>
      ))}
    </nav>
  );
}
export function TryOnButton({
  product,
  onTry,
}: {
  product: RackProduct;
  onTry: () => void;
}) {
  return (
    <button
      className="fitting-primary"
      onClick={onTry}
      aria-label={`Try On Now: ${product.name}`}
    >
      <Camera size={18} />
      Try On Now
    </button>
  );
}
export function ProductInformation({
  product,
  onDetails,
}: {
  product: RackProduct;
  onDetails: () => void;
}) {
  return (
    <div
      className="fitting-details rack-product-information"
      key={product.id}
      aria-live="polite"
    >
      <span>
        {product.subcategory.replaceAll("_", " ")} / {product.color}
      </span>
      <h1>{product.name}</h1>
      <p>
        {rackPrice(product)}
        {product.source === "DEMO" && " · Demo product"}
      </p>
      <button className="rack-text-button" onClick={onDetails}>
        View Details
      </button>
    </div>
  );
}
export function ProductDetailPanel({
  product,
  onClose,
  onTry,
}: {
  product: RackProduct;
  onClose: () => void;
  onTry: () => void;
}) {
  return (
    <Modal title={product.name} onClose={onClose}>
      <div className="rack-product-panel">
        <GarmentImage src={product.frontImage} alt={product.name} eager />
        <p>{product.description || "No additional description available."}</p>
        <p>
          {product.subcategory} · {product.color} · {rackPrice(product)}
        </p>
        <p>
          {product.source === "GENERATED"
            ? "AI-generated AR asset · 1086 × 1448 PNG · Transparent background · No physical size assigned"
            : `Available sizes: ${product.availableSizes.join(", ") || "None currently available"}`}
        </p>
        <p>
          {product.tryOnEnabled
            ? "Available for Live AI try-on and local 2D preview."
            : "Try-on is not yet available for this product: a verified AR asset and alignment metadata are required."}
        </p>
        <TryOnButton product={product} onTry={onTry} />
        {product.source === "GENERATED" ? (
          <a href={product.arAsset!} download>
            Download transparent PNG <ArrowRight size={15} />
          </a>
        ) : (
          <Link href={`/shop/${encodeURIComponent(product.id)}`}>
            Open product page <ArrowRight size={15} />
          </Link>
        )}
      </div>
    </Modal>
  );
}

export function VirtualClothingRack() {
  const query = useQuery({
    queryKey: ["virtual-clothing-rack", "ar-dataset-v1"],
    queryFn: ({ signal }) => loadARDataset(signal),
    staleTime: 60_000,
  });
  const [category, setCategory] = useState("all");
  const [selections, setSelections] = useState<Record<string, string>>({});
  const [detail, setDetail] = useState<RackProduct | null>(null);
  const [outfit, setOutfit] = useState<Outfit>({});
  const [cameraOpen, setCameraOpen] = useState(false);
  const [cameraMode, setCameraMode] = useState<
    "free" | "photo" | "ai" | "local" | "snap"
  >("free");
  const [aiSelection, setAISelection] = useState<string>();
  const [notice, setNotice] = useState("");
  const products = useMemo(
    () =>
      (query.data ?? []).filter(
        (p) => category === "all" || p.category === category,
      ),
    [query.data, category],
  );
  const categories = useMemo(() => {
    const known = new Set(rackCategories.map((c) => c.id));
    const extra = [
      ...new Set((query.data ?? []).map((p) => p.category)),
    ].filter((c) => !known.has(c));
    return [
      ...rackCategories,
      ...extra.map((id) => ({ id, label: id.replaceAll("_", " ") })),
    ];
  }, [query.data]);
  const selected =
    products.find((p) => p.id === selections[category]) ?? products[0];
  const index = selected ? products.indexOf(selected) : 0;
  function select(id: string) {
    setAISelection(id);
    setSelections((previous) => ({ ...previous, [category]: id }));
    if (cameraOpen) {
      const product = query.data?.find((item) => item.id === id);
      const selection = product && selectForTryOn(product);
      if (selection) setOutfit((previous) => updateOutfit(previous, selection));
    }
    setNotice("");
  }
  function remove(slot: GarmentSlot) {
    setOutfit((previous) => {
      const next = { ...previous };
      delete next[slot];
      return next;
    });
  }
  const engine: TryOnEngine = {
    mode: "realtime",
    apply: (selection) =>
      setOutfit((previous) => updateOutfit(previous, selection)),
    remove,
  };
  function tryOn(product: RackProduct) {
    const selection = selectForTryOn(product);
    setDetail(null);
    if (!selection) {
      setNotice(
        `Try-on is not yet available for ${product.name}. This product needs an available size, a verified hanger-free AR asset and alignment metadata.`,
      );
      return;
    }
    engine.apply(selection);
    setAISelection(product.id);
    setCameraOpen(true);
    setNotice("");
  }
  return (
    <section className="fitting-room" aria-label="The Fitting Room">
      <header className="fitting-header">
        <Link href="/vell" className="fitting-back">
          <ArrowLeft size={17} />
          Back to Vell
        </Link>
        <span className="fitting-wordmark">
          VELL / THE FITTING ROOM
          <span>CHOOSE A GARMENT · OPEN YOUR CAMERA · TRY IT ON</span>
        </span>
        <a href="/images/ar-dataset/v1/manifest.json" download>
          Dataset metadata
        </a>
      </header>
      <div className="ai-actions" style={{ justifyContent: "center" }}>
        <button
          className="ai-primary"
          onClick={() => {
            setAISelection(selected?.id);
            setCameraMode("free");
            setCameraOpen(true);
          }}
        >
          Upload a photo for AI try-on
        </button>
        <button
          className="ai-secondary"
          onClick={() => {
            setOutfit({});
            setCameraMode("ai");
            setCameraOpen(true);
          }}
        >
          Open camera before choosing clothes
        </button>
        {cameraOpen && cameraMode === "local" && (
          <button className="ai-secondary" onClick={() => setOutfit({})}>
            View original camera
          </button>
        )}
      </div>
      <CategoryNavigation
        categories={categories}
        selected={category}
        onSelect={(id) => {
          setCategory(id);
          setNotice("");
        }}
      />
      {query.isPending ? (
        <div className="rack-state" role="status">
          Loading AR garments…
        </div>
      ) : query.isError ? (
        <div className="rack-state" role="alert">
          <p>We couldn’t load the AR dataset. Please try again.</p>
          <button onClick={() => void query.refetch()}>Retry dataset</button>
        </div>
      ) : selected ? (
        <>
          <ClothingCarousel
            key={category}
            products={products}
            selectedId={selected.id}
            onSelect={select}
            onDetails={() =>
              cameraOpen ? select(selected.id) : setDetail(selected)
            }
          />

          <ProductInformation
            product={selected}
            onDetails={() => setDetail(selected)}
          />
          <div className="fitting-dock">
            <button
              aria-label="Previous garment"
              disabled={products.length < 2}
              onClick={() =>
                select(
                  products[(index - 1 + products.length) % products.length].id,
                )
              }
            >
              <ArrowLeft size={19} />
            </button>
            <span className="fitting-count">
              {index + 1} / {products.length}
            </span>
            <button
              aria-label="Next garment"
              disabled={products.length < 2}
              onClick={() => select(products[(index + 1) % products.length].id)}
            >
              <ArrowRight size={19} />
            </button>
            <span className="fitting-divider" />
            <TryOnButton product={selected} onTry={() => tryOn(selected)} />
          </div>
          {!selected.tryOnEnabled && (
            <p className="rack-availability">
              Try-on assets are not available for this product yet.
            </p>
          )}
        </>
      ) : (
        <div className="rack-state">
          <h1>No garments in this category yet</h1>
          <p>Your saved outfit is still here. Explore another category.</p>
          <button onClick={() => setCategory("all")}>View all garments</button>
        </div>
      )}
      {notice && (
        <p role="status" className="fitting-error">
          {notice}
        </p>
      )}
      {cameraMode === "local" && Object.values(outfit).length > 0 && (
        <aside className="rack-outfit" aria-label="Your outfit">
          <strong>Your outfit</strong>
          {Object.values(outfit).map((item) => (
            <button
              key={item.productId}
              onClick={() => engine.remove(item.metadata.slot)}
              aria-label={`Remove ${item.name}`}
            >
              {item.name} ×
            </button>
          ))}
          {!cameraOpen && (
            <button onClick={() => setCameraOpen(true)}>Open camera</button>
          )}
        </aside>
      )}
      {cameraOpen && (
        <div>
          <nav className="ai-mode-picker" aria-label="Try-on modes">
            <button
              aria-pressed={cameraMode === "free"}
              onClick={() => setCameraMode("free")}
            >
              Free demo
            </button>
            <button
              aria-pressed={cameraMode === "photo"}
              onClick={() => setCameraMode("photo")}
            >
              AI Photo · High quality
            </button>
            <button
              aria-pressed={cameraMode === "ai"}
              onClick={() => setCameraMode("ai")}
            >
              Live AI try-on
            </button>
            <button
              aria-pressed={cameraMode === "local"}
              onClick={() => setCameraMode("local")}
            >
              Local preview
            </button>
            <button
              aria-pressed={cameraMode === "snap"}
              onClick={() => setCameraMode("snap")}
            >
              Snap · Live 3D garment
            </button>
          </nav>
          {cameraMode === "free" ? (
            <FreeFittingPreview
              product={
                (query.data ?? []).find((p) => p.id === aiSelection) ?? selected
              }
              onClose={() => setCameraOpen(false)}
            />
          ) : cameraMode === "photo" ? (
            <PhotoFittingPreview
              product={
                (query.data ?? []).find((p) => p.id === aiSelection) ?? selected
              }
              onClose={() => setCameraOpen(false)}
            />
          ) : cameraMode === "ai" ? (
            <LiveAIFittingPreview
              garments={query.data ?? []}
              selectedId={aiSelection}
              onSelect={(id) => {
                const product = query.data?.find((item) => item.id === id);
                if (product) {
                  setCategory(product.category);
                  setSelections((previous) => ({
                    ...previous,
                    [product.category]: id,
                  }));
                  setAISelection(id);
                }
              }}
              onClose={() => setCameraOpen(false)}
            />
          ) : cameraMode === "snap" ? (
            <SnapFittingPreview onClose={() => setCameraOpen(false)} />
          ) : (
            <LiveFittingPreview
              outfit={outfit}
              onRemove={remove}
              onClose={() => setCameraOpen(false)}
            />
          )}
        </div>
      )}
      {detail && (
        <ProductDetailPanel
          product={detail}
          onClose={() => setDetail(null)}
          onTry={() => tryOn(detail)}
        />
      )}
      <p className="rack-footnote">
        AI video previews garments as you move. The local preview is a
        simulation and does not replace your original clothing.
      </p>
    </section>
  );
}
export function FittingRoom() {
  return <VirtualClothingRack />;
}
