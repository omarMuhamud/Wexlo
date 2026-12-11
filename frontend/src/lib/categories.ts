/** Category display colors — one loud accent stays lime; categories use the supporting palette. */
const TONES: Record<string, string> = {
  dining: "#ff8a5c",
  groceries: "#c6f135",
  rent: "#a78bfa",
  transport: "#2dd4bf",
  subscriptions: "#f5c518",
  shopping: "#f472b6",
  utilities: "#60d5f5",
  entertainment: "#fb7185",
  health: "#34d399",
  income: "#c6f135",
};
export function categoryTone(cat: string | null | undefined): string {
  return TONES[(cat ?? "").toLowerCase()] ?? "#8a94a6";
}
export function categoryLabel(cat: string | null | undefined): string {
  if (!cat) return "Uncategorized";
  return cat.charAt(0).toUpperCase() + cat.slice(1);
}
