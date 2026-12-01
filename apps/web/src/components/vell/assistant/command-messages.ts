const receipts: Record<string, string> = {
  model_selected: "Model selected.",
  recommended: "Outfit recommendations updated.",
  submitted: "Try-on request submitted and awaiting processing.",
  already_running: "The try-on image is being processed.",
  outfit_revised:
    "The outfit item was replaced. No try-on image has been generated yet.",
  price_ready: "Catalog price retrieved.",
  link_ready: "Product link found.",
  saved: "Outfit saved.",
  price_unavailable: "No verified price is available for this outfit.",
  verified_link_unavailable: "No verified product link is available.",
  catalog_selection_required:
    "Select an outfit from the catalog to start a try-on.",
  no_verified_outfits: "No outfits with verified products were found.",
  clarification_required: "One more detail is needed to continue.",
  blocked: "The request could not be completed.",
};
export const commandMessage = (status: unknown, nextQuestion?: unknown) =>
  String(status) === "clarification_required" &&
  typeof nextQuestion === "string" &&
  nextQuestion.trim()
    ? nextQuestion.trim()
    : receipts[String(status)] || "Response received from VELL.";
export function jobMessage(status: string, review: string) {
  if (status === "SUCCEEDED")
    return review === "APPROVED"
      ? "The try-on image is complete and approved."
      : review === "REJECTED"
        ? "The try-on image did not pass review."
        : "The image is ready and awaiting review.";
  if (status === "FAILED") return "Image generation failed. Please try again.";
  if (status === "CANCELLED") return "The try-on job was cancelled.";
  if (status === "invalid_result")
    return "The result is invalid, so image generation cannot be confirmed.";
  return "The try-on image is still being processed.";
}
