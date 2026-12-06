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
    throw new Error("Chọn ảnh JPEG, PNG hoặc WebP, tối đa 8MB.");
  const bitmap = await createImageBitmap(file);
  bitmap.close();
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error("Không đọc được ảnh."));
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
    product?.name ?? "Trang phục trong demo",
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
        setError(e instanceof Error ? e.message : "Không đọc được ảnh.");
    }
  }
  const category =
    product?.metadata?.slot === "bottom"
      ? "bottoms"
      : product?.metadata?.slot === "dress"
        ? "one-pieces"
        : "tops";
  return (
    <section ref={panel} className="ai-fitting" aria-label="Thử đồ AI miễn phí">
      <header className="ai-fitting-header">
        <div>
          <span className="ai-eyebrow">VELL / COMMUNITY DEMO</span>
          <h2>Thử đồ AI bằng GPU đám mây</h2>
          <p>
            Bản thử nghiệm dùng demo FASHN VTON v1.5. Không cần GPU trên máy
            hoặc API key thương mại.
          </p>
        </div>
        <button className="ai-secondary" onClick={onClose}>
          Đóng phòng thử
        </button>
      </header>
      <div className="ai-notice">
        <strong>Demo công cộng · Có giới hạn sử dụng</strong>
        <p>
          Có thể cần đăng nhập Hugging Face, xếp hàng hoặc chờ cấp lại hạn mức
          GPU. Nếu có yêu cầu nâng cấp trả phí, bạn có thể chờ thay vì nâng cấp.
          Ảnh chỉ gửi tới demo khi bạn tự tải lên trong demo.
        </p>
      </div>
      <ol className="free-steps">
        <li>
          <strong>Chuẩn bị ảnh và trang phục</strong>
          <p>
            Chọn ảnh rõ người, đủ sáng, tay không che vùng mặc đồ. Tải trang
            phục bên dưới về máy.
          </p>
          <div className="ai-actions">
            {product?.arAsset && (
              <a
                className="ai-secondary"
                href={product.arAsset}
                download={`${product.id}.png`}
              >
                Tải ảnh trang phục đã chọn
              </a>
            )}
            <label className="ai-secondary">
              Chọn ảnh gốc để so sánh
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={(e) => void upload(e.target.files?.[0], "person")}
              />
            </label>
          </div>
          <p>
            Đang chọn: <strong>{product?.name ?? "Chưa chọn đồ"}</strong> ·
            Category: <code>{category}</code> · Photo Type:{" "}
            <code>flat-lay</code>
          </p>
        </li>
        <li>
          <strong>Tạo ảnh trên demo FASHN</strong>
          <p>
            Tải ảnh bạn vào Person Image, ảnh trang phục vào Garment Image. Chọn
            Category và Photo Type như trên, rồi bấm Try On. Khi hoàn tất, tải
            Try-On Result về máy.
          </p>
          <div className="ai-actions">
            <button
              className="ai-primary"
              onClick={() => {
                setOpened(true);
                setResultName(product?.name ?? "Trang phục trong demo");
              }}
            >
              Mở demo trong trang
            </button>
            <a
              className="ai-secondary"
              href={DEMO}
              target="_blank"
              rel="noopener noreferrer"
            >
              Mở demo ở tab mới
            </a>
          </div>
          <p>
            Đây là ứng dụng bên ngoài. Ảnh và lựa chọn trong Vell không tự
            chuyển sang demo.
          </p>
        </li>
        <li>
          <strong>Đưa kết quả về phòng thử</strong>
          <p>
            Chọn ảnh kết quả vừa tải để so sánh trên Vell. Đổi tên nếu bạn đã
            thử mẫu khác trong demo.
          </p>
          <label>
            Tên trang phục trong kết quả
            <input
              className="free-result-name"
              value={resultName}
              onChange={(e) => setResultName(e.target.value)}
            />
          </label>
          <label className="ai-secondary free-import">
            Nhập ảnh kết quả từ demo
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
              Đóng demo nhúng
            </button>
          </div>
          <p>
            Nếu khung bên dưới không tải hoặc yêu cầu đăng nhập, hãy dùng “Mở
            demo ở tab mới”.
          </p>
          <iframe
            title="Demo FASHN thử đồ AI"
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
              <figcaption>Ảnh gốc</figcaption>
              {person ? (
                <img src={person} alt="Ảnh gốc của bạn" />
              ) : (
                <div className="photo-empty">Chọn ảnh gốc để so sánh</div>
              )}
            </figure>
            <figure>
              <figcaption>
                {result
                  ? `Kết quả nhập từ demo · ${result.name}`
                  : "Chưa nhập kết quả"}
              </figcaption>
              {result ? (
                <img src={result.image} alt="Ảnh thử đồ nhập từ demo" />
              ) : (
                <div className="photo-empty">
                  Tạo ảnh trong demo rồi nhập kết quả tại bước 3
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
                So sánh trước / sau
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
              Xóa ảnh trong phòng thử
            </button>
          </div>
        </>
      )}
      <p className="ai-footnote">
        Ảnh so sánh chỉ nằm trong phiên trang này, không lưu vào tài khoản Vell.
        Xóa ảnh tại đây không xóa ảnh đã gửi tới Hugging Face. Kết quả AI có thể
        sai chi tiết và không xác nhận kích cỡ thực tế.
      </p>
    </section>
  );
}
