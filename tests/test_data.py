"""Exercise image and label validation without Modal or real data."""

from pathlib import Path

import pytest

from partcheck.prepare import check_disjoint, load_pairs


@pytest.fixture
def pair(tmp_path: Path) -> tuple[Path, Path]:
    image = tmp_path / "images" / "sample.png"
    label = tmp_path / "labels" / "sample.txt"
    image.parent.mkdir()
    label.parent.mkdir()
    image.write_bytes(b"fixture image")
    label.write_text("0 0.5 0.5 1 0.1\n31 0 0.5 0.3 0.2\n", encoding="utf-8")
    return image, label


def test_load_pairs(pair: tuple[Path, Path]) -> None:
    image, label = pair
    assert load_pairs(image.parent, label.parent, 1) == [pair]


@pytest.mark.parametrize(("index", "missing"), [(0, "image"), (1, "label")])
def test_load_pairs_requires_both_files(
    pair: tuple[Path, Path], index: int, missing: str
) -> None:
    pair[index].unlink()
    with pytest.raises(ValueError, match=f"Missing {missing}"):
        load_pairs(pair[0].parent, pair[1].parent, 1)


@pytest.mark.parametrize(
    ("row", "error"),
    [
        ("-1 0.5 0.5 0.3 0.2", "class ID"),
        ("32 0.5 0.5 0.3 0.2", "class ID"),
        ("0 0.5 -0.1 0.3 0.2", "box coordinates"),
        ("0 0.5 0.5 1.1 0.2", "box coordinates"),
        ("0 NaN 0.5 0.3 0.2", "box coordinates"),
        ("0 0.5 0.5 0.3", "invalid YOLO detection row"),
    ],
)
def test_load_pairs_rejects_invalid_label(
    pair: tuple[Path, Path], row: str, error: str
) -> None:
    image, label = pair
    label.write_text(row, encoding="utf-8")
    with pytest.raises(ValueError, match=error):
        load_pairs(image.parent, label.parent, 1)


def test_load_pairs_requires_expected_count(pair: tuple[Path, Path]) -> None:
    image, label = pair
    with pytest.raises(ValueError, match="expected 2 images, found 1"):
        load_pairs(image.parent, label.parent, 2)


@pytest.mark.parametrize(("first", "second"), [("train", "val"), ("dev", "test")])
def test_splits_reject_shared_images(tmp_path: Path, first: str, second: str) -> None:
    left, right = tmp_path / first / "left.png", tmp_path / second / "right.png"
    for path in (left, right):
        path.parent.mkdir()
        path.write_bytes(b"same image")
    with pytest.raises(ValueError, match="Image shared between splits"):
        check_disjoint([left], [right])
