"use client";

import Link from "next/link";
import {
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from "react";
import { ArrowLeft, ArrowRight, Camera, ShoppingBag, X } from "lucide-react";
import { FittingRoom } from "@/components/try-on/fitting-room";
import { FreeFittingPreview } from "@/components/try-on/free-fitting-preview";
import { PhotoFittingPreview } from "@/components/try-on/photo-fitting-preview";
import { LiveAIFittingPreview } from "@/components/try-on/live-ai-fitting-preview";
import { SnapFittingPreview } from "@/components/try-on/snap-fitting-preview";
import { LiveFittingPreview } from "@/components/try-on/live-fitting-preview";
import { selectForTryOn } from "@/lib/clothing-rack";
import { clothing, womensJackets } from "./rack-collection";
import styles from "./virtual-store.module.css";

const sections = ["Store", "Clothing", "Women", "Bags", "Shoes"] as const;
type Section = (typeof sections)[number];
type Panel = "product" | "info" | "studio" | "try" | "accessory" | null;
type Mode = "free" | "photo" | "ai" | "local" | "snap";

function Brand({ small = false }: { small?: boolean }) {
  return (
    <span
      className={small ? styles.smallBrand : styles.brand}
      aria-label="TALUS Virtual Store"
    >
      <svg viewBox="0 0 120 44" fill="none" aria-hidden="true">
        <path
          d="m3 38 22-20 5 14L59 5l30 28 4-14 24 21"
          stroke="currentColor"
          strokeWidth="5"
        />
      </svg>
      <strong>TALUS</strong>
      {small && <span>VIRTUAL STORE</span>}
    </span>
  );
}

function Dialog({
  title,
  children,
  close,
  wide = false,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    ref.current?.showModal();
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = overflow;
      previous?.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className={`${styles.dialog} ${wide ? styles.wideDialog : ""}`}
      aria-label={title}
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) close();
      }}
    >
      <div className={styles.dialogHeader}>
        <h2>{title}</h2>
        <button aria-label="Close panel" onClick={close}>
          <X size={20} />
        </button>
      </div>
      {children}
    </dialog>
  );
}

function Shelf({
  kind,
  onSelect,
}: {
  kind: "Bags" | "Shoes";
  onSelect: (index: number) => void;
}) {
  return (
    <div
      className={`${styles.shelf} ${kind === "Bags" ? styles.bagShelf : styles.shoeShelf}`}
      aria-label={`${kind} display`}
    >
      {Array.from({ length: 9 }, (_, index) => (
        <button
          key={index}
          aria-label={`View ${kind.toLowerCase()} ${index + 1}`}
          onClick={() => onSelect(index)}
        />
      ))}
    </div>
  );
}

export function VirtualStore() {
  const [section, setSection] = useState<Section>("Clothing");
  const [selections, setSelections] = useState({ Clothing: 0, Women: 0 });
  const collection = section === "Women" ? "Women" : "Clothing";
  const garments = collection === "Women" ? womensJackets : clothing;
  const selected = selections[collection];
  function setSelected(value: number | ((index: number) => number)) {
    setSelections((previous) => ({
      ...previous,
      [collection]:
        typeof value === "function" ? value(previous[collection]) : value,
    }));
  }
  const [panel, setPanel] = useState<Panel>(null);
  const [mode, setMode] = useState<Mode>("free");
  const [shift, setShift] = useState(0);
  const [hovered, setHovered] = useState<number | null>(null);
  const [direction, setDirection] = useState(1);
  const [accessory, setAccessory] = useState({
    kind: "Bags" as "Bags" | "Shoes",
    index: 0,
  });
  const drag = useRef<{ x: number; pointer: number } | null>(null);
  const suppressClick = useRef(false);
  const rack = useRef<HTMLDivElement>(null);
  const product = garments[selected];
  const selection = selectForTryOn(product);
  const close = () => setPanel(null);
  const step = (delta: number) =>
    setSelected((index) => (index + delta + garments.length) % garments.length);
  function navigate(next: Section) {
    setHovered(null);
    setDirection(sections.indexOf(next) > sections.indexOf(section) ? 1 : -1);
    setSection(next);
    setShift(0);
  }
  function openAccessory(kind: "Bags" | "Shoes", index: number) {
    setAccessory({ kind, index });
    setPanel("accessory");
  }
  function finishDrag(cancelled = false) {
    if (!drag.current) return;
    drag.current = null;
    suppressClick.current = Math.abs(shift) > 8;
    if (!cancelled && Math.abs(shift) > 35) step(shift < 0 ? 1 : -1);
    setShift(0);
  }

  function renderCollection(kind: "Clothing" | "Women") {
    const garments = kind === "Women" ? womensJackets : clothing;
    const selected = selections[kind];
    const product = garments[selected];
    const setSelected = (index: number) =>
      setSelections((previous) => ({ ...previous, [kind]: index }));
    const step = (delta: number) =>
      setSelected((selected + delta + garments.length) % garments.length);
    return (
      <>
        <div className={styles.wallBrand}>
          <Brand />
        </div>
        <div
          ref={rack}
          className={styles.rack}
          role="region"
          aria-label={
            kind === "Women" ? "Women’s jacket rack" : "Clothing rack"
          }
          aria-roledescription="carousel"
          tabIndex={0}
          onKeyDown={(event) => {
            if (["ArrowLeft", "ArrowRight"].includes(event.key)) {
              event.preventDefault();
              step(event.key === "ArrowLeft" ? -1 : 1);
            }
          }}
          onPointerDown={(event) => {
            if (!event.isPrimary || event.button !== 0) return;
            setHovered(null);
            suppressClick.current = false;
            drag.current = { x: event.clientX, pointer: event.pointerId };
          }}
          onPointerMove={(event) => {
            if (drag.current?.pointer === event.pointerId) {
              const delta = event.clientX - drag.current.x;
              if (Math.abs(delta) > 8) {
                event.currentTarget.setPointerCapture(event.pointerId);
                setShift(delta);
              }
            }
          }}
          onPointerUp={() => finishDrag()}
          onPointerLeave={() => setHovered(null)}
          onPointerCancel={() => finishDrag(true)}
          onLostPointerCapture={(event) => {
            if (event.target === event.currentTarget) finishDrag(true);
          }}
          onClickCapture={(event) => {
            if (suppressClick.current) {
              event.preventDefault();
              event.stopPropagation();
              suppressClick.current = false;
            }
          }}
        >
          <div className={styles.rail} />
          {Array.from(
            { length: garments.length },
            (_, index) => index - Math.floor((garments.length - 1) / 2),
          ).map((offset) => {
            const garmentIndex =
              (selected + offset + garments.length * 2) % garments.length;
            const garment = garments[garmentIndex];
            return (
              <button
                key={offset}
                className={styles.garment}
                data-selected={offset === 0}
                data-dragging={shift !== 0}
                data-hovered={hovered === offset && shift === 0}
                onPointerEnter={(event) => {
                  if (
                    event.pointerType === "mouse" &&
                    event.buttons === 0 &&
                    !drag.current
                  )
                    setHovered(offset);
                }}
                style={
                  {
                    "--offset": offset,
                    "--shift": `${shift}px`,
                    "--hover-gap":
                      hovered === null || hovered === offset
                        ? "0cqw"
                        : `${Math.sign(offset - hovered) * 1.2}cqw`,
                    "--turn": `${offset === 0 ? 0 : offset < 0 ? 28 : -28}deg`,
                  } as CSSProperties
                }
                aria-label={
                  offset === 0
                    ? `View details: ${garment.name}`
                    : `Select ${garment.name}`
                }
                aria-pressed={offset === 0}
                onClick={() =>
                  offset === 0 ? setPanel("product") : setSelected(garmentIndex)
                }
              >
                <img
                  src={garment.frontImage!}
                  alt={garment.name}
                  draggable={false}
                />
              </button>
            );
          })}
        </div>
      </>
    );
  }

  return (
    <section className={styles.store} aria-label="Virtual try-on store">
      <div className={styles.room} data-section={section}>
        <header className={styles.header}>
          <Link href="/vell" aria-label="Back to Vell" className={styles.back}>
            <ArrowLeft size={16} />
          </Link>
          <Brand small />
          <span className={styles.headerNote}>VIRTUAL SHOWROOM</span>
          <button
            className={styles.bagButton}
            aria-label="Open fitting room"
            onClick={() => setPanel("studio")}
          >
            <ShoppingBag size={16} />
            <span>Fitting room</span>
          </button>
        </header>
        <div
          key={
            section === "Clothing" || section === "Women" ? "wardrobe" : section
          }
          className={styles.scene}
          style={{ "--direction": direction } as CSSProperties}
        >
          <div className={styles.wall} aria-hidden="true" />
          <div className={styles.floor} aria-hidden="true" />
          <svg
            className={styles.contours}
            viewBox="0 0 1000 562"
            preserveAspectRatio="none"
            aria-hidden="true"
          >
            {[0, 9, 18, 27, 36].map((offset) => (
              <g key={offset} transform={`translate(${offset},${offset / 2})`}>
                <path d="M-60 360C130 380-60 445 85 540M-60 350C120 370-70 440 75 540M940 20c-70 90 70 70 20 180s-25 180 70 200M930 510c-50 25-20 70-60 90" />
              </g>
            ))}
          </svg>
          {section === "Clothing" || section === "Women" ? (
            <div
              className={styles.wardrobeViewport}
              data-view={collection}
              aria-label="3D clothing room"
            >
              <div className={styles.wardrobeOrbit}>
                <div className={styles.roomFloor} aria-hidden="true" />
                {(["Clothing", "Women"] as const).map((kind) => (
                  <div
                    key={kind}
                    className={`${styles.wardrobeWall} ${kind === "Women" ? styles.womenWall : styles.menWall}`}
                    data-wall={kind}
                    inert={collection !== kind}
                    aria-hidden={collection !== kind}
                  >
                    <div className={styles.wallLight} aria-hidden="true" />
                    <span className={styles.departmentSign}>
                      {kind === "Women"
                        ? "WOMEN’S COLLECTION"
                        : "MEN’S COLLECTION"}
                    </span>
                    {renderCollection(kind)}
                  </div>
                ))}
              </div>
              <div className={styles.roomVignette} aria-hidden="true" />
            </div>
          ) : section === "Bags" || section === "Shoes" ? (
            <Shelf
              kind={section}
              onSelect={(index) => openAccessory(section, index)}
            />
          ) : (
            <div className={styles.overview}>
              <button
                onClick={() => navigate("Clothing")}
                className={styles.overviewClothing}
              >
                <Brand />
                <div>
                  {clothing.slice(0, 4).map((garment) => (
                    <img key={garment.id} src={garment.frontImage!} alt="" />
                  ))}
                </div>
                <span>Clothing</span>
              </button>
              <div>
                <Shelf kind="Bags" onSelect={() => navigate("Bags")} />
                <button
                  className={styles.overviewLabel}
                  onClick={() => navigate("Bags")}
                >
                  Bags
                </button>
              </div>
              <div>
                <Shelf kind="Shoes" onSelect={() => navigate("Shoes")} />
                <button
                  className={styles.overviewLabel}
                  onClick={() => navigate("Shoes")}
                >
                  Shoes
                </button>
              </div>
            </div>
          )}
        </div>
        <div className={styles.bottomBar}>
          <div className={styles.selectionSummary} aria-live="polite">
            <span>
              {section === "Clothing"
                ? "MEN’S COLLECTION"
                : section === "Women"
                  ? "WOMEN’S COLLECTION"
                  : "THE SHOWROOM"}
            </span>
            {section === "Clothing" || section === "Women" ? (
              <button onClick={() => setPanel("product")}>
                {product.name}
              </button>
            ) : (
              <strong>Find your next favorite.</strong>
            )}
            <small>
              {section === "Clothing" || section === "Women"
                ? `${String(selected + 1).padStart(2, "0")} / ${String(garments.length).padStart(2, "0")} · Drag to explore`
                : "Explore our collections"}
            </small>
          </div>
          <nav className={styles.navigation} aria-label="Store departments">
            {sections.map((item) => (
              <button
                key={item}
                aria-pressed={section === item}
                onClick={() => navigate(item)}
              >
                {item === "Women"
                  ? "Women’s Clothing"
                  : item === "Clothing"
                    ? "Men’s Clothing"
                    : item}
              </button>
            ))}
            <span />
            <button
              aria-label="About this virtual store"
              onClick={() => setPanel("info")}
            >
              i
            </button>
          </nav>
          <div className={styles.collectionActions}>
            {(section === "Clothing" || section === "Women") && (
              <>
                <button aria-label="Previous garment" onClick={() => step(-1)}>
                  <ArrowLeft size={18} />
                </button>
                <button aria-label="Next garment" onClick={() => step(1)}>
                  <ArrowRight size={18} />
                </button>
                <button
                  className={styles.tryAction}
                  aria-label={`Try on ${product.name}`}
                  onClick={() => setPanel("try")}
                >
                  <Camera size={17} />
                  <span>Try it on</span>
                </button>
              </>
            )}
          </div>
        </div>
      </div>
      {panel && (
        <Dialog
          title={
            panel === "product" || panel === "try"
              ? product.name
              : panel === "studio"
                ? "The Fitting Room"
                : panel === "accessory"
                  ? `${accessory.kind} · ${accessory.index + 1}`
                  : "TALUS · Virtual Store"
          }
          close={close}
          wide={panel === "studio" || panel === "try"}
        >
          {panel === "info" && (
            <div className={styles.info}>
              <p>
                Kéo giá áo hoặc dùng phím ← → để khám phá. Chọn một trang phục
                để xem chi tiết và thử trên ảnh hoặc camera.
              </p>
              <p>
                Chuyển khu trưng bày bằng thanh danh mục phía dưới. Túi và giày
                là hình tham chiếu từ video, chưa hỗ trợ thử đồ.
              </p>
              <Link href="/vell">← Back to Vell</Link>
            </div>
          )}
          {panel === "product" && (
            <div className={styles.productDetail}>
              <img src={product.frontImage!} alt={product.name} />
              <p>{product.description}</p>
              <button
                className={styles.primary}
                onClick={() => setPanel("try")}
              >
                <Camera size={17} /> Try On Now
              </button>
            </div>
          )}
          {panel === "accessory" && (
            <div className={styles.accessoryDetail}>
              {
                <div
                  className={`${styles.accessoryImage} ${accessory.kind === "Bags" ? styles.bagShelf : styles.shoeShelf}`}
                  aria-hidden="true"
                />
              }
              <p>
                Mẫu trưng bày tham chiếu từ cửa hàng ảo. Chức năng thử đồ hiện
                hỗ trợ trang phục trong mục Clothing.
              </p>
              <button
                className={styles.primary}
                onClick={() => {
                  close();
                  navigate("Clothing");
                }}
              >
                Explore clothing <ArrowRight size={16} />
              </button>
            </div>
          )}
          {panel === "studio" && (
            <div className={styles.studio}>
              <FittingRoom />
            </div>
          )}
          {panel === "try" && (
            <div className={styles.tryPanel}>
              <nav className="ai-mode-picker" aria-label="Chế độ thử đồ">
                {(
                  [
                    ["free", "Thử nghiệm miễn phí"],
                    ["photo", "Ảnh AI"],
                    ["ai", "AI trực tiếp"],
                    ["local", "Camera trên máy"],
                    ["snap", "Snap 3D"],
                  ] as const
                ).map(([value, label]) => (
                  <button
                    key={value}
                    aria-pressed={mode === value}
                    onClick={() => setMode(value)}
                  >
                    {label}
                  </button>
                ))}
              </nav>
              {mode === "free" ? (
                <FreeFittingPreview product={product} onClose={close} />
              ) : mode === "photo" ? (
                <PhotoFittingPreview product={product} onClose={close} />
              ) : mode === "ai" ? (
                <LiveAIFittingPreview
                  garments={garments}
                  selectedId={product.id}
                  onSelect={(id) => {
                    const index = garments.findIndex((item) => item.id === id);
                    if (index >= 0) setSelected(index);
                  }}
                  onClose={close}
                />
              ) : mode === "snap" ? (
                <SnapFittingPreview onClose={close} />
              ) : !selection ? (
                <p role="status">
                  Chọn chế độ Ảnh AI để thử mẫu áo này trên ảnh của bạn.
                </p>
              ) : (
                <LiveFittingPreview
                  outfit={selection ? { top: selection } : {}}
                  onRemove={() => {}}
                  onClose={close}
                />
              )}
            </div>
          )}
        </Dialog>
      )}
    </section>
  );
}
