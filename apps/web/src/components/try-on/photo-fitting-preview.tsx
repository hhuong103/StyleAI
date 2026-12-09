"use client";

import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { RackProduct } from "@/lib/clothing-rack";

async function dataURL(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error("Unable to read the image."));
    reader.readAsDataURL(blob);
  });
}

export function PhotoFittingPreview({
  product,
  onClose,
}: {
  product?: RackProduct;
  onClose: () => void;
}) {
  const [photo, setPhoto] = useState("");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<{
    image: string;
    original: string;
    garment: string;
  } | null>(null);
  const [compare, setCompare] = useState(true);
  const alive = useRef(true);
  const pending = useRef(false);
  const fileEpoch = useRef(0);
  const panel = useRef<HTMLElement>(null);
  const status = useQuery({
    queryKey: ["photo-try-on-status"],
    queryFn: ({ signal }) =>
      api<{ configured: boolean }>("/stylist/photo-try-on/status", {
        signal,
      }).then((r) => r.data),
    retry: false,
  });
  useEffect(() => {
    alive.current = true;
    panel.current?.scrollIntoView({ block: "start" });
    return () => {
      alive.current = false;
      fileEpoch.current++;
    };
  }, []);
  async function choose(file?: File) {
    const epoch = ++fileEpoch.current;
    setError("");
    if (!file) return;
    if (
      !["image/jpeg", "image/png", "image/webp"].includes(file.type) ||
      file.size > 8_000_000
    ) {
      setError("Choose a JPEG, PNG, or WebP image up to 8MB.");
      return;
    }
    try {
      const image = await dataURL(file);
      if (alive.current && epoch === fileEpoch.current) {
        setPhoto(image);
        setResult(null);
      }
    } catch {
      setError("Unable to read the image. Please select it again.");
    }
  }
  async function generate() {
    if (
      pending.current ||
      !photo ||
      !product?.arAsset ||
      !consent ||
      !status.data?.configured
    )
      return;
    pending.current = true;
    setBusy(true);
    setError("");
    const original = photo,
      garment = product.name;
    try {
      const response = await fetch(product.arAsset);
      if (!response.ok) throw new Error("Unable to load the garment image.");
      const reference = await dataURL(await response.blob());
      if (!alive.current) return;
      const { data } = await api<{ image: string }>(
        "/stylist/photo-try-on",
        {
          method: "POST",
          body: JSON.stringify({
            person: original,
            garment: reference,
            consent: true,
          }),
          signal: AbortSignal.timeout(230_000),
        },
        false,
      );
      if (alive.current) setResult({ image: data.image, original, garment });
    } catch (e) {
      if (alive.current)
        setError(
          e instanceof Error &&
            !/[\u0102-\u01b0\u1ea0-\u1ef9Đđ]/u.test(e.message)
            ? e.message
            : "Unable to generate the image. Please check the service and try again.",
        );
    } finally {
      pending.current = false;
      if (alive.current) setBusy(false);
    }
  }
  return (
    <section
      className="ai-fitting photo-fitting"
      ref={panel}
      aria-label="AI photo try-on"
      aria-busy={busy}
    >
      <header className="ai-fitting-header">
        <div>
          <span className="ai-eyebrow">VELL / PHOTO TRY-ON</span>
          <h2>See yourself in a new outfit</h2>
          <p>
            Take or upload a clear photo of yourself, choose a garment, and
            generate an image of yourself wearing it.
          </p>
        </div>
        <button className="ai-secondary" onClick={onClose}>
          Close fitting room
        </button>
      </header>
      {status.isPending ? (
        <p role="status">Checking service availability…</p>
      ) : status.isError ? (
        <p role="alert">
          Unable to check service availability.{" "}
          <button onClick={() => void status.refetch()}>
            Retry connection
          </button>
        </p>
      ) : !status.data?.configured ? (
        <div className="ai-notice" role="status">
          <strong>FASHN is not connected yet</strong>
          <p>
            Add FASHN_API_KEY on the server to generate images. You can prepare
            your photo and choose a garment in the meantime.
          </p>
          <button onClick={() => void status.refetch()}>
            Check connection again
          </button>
        </div>
      ) : null}
      <div className="photo-inputs">
        <div>
          <label className="ai-secondary">
            Upload your photo
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              disabled={busy}
              onChange={(e) => void choose(e.target.files?.[0])}
            />
          </label>
          <label className="ai-secondary">
            Take a photo with your phone
            <input
              type="file"
              accept="image/*"
              capture="user"
              disabled={busy}
              onChange={(e) => void choose(e.target.files?.[0])}
            />
          </label>
          <p>
            Stand upright in good lighting with your arms away from your
            clothing. Use a full-body photo for pants, skirts, or dresses. JPEG,
            PNG, WebP · up to 8MB.
          </p>
          {photo && (
            <button
              className="ai-secondary"
              disabled={busy}
              onClick={() => {
                fileEpoch.current++;
                setPhoto("");
                setResult(null);
              }}
            >
              Remove photo
            </button>
          )}
        </div>
        <figure>
          {product?.arAsset && <img src={product.arAsset} alt={product.name} />}
          <figcaption>
            Selected: {product?.name ?? "No garment selected"}
          </figcaption>
        </figure>
      </div>
      <div className={`photo-results ${compare ? "" : "photo-result-only"}`}>
        <figure className="photo-original">
          <figcaption>Original photo</figcaption>
          {photo ? (
            <img src={result?.original ?? photo} alt="Your original photo" />
          ) : (
            <div className="photo-empty">Your photo will appear here</div>
          )}
        </figure>
        <figure>
          <figcaption>
            {result ? `Result · ${result.garment}` : "AI try-on image"}
          </figcaption>
          {result ? (
            <img
              src={result.image}
              alt={`You wearing ${result.garment} — AI-generated image`}
            />
          ) : (
            <div className="photo-empty" role="status">
              {busy
                ? "Generating a high-quality image… This may take a few minutes."
                : "Your result will appear after the image is generated"}
            </div>
          )}
        </figure>
      </div>
      <label className="ai-consent">
        <input
          type="checkbox"
          checked={consent}
          disabled={busy}
          onChange={(e) => setConsent(e.target.checked)}
        />
        <span>
          I have permission to use this photo and agree to send the person and
          garment images to FASHN when I click generate. Each generation uses
          service credits.
        </span>
      </label>
      <div className="ai-actions">
        <button
          className="ai-primary"
          disabled={
            busy ||
            !photo ||
            !product?.arAsset ||
            !consent ||
            !status.data?.configured
          }
          onClick={() => void generate()}
        >
          {busy ? "Generating image…" : "Generate AI try-on image"}
        </button>
        {result && (
          <>
            <button
              className="ai-secondary"
              aria-pressed={compare}
              onClick={() => setCompare(!compare)}
            >
              Compare before / after
            </button>
            <a
              className="ai-secondary"
              href={result.image}
              download="vell-try-on.png"
            >
              Download result image
            </a>
          </>
        )}
        <a href="/login">Sign in to generate images</a>
      </div>
      {error && (
        <p role="alert" className="ai-notice">
          {error}
        </p>
      )}
      <p className="ai-footnote">
        Try-On Max · High quality · 2K · One garment per try-on. AI images may
        have inaccurate details and do not confirm the actual fit. Closing the
        page does not cancel requests already sent to the service.
      </p>
    </section>
  );
}
