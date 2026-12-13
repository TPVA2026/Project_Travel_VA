from app.services.ai.itinerary_generator import check_daily_dining


def make_plan(*days):
    return {
        "days": [
            {
                "dayNumber": i + 1,
                "activities": activities,
            }
            for i, activities in enumerate(days)
        ]
    }


def dining(place_id):
    return {"placeId": place_id, "type": "dining"}


def sightseeing(place_id):
    return {"placeId": place_id, "type": "sightseeing"}


def test_two_distinct_dining_places():
    plan = make_plan([dining("A"), dining("B")])
    assert check_daily_dining(plan) == []


def test_three_dining_places():
    plan = make_plan([dining("A"), dining("B"), dining("C")])
    assert check_daily_dining(plan) == []


def test_only_one_dining_place():
    plan = make_plan([dining("A")])
    assert len(check_daily_dining(plan)) == 1


def test_no_dining_places():
    plan = make_plan([sightseeing("A")])
    assert len(check_daily_dining(plan)) == 1


def test_duplicate_dining_place():
    plan = make_plan([dining("A"), dining("A")])
    assert len(check_daily_dining(plan)) == 1


def test_sightseeing_does_not_count():
    plan = make_plan([dining("A"), sightseeing("B")])
    assert len(check_daily_dining(plan)) == 1


def test_requirement_applies_to_every_day():
    plan = make_plan(
        [dining("A"), dining("B")],
        [dining("C")],
    )
    errors = check_daily_dining(plan)
    assert len(errors) == 1
    assert "Day 2" in errors[0]


def test_same_restaurants_on_different_days():
    plan = make_plan(
        [dining("A"), dining("B")],
        [dining("A"), dining("B")],
    )
    assert check_daily_dining(plan) == []


def test_three_meals_with_duplicate_on_same_day_rejected():
    plan = make_plan([dining("A"), dining("B"), dining("B")])
    errors = check_daily_dining(plan)
    assert len(errors) == 1
    assert "Day 1" in errors[0]
    assert "B" in errors[0]
