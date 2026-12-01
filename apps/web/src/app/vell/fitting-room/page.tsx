import { redirect } from "next/navigation";

export const metadata = { title: "Fitting room — VELL" };

export default function FittingRoomPage() {
  redirect("/try-on");
}
