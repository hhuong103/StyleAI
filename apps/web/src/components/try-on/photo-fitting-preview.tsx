"use client";

import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { RackProduct } from "@/lib/clothing-rack";

async function dataURL(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error("Không đọc được ảnh."));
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
      setError("Chọn ảnh JPEG, PNG hoặc WebP, tối đa 8MB.");
      return;
    }
    try {
      const image = await dataURL(file);
      if (alive.current && epoch === fileEpoch.current) {
        setPhoto(image);
        setResult(null);
      }
    } catch {
      setError("Không đọc được ảnh. Hãy chọn lại.");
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
      if (!response.ok) throw new Error("Không tải được ảnh trang phục.");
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
        setError(e instanceof Error ? e.message : "Không tạo được ảnh.");
    } finally {
      pending.current = false;
      if (alive.current) setBusy(false);
    }
  }
  return (
    <section
      className="ai-fitting photo-fitting"
      ref={panel}
      aria-label="Thử đồ bằng ảnh AI"
      aria-busy={busy}
    >
      <header className="ai-fitting-header">
        <div>
          <span className="ai-eyebrow">VELL / PHOTO TRY-ON</span>
          <h2>Nhìn thấy mình trong trang phục mới</h2>
          <p>
            Chụp hoặc tải ảnh rõ người, chọn đồ rồi tạo ảnh thử trên chính bạn.
          </p>
        </div>
        <button className="ai-secondary" onClick={onClose}>
          Đóng phòng thử
        </button>
      </header>
      {status.isPending ? (
        <p role="status">Đang kiểm tra dịch vụ…</p>
      ) : status.isError ? (
        <p role="alert">
          Không kiểm tra được dịch vụ.{" "}
          <button onClick={() => void status.refetch()}>Thử lại kết nối</button>
        </p>
      ) : !status.data?.configured ? (
        <div className="ai-notice" role="status">
          <strong>Chưa kết nối FASHN</strong>
          <p>
            Thêm FASHN_API_KEY trên máy chủ để tạo ảnh. Bạn có thể chuẩn bị ảnh
            và chọn đồ trước.
          </p>
          <button onClick={() => void status.refetch()}>
            Kiểm tra lại kết nối
          </button>
        </div>
      ) : null}
      <div className="photo-inputs">
        <div>
          <label className="ai-secondary">
            Tải ảnh của bạn
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              disabled={busy}
              onChange={(e) => void choose(e.target.files?.[0])}
            />
          </label>
          <label className="ai-secondary">
            Chụp ảnh bằng điện thoại
            <input
              type="file"
              accept="image/*"
              capture="user"
              disabled={busy}
              onChange={(e) => void choose(e.target.files?.[0])}
            />
          </label>
          <p>
            Đứng thẳng, đủ sáng, tay không che trang phục. Ảnh toàn thân cho
            quần hoặc váy. JPEG, PNG, WebP · tối đa 8MB.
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
              Xóa ảnh
            </button>
          )}
        </div>
        <figure>
          {product?.arAsset && <img src={product.arAsset} alt={product.name} />}
          <figcaption>
            Đang chọn: {product?.name ?? "Chưa chọn trang phục"}
          </figcaption>
        </figure>
      </div>
      <div className={`photo-results ${compare ? "" : "photo-result-only"}`}>
        <figure className="photo-original">
          <figcaption>Ảnh gốc</figcaption>
          {photo ? (
            <img src={result?.original ?? photo} alt="Ảnh gốc của bạn" />
          ) : (
            <div className="photo-empty">Ảnh của bạn sẽ xuất hiện ở đây</div>
          )}
        </figure>
        <figure>
          <figcaption>
            {result ? `Kết quả · ${result.garment}` : "Ảnh thử đồ AI"}
          </figcaption>
          {result ? (
            <img
              src={result.image}
              alt={`Bạn mặc ${result.garment} — ảnh AI`}
            />
          ) : (
            <div className="photo-empty" role="status">
              {busy
                ? "Đang tạo ảnh chất lượng cao… Có thể mất vài phút."
                : "Kết quả xuất hiện sau khi tạo ảnh"}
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
          Tôi có quyền sử dụng ảnh và đồng ý gửi ảnh người cùng trang phục tới
          FASHN khi bấm tạo. Mỗi lần tạo sử dụng tín dụng dịch vụ.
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
          {busy ? "Đang tạo ảnh…" : "Tạo ảnh thử đồ AI"}
        </button>
        {result && (
          <>
            <button
              className="ai-secondary"
              aria-pressed={compare}
              onClick={() => setCompare(!compare)}
            >
              So sánh trước / sau
            </button>
            <a
              className="ai-secondary"
              href={result.image}
              download="vell-try-on.png"
            >
              Tải ảnh kết quả
            </a>
          </>
        )}
        <a href="/login">Đăng nhập để tạo ảnh</a>
      </div>
      {error && (
        <p role="alert" className="ai-notice">
          {error}
        </p>
      )}
      <p className="ai-footnote">
        Try-On Max · Chất lượng cao · 2K · Mỗi lần thử một món. Ảnh AI có thể
        sai khác chi tiết và không xác nhận kích cỡ thực tế. Đóng trang không
        hủy tác vụ đã gửi tới dịch vụ.
      </p>
    </section>
  );
}
