"use client";

import Link from "next/link";
import {
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from "react";
import { ArrowLeft, ArrowRight, Camera, X } from "lucide-react";
import { CPUFittingPreview } from "@/components/try-on/cpu-fitting-preview";
import {
  clothing,
  womensJackets,
  previewClothing,
  previewWomen,
} from "./rack-collection";
import styles from "./virtual-store.module.css";

const sections = ["Store", "Clothing", "Women", "Bags", "Shoes"] as const;
type Section = (typeof sections)[number];
type Panel = "product" | "info" | "try" | "accessory" | "womenCatalog" | null;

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

const racks = {
  shop: { Clothing: clothing, Women: womensJackets },
  preview: { Clothing: previewClothing, Women: previewWomen },
};

export function VirtualStore() {
  const [section, setSection] = useState<Section>("Clothing");
  const [mode, setMode] = useState<keyof typeof racks>("shop");
  const [selections, setSelections] = useState({
    shop: { Clothing: 0, Women: 0 },
    preview: { Clothing: 0, Women: 0 },
  });
  const collection = section === "Women" ? "Women" : "Clothing";
  const garments = racks[mode][collection];
  const selected = selections[mode][collection];
  function setSelected(
    value: number | ((index: number) => number),
    kind: "Clothing" | "Women" = collection,
  ) {
    setSelections((previous) => ({
      ...previous,
      [mode]: {
        ...previous[mode],
        [kind]:
          typeof value === "function" ? value(previous[mode][kind]) : value,
      },
    }));
  }
  const [panel, setPanel] = useState<Panel>(null);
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
    const garments = racks[mode][kind];
    const selected = selections[mode][kind];
    return (
      <>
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
                  offset === 0
                    ? setPanel("product")
                    : setSelected(garmentIndex, kind)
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
          {section === "Women" && (
            <button
              className={styles.catalogButton}
              onClick={() => setPanel("womenCatalog")}
            >
              View all {garments.length}
            </button>
          )}
        </header>
        <div
          key={
            section === "Clothing" || section === "Women" ? "wardrobe" : section
          }
          className={styles.scene}
          style={{ "--direction": direction } as CSSProperties}
        >
          {(section === "Clothing" || section === "Women") && (
            <div
              className={styles.rackSwitch}
              role="group"
              aria-label="Collection"
            >
              {(["shop", "preview"] as const).map((option) => (
                <button
                  key={option}
                  aria-pressed={mode === option}
                  onClick={() => {
                    setHovered(null);
                    setMode(option);
                  }}
                >
                  {option === "shop" ? "Shop collection" : "Try-on only"}
                </button>
              ))}
            </div>
          )}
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
              : panel === "accessory"
                ? `${accessory.kind} · ${accessory.index + 1}`
                : panel === "womenCatalog"
                  ? "Women’s Clothing"
                  : "TALUS · Virtual Store"
          }
          close={close}
          wide={panel === "try" || panel === "womenCatalog"}
        >
          {panel === "womenCatalog" && (
            <ul className={styles.catalogGrid}>
              {garments.map((garment, index) => (
                <li key={garment.id}>
                  <button
                    onClick={() => {
                      setSelected(index);
                      setPanel("product");
                    }}
                  >
                    <img src={garment.frontImage!} alt="" loading="lazy" />
                    <span>{garment.name}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          {panel === "info" && (
            <div className={styles.info}>
              <p>
                Drag the clothing rack or use the ← → keys to explore. Select a
                garment to view its details and try it on with your camera.
              </p>
              <p>
                Use the departments below to explore the showroom. Bags and
                shoes are reference displays and do not support try-on yet.
              </p>
              <Link href="/vell">← Back to Vell</Link>
            </div>
          )}
          {panel === "product" && (
            <div className={styles.productDetail}>
              <img src={product.frontImage!} alt={product.name} />
              <p>
                <strong>Color</strong> · {product.color}
              </p>
              <p>{product.description}</p>
              {product.shoppingUrl && (
                <a
                  className={styles.shopLink}
                  href={product.shoppingUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Shop at Colorful Standard ↗
                </a>
              )}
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
                A reference display from the virtual showroom. Try-on is
                currently available for garments in the clothing collections.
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
          {panel === "try" && (
            <CPUFittingPreview
              key={product.id}
              garment={product.id}
              onClose={close}
            />
          )}
        </Dialog>
      )}
    </section>
  );
}
