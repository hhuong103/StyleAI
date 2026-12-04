import { NextResponse } from "next/server";
export const dynamic = "force-dynamic";
export function GET() {
  // Camera Kit web API token is intentionally browser-visible. Restrict its
  // allowed origins in Snap; never put a Snap private API key here.
  const apiToken = process.env.SNAP_CAMERA_KIT_WEB_TOKEN?.trim() || "";
  const lensId = process.env.SNAP_TRYON_LENS_ID?.trim() || "";
  const groupId = process.env.SNAP_LENS_GROUP_ID?.trim() || "";
  const configured = !!(apiToken && lensId && groupId);
  return NextResponse.json(
    { configured, ...(configured ? { apiToken, lensId, groupId } : {}) },
    { headers: { "Cache-Control": "no-store" } },
  );
}
