"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import {
  ArrowLeft,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Upload,
  X,
} from "lucide-react";

const sections = {
  Outerwear: [
    ["Hooded puffer", "/images/vell-rack/navy-puffer.png"],
    ["Track jacket", "elevated-active/chartreuse-track-jacket"],
    ["Sand blazer", "soft-tailoring/sand-blazer"],
    ["Denim jacket", "city-denim/cropped-denim-jacket"],
    ["Leather bomber", "monochrome-edge/black-leather-bomber"],
    ["Utility overshirt", "modern-utility/green-overshirt"],
    ["Cropped jacket", "after-dark/cropped-jacket"],
  ],
  Tops: [
    ["Oxford shirt", "neo-prep/blue-oxford-shirt"],
    ["Ivory knit", "soft-tailoring/ivory-knit"],
    ["Burgundy cardigan", "neo-prep/burgundy-cardigan"],
    ["Heavy tee", "modern-utility/heavy-tee"],
    ["Ivory blouse", "coral-weekend/ivory-blouse"],
  ],
  Bottoms: [
    ["Wide jeans", "city-denim/indigo-wide-jeans"],
    ["Cargo trousers", "modern-utility/charcoal-cargo"],
    ["Pleated trousers", "neo-prep/charcoal-pleated-trousers"],
    ["Red skirt", "coral-weekend/red-skirt"],
    ["Cream trousers", "soft-tailoring/cream-trousers"],
  ],
};
type Section = keyof typeof sections;
function src(path: string) {
  return path.startsWith("/") ? path : "/images/products/" + path + ".png";
}

function FittingPreview({
  item,
  bottoms,
  close,
}: {
  item: string[];
  bottoms: boolean;
  close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const [photo, setPhoto] = useState<File>();
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  const [scale, setScale] = useState(40);
  const [point, setPoint] = useState({ x: 50, y: bottoms ? 68 : 39 });
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  useEffect(() => {
    if (!photo) return;
    const next = URL.createObjectURL(photo);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [photo]);
  function move(e: React.PointerEvent) {
    const box = stage.current!.getBoundingClientRect();
    const bound = (v: number) => Math.max(0, Math.min(100, v));
    setPoint({
      x: bound(((e.clientX - box.left) * 100) / box.width),
      y: bound(((e.clientY - box.top) * 100) / box.height),
    });
  }
  return (
    <dialog className="rack-dialog" ref={dialog} onCancel={close}>
      <header>
        <h2>{item[0]}</h2>
        <button onClick={close} aria-label="Close preview">
          <X />
        </button>
      </header>
      <div
        className="rack-stage"
        ref={stage}
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          move(e);
        }}
        onPointerMove={(e) => {
          if (e.currentTarget.hasPointerCapture(e.pointerId)) move(e);
        }}
      >
        <img
          className="rack-person"
          src={url || "/images/vell-model.png"}
          alt="Fitting preview"
          onError={() => {
            setUrl("");
            setError("This photo could not be displayed.");
          }}
        />
        <img
          draggable={false}
          className="rack-layer"
          src={src(item[1])}
          alt={item[0]}
          style={{
            left: point.x + "%",
            top: point.y + "%",
            width: scale + "%",
          }}
        />
      </div>
      <p>Drag to position the garment. Use the slider to adjust its size.</p>
      <label>
        Garment size{" "}
        <input
          type="range"
          min="10"
          max="100"
          value={scale}
          onChange={(e) => setScale(Number(e.target.value))}
        />
      </label>
      <label className="rack-upload">
        <Upload size={16} /> Use my photo
        <input
          type="file"
          accept="image/*"
          onChange={(e) => {
            if (e.target.files?.[0]) {
              setError("");
              setPhoto(e.target.files[0]);
            }
          }}
        />
      </label>
      {error && <p role="alert">{error}</p>}
    </dialog>
  );
}

export default function Rack() {
  const [section, setSection] = useState<Section>("Outerwear");
  const [index, setIndex] = useState(0);
  const [preview, setPreview] = useState(false);
  const items = sections[section];
  const active = items[index];
  const half = Math.floor(items.length / 2);
  const step = (n: number) =>
    setIndex((i) => (i + n + items.length) % items.length);
  return (
    <section className="vell-rack" aria-label="Fitting room">
      <header className="rack-head">
        <Link href="/vell">
          <ArrowLeft size={16} /> Studio
        </Link>
        <h1>
          VELL <span>/ Fitting room</span>
        </h1>
      </header>
      <div className="rack-wall">
        <div className="rack-rail" />
        {items.map(([name, path], i) => {
          const offset =
            ((i - index + half + items.length) % items.length) - half;
          return (
            <button
              key={path}
              className="rack-piece"
              data-selected={offset === 0}
              aria-label={name}
              aria-pressed={offset === 0}
              style={
                {
                  "--offset": offset,
                  "--angle":
                    offset === 0 ? "0deg" : offset < 0 ? "32deg" : "-32deg",
                } as CSSProperties
              }
              onClick={() => (offset === 0 ? setPreview(true) : setIndex(i))}
            >
              <i className="rack-hanger" aria-hidden="true" />
              <img src={src(path)} draggable={false} alt="" />
            </button>
          );
        })}
      </div>
      <div className="rack-selection">
        <button aria-label="Previous garment" onClick={() => step(-1)}>
          <ChevronLeft />
        </button>
        <div aria-live="polite">
          <small>
            {section} · {index + 1} / {items.length}
          </small>
          <h2>{active[0]}</h2>
        </div>
        <button aria-label="Next garment" onClick={() => step(1)}>
          <ChevronRight />
        </button>
      </div>
      <footer className="rack-dock">
        <nav aria-label="Garment categories">
          {(Object.keys(sections) as Section[]).map((k) => (
            <button
              key={k}
              aria-pressed={section === k}
              onClick={() => {
                setSection(k);
                setIndex(0);
              }}
            >
              {k}
            </button>
          ))}
        </nav>
        <button className="rack-try" onClick={() => setPreview(true)}>
          Try on <ArrowRight size={15} />
        </button>
      </footer>
      {preview && (
        <FittingPreview
          item={active}
          bottoms={section === "Bottoms"}
          close={() => setPreview(false)}
        />
      )}
    </section>
  );
}
