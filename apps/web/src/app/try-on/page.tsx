import type { Metadata } from "next";
import { VirtualStore } from "./virtual-store";
import "./try-on.css";

export const metadata: Metadata = { title: "The Fitting Room" };
export default async function TryOnPage({
  searchParams,
}: {
  searchParams: Promise<{ view?: string | string[] }>;
}) {
  const { view } = await searchParams;
  return <VirtualStore initialStudio={view === "studio"} />;
}
