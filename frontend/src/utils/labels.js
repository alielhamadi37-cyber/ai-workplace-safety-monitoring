const LABELS = {
  NO_HELMET: "No hard hat",
  NO_VEST: "No vest",
  PENDING_REVIEW: "Pending review",
  CONFIRMED_VIOLATION: "Confirmed",
  DISMISSED: "Dismissed",
  INCONCLUSIVE: "Inconclusive",
  SUSPECTED_VIOLATION: "Suspected",
};

/** Turns API enums such as "PENDING_REVIEW" into short human labels. */
export function humanize(value) {
  if (value == null || value === "") return "—";
  const text = String(value);
  if (LABELS[text]) return LABELS[text];
  if (!/^[A-Z0-9_]+$/.test(text)) return text;
  const words = text.toLowerCase().replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}
