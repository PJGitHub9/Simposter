"""v1.9.140: the scheduled library scan treats a library saved as the text
"None" (or null, or empty) as no library, so it scans them all."""
import _harness
from backend.scheduler import scan_library_ids


def test_none_text_means_all_libraries():
    assert scan_library_ids({"libraryIds": [], "libraryId": "None"}) == []
    assert scan_library_ids({"libraryIds": [], "libraryId": None}) == []
    assert scan_library_ids({"libraryId": "null"}) == []
    assert scan_library_ids({}) == []
    assert scan_library_ids(None) == []


def test_real_ids_kept():
    assert scan_library_ids({"libraryIds": ["1", "None", "", "2"]}) == ["1", "2"]
    assert scan_library_ids({"libraryIds": [], "libraryId": "7"}) == ["7"]
    assert scan_library_ids({"libraryIds": ["3"], "libraryId": "7"}) == ["3"]


if __name__ == "__main__":
    _harness.run([test_none_text_means_all_libraries, test_real_ids_kept])
