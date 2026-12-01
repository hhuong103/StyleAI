from app.modules.vell.model_measurements import (
    FEMALE_MEASUREMENT_PROFILES,
    MALE_MEASUREMENT_PROFILES,
    illustrative_measurements,
)


def test_all_male_measurements_follow_one_approved_profile():
    generated = {
        illustrative_measurements(name, "MALE")
        for name in (
            "Alex",
            "Minh",
            "Marcus",
            "VELL Utility",
            "Kenji Sato",
            "Arjun Mehta",
            "Daichi Mori",
            "Enzo Cruz",
            "Wei Chen",
            "Jun Park",
        )
    }
    assert len(generated) > 1
    for height, weight in generated:
        profile = next(row for row in MALE_MEASUREMENT_PROFILES if row[0] == height)
        assert profile[1] <= weight <= profile[2]


def test_male_measurements_are_stable_for_the_same_model():
    assert illustrative_measurements("Alex", "MALE") == illustrative_measurements(
        "Alex", "MALE"
    )


def test_all_female_measurements_follow_one_approved_profile():
    generated = {
        illustrative_measurements(name, "FEMALE")
        for name in (
            "Han Seo-yeon",
            "Linh",
            "Amara",
            "Sofia",
            "Mai Pham",
            "Yuna Choi",
            "Aoi Tanaka",
            "Lia Santos",
            "Mali Arun",
            "Trang Le",
            "Jiwon Han",
            "Naomi Ito",
            "Isabel Flores",
            "Suda Prasert",
        )
    }
    assert len(generated) > 1
    for height, weight in generated:
        profile = next(row for row in FEMALE_MEASUREMENT_PROFILES if row[0] == height)
        assert profile[1] <= weight <= profile[2]


def test_female_measurements_are_stable_for_the_same_model():
    assert illustrative_measurements(
        "Han Seo-yeon", "FEMALE"
    ) == illustrative_measurements("Han Seo-yeon", "FEMALE")
