from pathlib import Path

import pytest

from pymkv import MKVFile, MKVTrack

from .conftest import requires_mkvtoolnix

NAME_CASES = [
    pytest.param("Commentary", "file.mkv_[1]_Commentary", id="plain"),
    pytest.param("../escape", "file.mkv_[1]_.._escape", id="parent"),
    pytest.param("../../x", "file.mkv_[1]_.._.._x", id="grandparent"),
    pytest.param("/abs", "file.mkv_[1]__abs", id="absolute"),
    pytest.param("sub/dir", "file.mkv_[1]_sub_dir", id="subdir"),
    pytest.param("a\\b", "file.mkv_[1]_a_b", id="backslash"),
    pytest.param("..\\..\\x", "file.mkv_[1]_.._.._x", id="backslash-parent"),
    pytest.param("nul\0byte", "file.mkv_[1]_nul_byte", id="nul"),
    pytest.param(".", "file.mkv_[1]", id="dot"),
    pytest.param("..", "file.mkv_[1]", id="dotdot"),
    pytest.param("...", "file.mkv_[1]", id="dots"),
    pytest.param("/", "file.mkv_[1]__", id="separator-only"),
]


@pytest.fixture
def source(get_path_test_file: Path, tmp_path: Path) -> Path:
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    link = source_dir / "file.mkv"
    link.symlink_to(get_path_test_file)
    return link


def _named_track(source: Path, track_name: str) -> MKVTrack:
    track = MKVFile(source).tracks[1]
    track.language = None
    track.extension = None
    track.track_name = track_name
    return track


def _written_files(root: Path, source: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*") if p.is_file() and p != source)


@requires_mkvtoolnix
@pytest.mark.parametrize(("track_name", "expected"), NAME_CASES)
def test_extract_track_name_stays_in_output_dir(source: Path, tmp_path: Path, track_name: str, expected: str) -> None:
    out_dir = tmp_path / "out"
    out_dir.mkdir()

    result = _named_track(source, track_name).extract(out_dir)

    assert result == str(out_dir / expected)
    assert _written_files(tmp_path, source) == [out_dir / expected]


@requires_mkvtoolnix
@pytest.mark.parametrize(("track_name", "expected"), NAME_CASES)
def test_extract_track_name_stays_next_to_source(source: Path, tmp_path: Path, track_name: str, expected: str) -> None:
    result = _named_track(source, track_name).extract()

    assert result == str(source.parent / expected)
    assert _written_files(tmp_path, source) == [source.parent / expected]


@requires_mkvtoolnix
def test_extract_language_and_extension_name_unchanged(source: Path, tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    out_dir.mkdir()

    result = MKVFile(source).tracks[1].extract(out_dir)

    assert result == str(out_dir / "file.mkv_[1]_eng.ogg")
    assert _written_files(tmp_path, source) == [out_dir / "file.mkv_[1]_eng.ogg"]
