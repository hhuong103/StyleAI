import { test, expect } from "@playwright/test";
import { occasionCategory } from "../src/components/vell/assistant/occasion-intent";
import vocabulary from "../src/components/vell/assistant/occasion-vocabulary.json";
import examples from "../src/components/vell/assistant/occasion-examples.json";

for (const example of examples) {
  test(`Occasion paraphrase: ${example.text}`, () => {
    expect(occasionCategory(example.text)).toBe(example.category);
  });
}
for (const [category, groups] of Object.entries(vocabulary)) {
  for (const keyword of Object.values(groups).flat()) {
    test(`Occasion keyword: ${category} / ${keyword}`, () => {
      expect(
        occasionCategory(`Could you suggest an outfit for ${keyword}?`),
      ).toBe(category);
    });
  }
}
