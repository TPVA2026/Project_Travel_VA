import pytest

from app.services.ai.local_repair import can_shift_meal


@pytest.mark.parametrize(
    "start,end,new_start,new_end",
    [
        (420, 450, 435, 465),
        (675, 735, 690, 750),
        (720, 780, 750, 810),
        (1080, 1140, 1110, 1170),
        (720, 780, 780, 840),
    ],
)
def test_valid_meal_shift(
    start, end, new_start, new_end
):
    assert can_shift_meal(
        start, end, new_start, new_end
    )


@pytest.mark.parametrize(
    "start,end,new_start,new_end",
    [
        (420, 480, 510, 570),
        (720, 780, 810, 870),
        (720, 780, 1080, 1140),
        (1080, 1140, 1200, 1260),
        (600, 630, 615, 645),
    ],
)
def test_invalid_meal_shift(
    start, end, new_start, new_end
):
    assert not can_shift_meal(
        start, end, new_start, new_end
    )
