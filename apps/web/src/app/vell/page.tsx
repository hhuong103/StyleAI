import type { Metadata } from "next";
import { VellStudio } from "@/components/vell-studio";
import "./vell.css";
import "./studio-layout.css";

export const metadata: Metadata = {
  title: "VELL — AI Fashion Studio",
  description:
    "Explore outfits for every occasion and try on verified catalog products with AI.",
};

export default function VellPage() {
  return <VellStudio />;
}
