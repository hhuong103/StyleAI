"use client";

import { useEffect, useRef, useState } from "react";
import type { RackProduct } from "@/lib/clothing-rack";

const DEMO = "https://huggingface.co/spaces/fashn-ai/fashn-vton-1.5";
const EMBED = "https://fashn-ai-fashn-vton-1-5.hf.space";

async function readPhoto(file: File): Promise<string> {
  if (
    !["image/png", "image/jpeg", "image/webp"].includes(file.type) ||
    file.size > 8_000_000
  )
    throw new Error("Choose a JPEG, PNG, or WebP image up to 8MB.");
  const bitmap = await createImageBitmap(file);
  bitmap.close();
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error("Unable to read the image."));
    reader.readAsDataURL(file);
  });
}

export function FreeFittingPreview({
  product,
  onClose,
}: {
  product?: RackProduct;
  onClose: () => void;
}) {
  const [opened, setOpened] = useState(false);
  const [person, setPerson] = useState("");
  const [result, setResult] = useState<{ image: string; name: string } | null>(
    null,
  );
  const [compare, setCompare] = useState(true);
  const [error, setError] = useState("");
  const [resultName, setResultName] = useState(
    product?.name ?? "Garment in the demo",
  );
  const epoch = useRef({ person: 0, result: 0 });
  const panel = useRef<HTMLElement>(null);
  useEffect(() => {
    panel.current?.scrollIntoView({ block: "start" });
    return () => {
      epoch.current.person++;
      epoch.current.result++;
    };
  }, []);
  async function upload(file: File | undefined, kind: "person" | "result") {
    if (!file) return;
    const current = ++epoch.current[kind];
    setError("");
    try {
      const image = await readPhoto(file);
      if (current !== epoch.current[kind]) return;
      if (kind === "person") {
        setPerson(image);
        setResult(null);
      } else setResult({ image, name: resultName });
    } catch (e) {
      if (current === epoch.current[kind])
        setError(e instanceof Error ? e.message : "Unable to read the image.");
    }
  }
  const category =
    product?.metadata?.slot === "bottom"
      ? "bottoms"
      : product?.metadata?.slot === "dress"
        ? "one-pieces"
        : "tops";
  return (
    <section ref={panel} className="ai-fitting" aria-label="Free AI try-on">
      <header className="ai-fitting-header">
        <div>
          <span className="ai-eyebrow">VELL / COMMUNITY DEMO</span>
          <h2>AI try-on with a cloud GPU</h2>
          <p>
            This preview uses the FASHN VTON v1.5 demo. No local GPU or
            commercial API key is needed.
          </p>
        </div>
        <button className="ai-secondary" onClick={onClose}>
          Close fitting room
        </button>
      </header>
      <div className="ai-notice">
        <strong>Public demo · Usage limits apply</strong>
        <p>
          You may need to sign in to Hugging Face, join a queue, or wait for
          your GPU quota to reset. If prompted to upgrade to a paid plan, you
          can wait instead. Photos are only sent to the demo when you upload
          them there yourself.
        </p>
      </div>
      <ol className="free-steps">
        <li>
          <strong>Prepare your photo and garment</strong>
          <p>
            Choose a clear, well-lit photo of yourself with your arms away from
            the clothing area. Download the garment image below to your device.
          </p>
          <div className="ai-actions">
            {product?.arAsset && (
              <a
                className="ai-secondary"
                href={product.arAsset}
                download={`${product.id}.png`}
              >
                Download the selected garment image
              </a>
            )}
            <label className="ai-secondary">
              Choose an original photo to compare
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={(e) => void upload(e.target.files?.[0], "person")}
              />
            </label>
          </div>
          <p>
            Selected: <strong>{product?.name ?? "No garment selected"}</strong>{" "}
            · Category: <code>{category}</code> · Photo Type:{" "}
            <code>flat-lay</code>
          </p>
        </li>
        <li>
          <strong>Generate an image in the FASHN demo</strong>
          <p>
            Upload your photo to Person Image and the garment image to Garment
            Image. Set Category and Photo Type as shown above, then click Try
            On. When finished, download the Try-On Result to your device.
          </p>
          <div className="ai-actions">
            <button
              className="ai-primary"
              onClick={() => {
                setOpened(true);
                setResultName(product?.name ?? "Garment in the demo");
              }}
            >
              Open the demo on this page
            </button>
            <a
              className="ai-secondary"
              href={DEMO}
              target="_blank"
              rel="noopener noreferrer"
            >
              Open the demo in a new tab
            </a>
          </div>
          <p>
            This is an external app. Your photos and selections in Vell are not
            automatically transferred to the demo.
          </p>
        </li>
        <li>
          <strong>Bring the result into the fitting room</strong>
          <p>
            Choose the result image you just downloaded to compare it in Vell.
            Update the name if you tried a different garment in the demo.
          </p>
          <label>
            Garment name in the result
            <input
              className="free-result-name"
              value={resultName}
              onChange={(e) => setResultName(e.target.value)}
            />
          </label>
          <label className="ai-secondary free-import">
            Import the result image from the demo
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={(e) => void upload(e.target.files?.[0], "result")}
            />
          </label>
        </li>
      </ol>
      {opened && (
        <div className="free-demo">
          <div className="ai-actions">
            <strong>FASHN VTON v1.5 / Hugging Face</strong>
            <button className="ai-secondary" onClick={() => setOpened(false)}>
              Close the embedded demo
            </button>
          </div>
          <p>
            If the frame below does not load or asks you to sign in, use “Open
            the demo in a new tab”.
          </p>
          <iframe
            title="FASHN AI try-on demo"
            src={EMBED}
            loading="lazy"
            referrerPolicy="no-referrer"
          />
        </div>
      )}
      {error && (
        <p className="ai-notice" role="alert">
          {error}
        </p>
      )}
      {(person || result) && (
        <>
          <div
            className={`photo-results ${compare ? "" : "photo-result-only"}`}
          >
            <figure className="photo-original">
              <figcaption>Original photo</figcaption>
              {person ? (
                <img src={person} alt="Your original photo" />
              ) : (
                <div className="photo-empty">
                  Choose an original photo to compare
                </div>
              )}
            </figure>
            <figure>
              <figcaption>
                {result
                  ? `Result imported from the demo · ${result.name}`
                  : "No result imported yet"}
              </figcaption>
              {result ? (
                <img
                  src={result.image}
                  alt="Try-on image imported from the demo"
                />
              ) : (
                <div className="photo-empty">
                  Generate an image in the demo, then import the result in step
                  3
                </div>
              )}
            </figure>
          </div>
          <div className="ai-actions">
            {result && (
              <button
                className="ai-secondary"
                aria-pressed={compare}
                onClick={() => setCompare(!compare)}
              >
                Compare before / after
              </button>
            )}
            <button
              className="ai-secondary"
              onClick={() => {
                epoch.current.person++;
                epoch.current.result++;
                setPerson("");
                setResult(null);
              }}
            >
              Clear photos from the fitting room
            </button>
          </div>
        </>
      )}
      <p className="ai-footnote">
        Comparison photos are only kept for this page session and are not saved
        to your Vell account. Clearing photos here does not delete photos sent
        to Hugging Face. AI results may have inaccurate details and do not
        confirm the actual fit.
      </p>
    </section>
  );
}
