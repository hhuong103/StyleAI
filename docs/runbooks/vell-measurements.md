# VELL measurements

Migration 0012 adds nullable `height_cm` and `weight_kg` to model presets. Model API responses expose both. Unknown illustrative measurements remain null and the profile displays “Chưa cập nhật”; source measurements have not been supplied.

Conversation preferences accept finite height 100–250 cm and weight 25–350 kg. Consult intake asks occasion, gender, age, height, then weight, one missing fact per turn. `consult_wardrobe` returns `clarification_required` with `next_question` until complete. Example arguments: `{"outfit_category":"sleep","model_presentation":"FEMALE","age_group":"28","height_cm":165,"weight_kg":60}`. The existing versioned command envelope and authentication still apply.

Measurements are collected as user-provided information. They do not certify garment sizing or fit. Outfit matching continues to use catalog category, gender and nearest available age.

At the user's request, migration 0013 fills missing measurements for all 28 fictional presets with stable varied profile values. These are illustrative specifications, not verified measurements from the images. Bootstrap supplies the same defaults for newly installed models and preserves manually supplied values. Profile labels are English: Height and Weight. Database verification found all 28 populated, with 21 distinct heights and 21 distinct weights.

Validation: migration applied, 73 voice/command tests passed, targeted Ruff passed, production Next build and TypeScript passed.

Migration 0014 replaces all male illustrative measurements using only the approved profiles: 180 cm/70–80 kg, 183/73–83, 185/75–85, 188/77–87, 190/79–89, 193/81–91, and 195/83–93. Height and weight always come from the same profile row. The deterministic bootstrap rule applies the same constraint to future male model installations.

Migration 0015 applies the equivalent rule to every female preset using only these profiles: 170 cm/49–53 kg, 173/52–55, 175/53–56, 178/54–58, 180/55–59, and 183/57–61. Height and weight always come from the same approved row. A database check constraint and the deterministic bootstrap rule enforce this for existing and future female models.
