import sys

from src.core.deadband import DeadbandFilter
from src.core.models import Tag


def reproduce():
    try:
        filter_ = DeadbandFilter(float("nan"))
    except ValueError:
        print("Invalid threshold rejected")
        return 0
    filter_.should_store(Tag("temperature", 750, quality="GOOD"))
    actual = filter_.should_store(Tag("temperature", 800, quality="GOOD"))
    print(f"Second value archived: {actual}")
    return 1


if __name__ == "__main__":
    sys.exit(reproduce())
