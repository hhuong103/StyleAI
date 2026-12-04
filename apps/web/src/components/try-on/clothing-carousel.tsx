"use client";

import { useEffect, useRef, useState, type CSSProperties } from "react";
import { relativeOffset, type RackProduct } from "@/lib/clothing-rack";

export function ClothingHanger() {
  return (
    <svg className="rack-hanger-svg" viewBox="0 0 240 85" aria-hidden="true">
      <path
        d="M120 25V19c0-5 12-7 12-13a12 12 0 0 0-24 0M120 25 12 72q-6 7 5 7h206q11 0 5-7L120 25"
        fill="none"
        stroke="currentColor"
        strokeWidth="3"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function GarmentImage({
  src,
  alt,
  eager = false,
}: {
  src: string | null;
  alt: string;
  eager?: boolean;
}) {
  const [failed, setFailed] = useState(false);
  const [loaded, setLoaded] = useState(false);
  useEffect(() => {
    setFailed(false);
    setLoaded(false);
  }, [src]);
  if (!src || failed)
    return (
      <span className="rack-image-missing" role="img" aria-label={alt}>
        Image unavailable
      </span>
    );
  return (
    <img
      src={src}
      alt={alt}
      draggable={false}
      loading={eager ? "eager" : "lazy"}
      decoding="async"
      data-loaded={loaded}
      onLoad={() => setLoaded(true)}
      onError={() => setFailed(true)}
    />
  );
}

export function ClothingCarousel({
  products,
  selectedId,
  onSelect,
  onDetails,
}: {
  products: RackProduct[];
  selectedId: string;
  onSelect: (id: string) => void;
  onDetails: () => void;
}) {
  const selected = Math.max(
    0,
    products.findIndex((p) => p.id === selectedId),
  );
  const viewport = useRef<HTMLDivElement>(null);
  const drag = useRef<{
    id: number;
    x: number;
    delta: number;
    moved: boolean;
  } | null>(null);
  const suppressClick = useRef(false);
  const [shift, setShift] = useState(0);
  const step = (n: number) =>
    onSelect(
      products[
        (selected + (n % products.length) + products.length) % products.length
      ].id,
    );
  useEffect(() => {
    for (const delta of [-1, 0, 1]) {
      const p =
        products[(selected + delta + products.length) % products.length];
      if (p)
        for (const src of [p.frontImage, p.leftImage, p.rightImage])
          if (src) {
            const image = new Image();
            image.src = src;
          }
    }
  }, [products, selected]);
  function finish(cancelled: boolean) {
    const current = drag.current;
    if (!current) return;
    drag.current = null;
    suppressClick.current = current.moved;
    if (!cancelled && Math.abs(current.delta) > 35) {
      const spacing =
        window.innerWidth <= 650
          ? 235
          : Math.max(250, Math.min(360, window.innerWidth * 0.25));
      step(
        -Math.sign(current.delta) *
          Math.max(1, Math.round(Math.abs(current.delta) / spacing)),
      );
    }
    setShift(0);
  }
  return (
    <div
      ref={viewport}
      className="rack-carousel"
      role="region"
      aria-roledescription="carousel"
      aria-label="Clothing rack"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
          e.preventDefault();
          step(e.key === "ArrowLeft" ? -1 : 1);
        }
      }}
      onPointerDown={(e) => {
        if (!e.isPrimary || e.button !== 0) return;
        suppressClick.current = false;
        drag.current = {
          id: e.pointerId,
          x: e.clientX,
          delta: 0,
          moved: false,
        };
      }}
      onPointerMove={(e) => {
        const current = drag.current;
        if (!current || current.id !== e.pointerId) return;
        current.delta = e.clientX - current.x;
        if (Math.abs(current.delta) > 8) {
          current.moved = true;
          e.currentTarget.setPointerCapture(e.pointerId);
          const spacing =
            window.innerWidth <= 650
              ? 235
              : Math.max(250, Math.min(360, window.innerWidth * 0.25));
          const crossed = Math.trunc(current.delta / spacing);
          if (crossed) {
            step(-crossed);
            current.x += crossed * spacing;
            current.delta -= crossed * spacing;
          }
          setShift(current.delta);
        }
      }}
      onPointerUp={() => finish(false)}
      onPointerCancel={() => finish(true)}
      onLostPointerCapture={(e) => {
        // Touch starts with implicit capture on the image/button. Its loss when
        // capture transfers to this viewport must not cancel the swipe.
        if (e.target === e.currentTarget) finish(true);
      }}
      onClickCapture={(e) => {
        if (suppressClick.current) {
          e.preventDefault();
          e.stopPropagation();
          suppressClick.current = false;
        }
      }}
    >
      <div className="fitting-rail" aria-hidden="true" />
      <span className="rack-edition">VELL / AR GARMENT STUDIO</span>
      {products.map((product, index) => {
        const offset = relativeOffset(index, selected, products.length);
        if (Math.abs(offset) > 3) return null;
        const src =
          offset < 0
            ? product.leftImage || product.frontImage
            : offset > 0
              ? product.rightImage || product.frontImage
              : product.frontImage;
        return (
          <button
            key={product.id}
            className="rack-garment"
            data-selected={offset === 0}
            data-dragging={shift !== 0}
            aria-label={`Select ${product.name}`}
            aria-pressed={offset === 0}
            style={
              {
                "--offset": offset,
                "--shift": `${shift}px`,
                "--scale": Math.max(0.55, 1 - Math.abs(offset) * 0.16),
                "--angle": `${offset === 0 ? 0 : offset < 0 ? 32 : -32}deg`,
                zIndex: 5 - Math.abs(offset),
              } as CSSProperties
            }
            onClick={() => (offset === 0 ? onDetails() : onSelect(product.id))}
          >
            <ClothingHanger />
            <GarmentImage
              key={src}
              src={src}
              alt={product.name}
              eager={Math.abs(offset) <= 1}
            />
          </button>
        );
      })}
    </div>
  );
}
