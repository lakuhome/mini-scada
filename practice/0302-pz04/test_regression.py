import pytest

from src.core.deadband import DeadbandFilter
from src.core.models import Quality, Tag


def test_invalid_tag_is_rejected_before_deadband_changes():
    filter_ = DeadbandFilter(1.0)
    assert filter_.should_store(Tag("TEMP_01", 20, 0, Quality.GOOD))

    with pytest.raises(TypeError, match="Tag"):
        filter_.should_store(None)

    assert not filter_.would_store(Tag("TEMP_01", 20, 1, Quality.GOOD))
    assert filter_.would_store(Tag("TEMP_01", 22, 2, Quality.GOOD))
