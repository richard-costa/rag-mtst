import pytest

from app.collection import validate_collection_name


@pytest.mark.parametrize("name", ["default", "Team A:1", "a/b", "é-ü", "x" * 255])
def test_collection_names_are_unchanged(name) -> None:
    assert validate_collection_name(name) == name


@pytest.mark.parametrize(
    "name", ["", "   ", " padded", "padded ", "tab\tbed", "x" * 256]
)
def test_unusable_collection_names_are_rejected(name) -> None:
    with pytest.raises(ValueError):
        validate_collection_name(name)
