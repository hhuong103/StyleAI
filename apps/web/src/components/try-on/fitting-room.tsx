"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Camera,
  Download,
  RotateCcw,
  X,
} from "lucide-react";

const garments = [
  {
    id: "orange-shell",
    name: "The Rain Shell",
    material: "Technical outerwear",
    color: "Burnt orange",
  },
  {
    id: "navy-puffer",
    name: "The Alpine Puffer",
    material: "Quilted outerwear",
    color: "Midnight navy",
  },
  {
    id: "green-hoodie",
    name: "The Everyday Hoodie",
    material: "Cotton fleece",
    color: "Forest green",
  },
];

export function FittingRoom() {
  const [selected, setSelected] = useState(1);
  const [camera, setCamera] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [info, setInfo] = useState(false);
  const [scale, setScale] = useState(65);
  const [position, setPosition] = useState({ x: 50, y: 53 });
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const requestId = useRef(0);
  const garment = garments[selected];
  const image = `/images/try-on/${garment.id}.png`;
  const stop = () => {
    requestId.current++;
    stream.current?.getTracks().forEach((track) => track.stop());
    stream.current = null;
    setCamera(false);
    setPending(false);
  };
  useEffect(
    () => () => {
      requestId.current++;
      stream.current?.getTracks().forEach((track) => track.stop());
    },
    [],
  );
  useEffect(() => {
    if (camera && video.current) video.current.srcObject = stream.current;
  }, [camera]);
  async function start() {
    const id = ++requestId.current;
    setPending(true);
    setError("");
    try {
      if (!navigator.mediaDevices?.getUserMedia)
        throw new Error(
          "Camera requires HTTPS or localhost and a supported browser.",
        );
      const media = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user" },
        audio: false,
      });
      if (id !== requestId.current) {
        media.getTracks().forEach((track) => track.stop());
        return;
      }
      stream.current = media;
      setCamera(true);
    } catch (e) {
      if (id === requestId.current)
        setError(
          e instanceof DOMException && e.name === "NotAllowedError"
            ? "Camera access was denied. Allow camera access in your browser and try again."
            : "Camera could not start. Check HTTPS, camera permissions and whether another app is using it.",
        );
    } finally {
      if (id === requestId.current) setPending(false);
    }
  }
  return (
    <section className="fitting-room" aria-label="The Fitting Room">
      <header className="fitting-header">
        <Link href="/" className="fitting-back">
          <ArrowLeft size={17} /> Back to store
        </Link>
        <span className="fitting-wordmark">
          THE FITTING ROOM<span>A new perspective on your wardrobe</span>
        </span>
        <button onClick={() => setInfo(!info)} aria-expanded={info}>
          About the studio
        </button>
      </header>
      {info && (
        <aside className="fitting-info">
          <button aria-label="Close information" onClick={() => setInfo(false)}>
            <X size={18} />
          </button>
          <strong>Your personal fitting space</strong>
          <p>
            Explore three AI-created garment assets. Camera mode provides a
            manual 2D overlay: drag and resize the garment to align it. It does
            not estimate fit or automatically track your body. Your camera stays
            in your browser.
          </p>
          <p>Illustrative garments, not products offered for sale.</p>
        </aside>
      )}
      {camera ? (
        <div className="fitting-camera">
          <video
            ref={video}
            autoPlay
            playsInline
            muted
            aria-label="Live camera preview"
          />
          <img
            className="fitting-overlay"
            src={image}
            alt={garment.name}
            draggable={false}
            style={{
              height: `${scale}%`,
              left: `${position.x}%`,
              top: `${position.y}%`,
            }}
            onPointerDown={(e) =>
              e.currentTarget.setPointerCapture(e.pointerId)
            }
            onPointerMove={(e) => {
              if (!e.currentTarget.hasPointerCapture(e.pointerId)) return;
              const box =
                e.currentTarget.parentElement!.getBoundingClientRect();
              setPosition({
                x: Math.max(
                  5,
                  Math.min(95, ((e.clientX - box.left) / box.width) * 100),
                ),
                y: Math.max(
                  5,
                  Math.min(95, ((e.clientY - box.top) / box.height) * 100),
                ),
              });
            }}
          />
          <span className="fitting-camera-label">
            Live camera · Manual alignment
          </span>
          <button className="fitting-close" onClick={stop}>
            <X size={18} /> Close camera
          </button>
          <div className="fitting-adjust">
            <label>
              Size{" "}
              <input
                aria-label="Garment size"
                type="range"
                min="25"
                max="110"
                value={scale}
                onChange={(e) => setScale(Number(e.target.value))}
              />
            </label>
            <button
              aria-label="Reset alignment"
              onClick={() => {
                setScale(65);
                setPosition({ x: 50, y: 53 });
              }}
            >
              <RotateCcw size={18} />
            </button>
            <span>Drag the garment to position it</span>
          </div>
        </div>
      ) : (
        <div className="fitting-display">
          <div className="fitting-rail" aria-hidden="true" />
          <p className="fitting-edition">STUDIO COLLECTION / 01</p>
          <div className="fitting-garments">
            {garments.map((item, index) => (
              <button
                key={item.id}
                className={`fitting-garment ${selected === index ? "is-selected" : ""}`}
                style={{ order: (index - selected + 4) % 3 }}
                aria-label={`Select ${item.name}`}
                aria-pressed={selected === index}
                onClick={() => setSelected(index)}
              >
                <span className="fitting-hook" aria-hidden="true" />
                <img
                  src={`/images/try-on/${item.id}.png`}
                  alt={item.name}
                  draggable={false}
                />
              </button>
            ))}
          </div>
        </div>
      )}
      <div className="fitting-details" aria-live="polite">
        <span>
          {garment.material} / {garment.color}
        </span>
        <h1>{garment.name}</h1>
        <p>Explore the details. Make it your own.</p>
      </div>
      {error && (
        <p className="fitting-error" role="alert">
          {error}
        </p>
      )}
      <footer className="fitting-dock">
        <button
          aria-label="Previous garment"
          onClick={() =>
            setSelected((selected + garments.length - 1) % garments.length)
          }
        >
          <ArrowLeft size={19} />
        </button>
        <span className="fitting-count">
          0{selected + 1} <span>/ 03</span>
        </span>
        <button
          aria-label="Next garment"
          onClick={() => setSelected((selected + 1) % garments.length)}
        >
          <ArrowRight size={19} />
        </button>
        <span className="fitting-divider" />
        <button
          className="fitting-primary"
          disabled={pending}
          onClick={camera || pending ? stop : start}
        >
          <Camera size={18} />
          {pending ? "Opening camera…" : camera ? "Stop camera" : "Try it on"}
        </button>
        <a
          href={image}
          download={`${garment.id}.png`}
          aria-label="Download transparent garment"
        >
          <Download size={19} />
        </a>
      </footer>
      <span className="fitting-footnote">2D GARMENT STUDIO</span>
    </section>
  );
}
