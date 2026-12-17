import pytest

from kit_server.tools.base import ToolInputError
from kit_server.tools.flag_safety import make_flag_safety
from tests.tools.situation import SITUATION


def test_becomes_a_safety_action() -> None:
    result = make_flag_safety().run(
        {"message": " Unplug it first: there's mains voltage inside. "}, SITUATION
    )

    assert [a.model_dump() for a in result.actions] == [
        {"type": "safety", "message": "Unplug it first: there's mains voltage inside."}
    ]
    assert "don't repeat" in result.text


@pytest.mark.parametrize("message", ["", "   ", "x" * 201])
def test_needs_one_short_sentence(message: str) -> None:
    with pytest.raises(ToolInputError):
        make_flag_safety().run({"message": message}, SITUATION)
