"use client";

import { useEffect, useState } from "react";
import { useI18n } from "./locale-provider";

interface InstallEvent extends Event {
  prompt(): Promise<void>;
}

export function InstallApp() {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const [offer, setOffer] = useState<InstallEvent | null>(null);
  const [installed, setInstalled] = useState(false);
  const [help, setHelp] = useState(false);

  useEffect(() => {
    setInstalled(window.matchMedia("(display-mode: standalone)").matches);
    const onOffer = (event: Event) => {
      event.preventDefault();
      setOffer(event as InstallEvent);
    };
    const onInstalled = () => {
      setInstalled(true);
      setOffer(null);
    };
    window.addEventListener("beforeinstallprompt", onOffer);
    window.addEventListener("appinstalled", onInstalled);
    return () => {
      window.removeEventListener("beforeinstallprompt", onOffer);
      window.removeEventListener("appinstalled", onInstalled);
    };
  }, []);

  async function install() {
    if (!offer) {
      setHelp(!help);
      return;
    }
    setOffer(null);
    setHelp(false);
    try {
      await offer.prompt();
    } catch {
      setHelp(true);
    }
  }

  if (installed) return null;
  return (
    <div>
      <button type="button" className="btn" onClick={install}>
        {vi ? "Cài ứng dụng" : "Install app"}
      </button>
      {help && (
        <p role="status">
          {vi
            ? "Trong Chrome hoặc Edge, mở menu trình duyệt và chọn cài đặt trang này dưới dạng ứng dụng. Trên Safari cho macOS, chọn Tệp → Thêm vào Dock."
            : "In Chrome or Edge, open the browser menu and choose to install this page as an app. In Safari for macOS, choose File → Add to Dock."}
        </p>
      )}
    </div>
  );
}
