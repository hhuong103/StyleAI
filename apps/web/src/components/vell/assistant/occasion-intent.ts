import vocabulary from "./occasion-vocabulary.json";

export type OccasionCategory = keyof typeof vocabulary;

const patterns = Object.entries(vocabulary).flatMap(([category, groups]) =>
  Object.entries(groups).flatMap(([kind, terms]) =>
    terms.map((term) => ({
      category: category as OccasionCategory,
      kind,
      pattern: new RegExp(
        `\\b${term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}s?\\b`,
        "g",
      ),
    })),
  ),
);
const negation =
  /\b(?:not|no|never|avoid|except|without|don't want|do not want|instead of|rather than)\s+(?:(?:a|an|the|any|something|for|to|wear|really|too)\s+){0,3}$/;

export function occasionCategory(transcript: string): OccasionCategory | null {
  const text = transcript
    .toLowerCase()
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .replace(/’/g, "'")
    .replace(/[-–—]/g, " ")
    .replace(/\s+/g, " ");
  let categories = new Set<OccasionCategory>();
  const events = new Set<OccasionCategory>();
  let mentioned = false;
  for (const clause of text.split(
    /[,;.!?]|\b(?:but|instead(?! of)|rather(?! than))\b/,
  )) {
    const matches = patterns.flatMap(({ category, kind, pattern }) =>
      [...clause.matchAll(pattern)].map((match) => ({
        start: match.index,
        end: match.index + match[0].length,
        category,
        kind,
      })),
    );
    for (const match of matches) {
      if (
        matches.some(
          (other) =>
            other.start <= match.start &&
            other.end >= match.end &&
            other.end - other.start > match.end - match.start,
        )
      )
        continue;
      mentioned = true;
      if (negation.test(clause.slice(0, match.start))) continue;
      categories.add(match.category);
      if (match.kind === "occasions") events.add(match.category);
    }
  }
  if (events.size === 1 && !/\b(?:or|either)\b/.test(text)) categories = events;
  return categories.size === 1 ? [...categories][0] : mentioned ? "all" : null;
}
