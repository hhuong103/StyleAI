"use client";
import "./stylist.css";
import { useI18n } from "@/components/locale-provider";
import { Suspense } from "react";
import { StylistScreen } from "@/components/stylist-screen";
export default function Page() {
  const { tr, label, money, productName, localeTag } = useI18n();
  return (
    <Suspense
      fallback={
        <div className="container page">{tr("\u0110ang t\u1EA3i\u2026")}</div>
      }
    >
      <StylistScreen />
    </Suspense>
  );
}
