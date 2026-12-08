import type { Metadata } from "next";
import { VirtualStore } from "./virtual-store";
import "./try-on.css";

export const metadata: Metadata = { title: "The Fitting Room" };
export default function TryOnPage() {
  return <VirtualStore />;
}
