import type { Metadata } from "next";
import { FittingRoom } from "@/components/try-on/fitting-room";
import "./try-on.css";

export const metadata: Metadata = { title: "The Fitting Room" };
export default function TryOnPage() {
  return <FittingRoom />;
}
