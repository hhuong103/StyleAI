"""Stable fictional profile measurements, not measurements inferred from images."""

import hashlib

MALE_MEASUREMENT_PROFILES = (
    (180, 70, 80),
    (183, 73, 83),
    (185, 75, 85),
    (188, 77, 87),
    (190, 79, 89),
    (193, 81, 91),
    (195, 83, 93),
)

FEMALE_MEASUREMENT_PROFILES = (
    (170, 49, 53),
    (173, 52, 55),
    (175, 53, 56),
    (178, 54, 58),
    (180, 55, 59),
    (183, 57, 61),
)


def illustrative_measurements(name: str, presentation: str) -> tuple[int, int]:
    seed = int.from_bytes(hashlib.sha256(name.encode("utf8")).digest()[:4], "big")
    if presentation == "MALE":
        height, minimum_weight, maximum_weight = MALE_MEASUREMENT_PROFILES[
            seed % len(MALE_MEASUREMENT_PROFILES)
        ]
        weight = minimum_weight + (seed // len(MALE_MEASUREMENT_PROFILES)) % (
            maximum_weight - minimum_weight + 1
        )
        return height, weight
    if presentation == "FEMALE":
        height, minimum_weight, maximum_weight = FEMALE_MEASUREMENT_PROFILES[
            seed % len(FEMALE_MEASUREMENT_PROFILES)
        ]
        weight = minimum_weight + (seed // len(FEMALE_MEASUREMENT_PROFILES)) % (
            maximum_weight - minimum_weight + 1
        )
        return height, weight
    return 162 + seed % 24, 55 + (seed // 24) % 28
