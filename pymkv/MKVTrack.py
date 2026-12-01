"""
:class:`~pymkv.MKVTrack` classes are used to represent tracks within an MKV or to be used in an MKV. They can
represent a video, audio, or subtitle track.

Examples
--------

Below are some basic examples of how the :class:`~pymkv.MKVTrack` objects can be used.

Create a new :class:`~pymkv.MKVTrack` from a track file. This example takes a standalone track file and uses it in an
:class:`~pymkv.MKVTrack`.

>>> from pymkv import MKVTrack
>>> track1 = MKVTrack("path/to/track.h264")  # doctest: +SKIP
>>> track1.track_name = "Some Name"  # doctest: +SKIP
>>> track1.language = "eng"  # doctest: +SKIP

Create a new :class:`~pymkv.MKVTrack` from an MKV file. This example will take a specific track from an MKV and also
prevent any global tags from being included if the :class:`~pymkv.MKVTrack` is muxed into an :class:`~pymkv.MKVFile`.

>>> track2 = MKVTrack("path/to/track.aac")  # doctest: +SKIP
>>> track2.language = "eng"  # doctest: +SKIP

The ``language`` setter accepts any recognized identifier (639-1, /B, /T,
639-3, or English name) and stores the canonical /B code, while
``matches_language`` performs a normalized comparison across all formats
including BCP 47 subtags.

>>> track2.language = "Chinese"  # doctest: +SKIP
>>> track2.matches_language("zh")  # doctest: +SKIP
True

Create a new :class:`~pymkv.MKVTrack` from an MKV file. This example will take a specific track from an MKV and also
prevent any global tags from being included if the :class:`~pymkv.MKVTrack` is muxed into an :class:`~pymkv.MKVFile`.

>>> track3 = MKVTrack("path/to/MKV.mkv", track_id=1)  # doctest: +SKIP
>>> track3.no_global_tags = True  # doctest: +SKIP

Apply a timestamp file to a track. This is useful for variable frame rate video or to adjust timing.

>>> track4 = MKVTrack("path/to/track.h264")  # doctest: +SKIP
>>> track4.timestamps = "path/to/timestamps.txt"  # doctest: +SKIP

Now all these tracks can be added to an :class:`~pymkv.MKVFile` object and muxed together.

>>> from pymkv import MKVFile
>>> file = MKVFile()
>>> file.add_track(track1)  # doctest: +SKIP
>>> file.add_track(track2)  # doctest: +SKIP
>>> file.add_track(track3)  # doctest: +SKIP
>>> file.add_track(track4)  # doctest: +SKIP
>>> file.mux("path/to/output.mkv")  # doctest: +SKIP
"""

from __future__ import annotations

import os
import subprocess as sp
from pathlib import Path
from typing import TYPE_CHECKING, Any

import msgspec

from pymkv.ISO639_2 import get_iso639_2
from pymkv.Languages import is_known_language, languages_match, normalize_language
from pymkv.models import MkvMergeOutput
from pymkv.TypeTrack import get_track_extension
from pymkv.utils import prepare_mkvtoolnix_path
from pymkv.Verifications import checking_file_path, get_file_info, verify_mkvmerge

if TYPE_CHECKING:
    from collections.abc import Iterable


class MKVTrack:
    """A class that represents a track for an :class:`~pymkv.MKVFile` object.
    :class:`~pymkv.MKVTrack` objects are video, audio, or subtitles. Tracks can be standalone files or a single track
    within an MKV file, both can be handled by pymkv. An :class:`~pymkv.MKVTrack` object can be added to an
    :class:`~pymkv.MKVFile` and will be included when the MKV is muxed.

    Parameters
    ----------
    file_path : str
        Path to the track file. This can also be an MKV where the `track_id` is the track represented in the MKV.
    track_id : int, optional
        The id of the track to be used from the file. `track_id` only needs to be set when importing a track from
        an MKV. In this case, you can specify `track_id` to indicate which track from the MKV should be used. If not
        set, it will import the first track. Track 0 is imported by default because mkvmerge sees standalone
        track files as having one track with track_id set as 0.
    track_name : str, optional
        The name that will be given to the track when muxed into a file.
    language : str, optional
        The language of the track. It must be an ISO639-2 language code.
    language_ietf : str, optional
        The language of the track. It must be a BCP47 language code. Has priority over 'language'.
    default_track : bool, optional
        Determines if the track should be the default track of its type when muxed into an MKV file.
    forced_track : bool, optional
        Determines if the track should be a forced track when muxed into an MKV file.
    flag_commentary : bool, optional
        Determines if the track should be a commentary track when muxed into an MKV file.
    flag_hearing_impaired : bool, optional
        Determines if the track should be a hearing impaired track when muxed into an MKV file.
    flag_visual_impaired : bool, optional
        Determines if the track should be a visual impaired track when muxed into an MKV file.
    flag_original : bool, optional
        Determines if the track should be an original track when muxed into an MKV file.
        The path where pymkv looks for the mkvmerge executable. pymkv relies on the mkvmerge executable to parse
        files. By default, it is assumed mkvmerge is in your shell's $PATH variable. If it is not, you need to set
        *mkvmerge_path* to the executable location.
    mkvextract_path : str, list, os.PathLike, optional
        The path where pymkv looks for the mkvextract executable. pymkv relies on the mkvextract executable to extract
        files. By default, it is assumed mkvextract is in your shell's $PATH variable. If it is not, you need to set
        *mkvextract_path* to the executable location.
    tag_entries : int, optional
        The number of tag entries.
    compression : bool, optional
        Determines if the track should be compressed when muxed into an MKV file.

    Attributes
    ----------
    mkvmerge_path : list
        The path of the mkvmerge executable.
    mkvextract_path : list
        The path of the mkvextract executable.
    track_name : str
        The name that will be given to the track when muxed into a file.
    language : str
        The canonical ISO 639-2 /B code of the track. The setter accepts any
        recognized identifier (639-1, /B, /T, 639-3, or English name) and
        stores the canonical /B form, so ``track.language = "fra"`` reads back
        as ``"fre"``.
    language_ietf : str
        The language of the track in BCP47 format.
    effective_language : str
        Canonical ISO 639-2 /B language of the track, normalized from
        ``language_ietf`` or ``language``. BCP 47 subtags are stripped, /T
        codes are mapped to /B, and ``"und"`` / unknown values resolve to
        ``None``.
    default_track : bool
        Determines if the track should be the default track of its type when muxed into an MKV file.
    forced_track : bool
        Determines if the track should be a forced track when muxed into an MKV file.
    compression : bool
        Determines if the track should be compressed when muxed into an MKV file.
    no_chapters : bool
        If chapters exist in the track file, don't include them when this :class:`~pymkv.MKVTrack` object is a track
        in an :class:`~pymkv.MKVFile` mux operation. This option has no effect on standalone track files, only tracks
        that are already part of an MKV file.
    no_global_tags : bool
        If global tags exist in the track file, don't include them when this :class:`~pymkv.MKVTrack` object is a track
        in an :class:`~pymkv.MKVFile` mux operation. This option has no effect on standalone track files, only tracks
        that are already part of an MKV file.
    no_track_tags : bool
        If track tags exist in the specified track within the track file, don't include them when this
        :class:`~pymkv.MKVTrack` object is a track in an :class:`~pymkv.MKVFile` mux operation. This option has no
        effect on standalone track files, only tracks that are already part of an MKV file.
    no_attachments : bool
        If attachments exist in the track file, don't include them when this :class:`~pymkv.MKVTrack` object is a track
        in an :class:`~pymkv.MKVFile` mux operation. This option has no effect on standalone track files, only tracks
        that are already part of an MKV file.
    """

    def __init__(  # noqa: PLR0913, PLR0917
        self,
        file_path: str,
        track_id: int = 0,
        track_name: str | None = None,
        language: str | None = None,
        language_ietf: str | None = None,
        default_track: bool | None = False,
        forced_track: bool | None = False,
        flag_commentary: bool | None = False,
        flag_hearing_impaired: bool | None = False,
        flag_visual_impaired: bool | None = False,
        flag_original: bool | None = False,
        mkvmerge_path: str | os.PathLike | Iterable[str] = "mkvmerge",
        mkvextract_path: str | os.PathLike | Iterable[str] = "mkvextract",
        sync: int | None = None,
        existing_info: MkvMergeOutput | dict[str, Any] | None = None,
        tag_entries: int = 0,
        compression: bool | None = None,
        timestamps: str | os.PathLike | None = None,
    ) -> None:
        self._track_codec: str | None = None
        self._track_type: str | None = None

        # base
        self.mkvmerge_path = prepare_mkvtoolnix_path(mkvmerge_path)
        # Ensure _info_json is always MkvMergeOutput if possible, or None
        self._info_json: MkvMergeOutput | None = None
        # Path that _info_json describes. None means "not probed yet", which also covers
        # caller-supplied existing_info: it is trusted for the first file_path assignment
        # and invalidated as soon as the path changes to something else.
        self._info_path: str | None = None
        if existing_info:
            if isinstance(existing_info, dict):
                # Convert legacy dict to Struct for strict usage
                self._info_json = msgspec.convert(existing_info, type=MkvMergeOutput, strict=False)
            else:
                self._info_json = existing_info
        self._file_path: str
        self.file_path = file_path
        self._track_id: int
        self.track_id = track_id
        self._file_id = 0
        self._pts = 0

        # flags
        self.track_name = track_name
        self._language: str | None = None
        self.language = language
        self._sync: int | None = None
        self.sync = sync
        self._language_ietf: str | None = None
        self.language_ietf = language_ietf
        self._tags: str | None = None
        self.default_track = default_track
        self.forced_track = forced_track
        self.flag_commentary = flag_commentary
        self.flag_hearing_impaired = flag_hearing_impaired
        self.flag_visual_impaired = flag_visual_impaired
        self.flag_original = flag_original
        self.compression = compression
        self._tag_entries = tag_entries
        self._timestamps: str | None = None
        self.timestamps = timestamps

        # exclusions
        self.no_chapters = False
        self.no_global_tags = False
        self.no_track_tags = False
        self.no_attachments = False

        # mkvextract
        self.mkvextract_path = prepare_mkvtoolnix_path(mkvextract_path)
        self.extension = get_track_extension(self)

    def __repr__(self) -> str:
        """
        Return a string representation of the MKVTrack object.

        Returns:
            str: A string representation of the object's dictionary.
        """
        return repr(self.__dict__)

    @property
    def file_path(self) -> str:
        """
        Get the path to the track or MKV file containing the desired track.

        Returns:
            str: The file path.

        Raises:
            ValueError: If `file_path` is not a supported file type.
        """
        return self._file_path

    @file_path.setter
    def file_path(self, file_path: str) -> None:
        """
        Set the file path for the track.

        This method checks if the provided file path is valid and supported by mkvmerge.
        If the file is valid, it sets the file path and resets the track_id to 0.

        The mkvmerge output is probed once and cached, so the track_id setter does not
        have to run mkvmerge a second time. Pointing the track at a different file drops
        that cache, so the track always describes the file it currently points at.

        When existing_info was supplied, it is trusted for the first assignment and no
        probe happens at all. It stops being trusted as soon as the path changes.

        Args:
            file_path (str): The path to the file containing the track.

        Raises:
            ValueError: If the file is not a valid Matroska file or is not supported.
            FileNotFoundError: If mkvmerge is not available at mkvmerge_path.
        """
        fp = checking_file_path(file_path)
        if self._info_path is not None and fp != self._info_path:
            # Pointing at a different file, whatever we cached describes the old one.
            self._info_json = None
        if self._info_json is None:
            # verify_supported() would run mkvmerge -J and throw the result away, leaving
            # the track_id setter to run it a second time. Probe once and keep the output.
            # checking_file_path() above already validated the path, so only the mkvmerge
            # binary still needs checking, and that lookup is cached.
            if not verify_mkvmerge(self.mkvmerge_path):
                msg = "mkvmerge is not at the specified path, add it there or change the mkvmerge_path property"
                raise FileNotFoundError(msg)
            info = get_file_info(fp, self.mkvmerge_path, check_path=False)
            if not info.container.supported:
                msg = f"The file '{file_path}' is not a valid Matroska file or is not supported."
                raise ValueError(msg)
            self._info_json = info
        self._file_path = fp
        self._info_path = fp
        self.track_id = 0

    @property
    def file_id(self) -> int:
        """
        Get the ID of the file the track belongs to.

        The file ID represents which file the current track is associated with. This is particularly useful
        when handling multiple files.

        Returns:
            int: The file ID.

        Raises:
            IndexError: If the passed in index is out of range of the file's tracks.
        """
        return self._file_id

    @file_id.setter
    def file_id(self, file_id: int) -> None:
        """
        Set the ID of the file the track belongs to.

        Args:
            file_id (int): The file ID to set.

        Raises:
            ValueError: If file_id is not an integer.
        """
        if isinstance(file_id, int):
            self._file_id = file_id
        else:
            msg = "file_id must be an integer"
            raise ValueError(msg)  # noqa: TRY004

    @property
    def track_id(self) -> int:
        """
        Get the ID of the track within the file.

        Returns:
            int: The track ID.

        Raises:
            IndexError: If the passed in index is out of range of the file's tracks.
        """
        return self._track_id

    @track_id.setter
    def track_id(self, track_id: int) -> None:
        """
        Set the ID of the track within the file.

        This method checks that the ID passed in exists in the file. It then looks at the new track
        and sets the codec and track type. Should be left at 0 unless extracting a specific track from an MKV.

        Args:
            track_id (int): The track ID to set.

        Raises:
            IndexError: If the passed in index is out of range of the file's tracks.
        """
        if not self._info_json:
            self._info_json = get_file_info(self.file_path, mkvmerge_path=self.mkvmerge_path)
        tracks = self._info_json.tracks
        if not 0 <= track_id < len(tracks):
            msg = "track index out of range"
            raise IndexError(msg)
        self._track_id = track_id
        self._pts = tracks[track_id].start_pts
        self._track_codec = tracks[track_id].codec
        self._track_type = tracks[track_id].type

    @property
    def language(self) -> str | None:
        """
        Get the language of the track.

        Returns:
            str: The canonical ISO 639-2 /B code of the track, or ``None``.
        """
        return self._language

    @language.setter
    def language(self, language: str | None) -> None:
        """
        Set the language of the MKVTrack.

        Accepts any recognized language identifier — ISO 639-1 (``"en"``),
        639-2 /B (``"eng"``), 639-2 /T (``"fra"``), 639-3, or English language
        name (``"English"``, case-insensitive) — and stores the canonical ISO
        639-2 /B code. As a result, ``track.language = "fra"`` reads back as
        ``"fre"`` and ``track.language = "English"`` reads back as ``"eng"``.

        Well-formed BCP 47 tags are also accepted, but only the primary
        subtag is preserved (``"zh-Hans-CN"`` reads back as ``"chi"``); use
        :attr:`language_ietf` if the script/region subtags must round-trip.

        The BCP 47 ``"und"`` sentinel (and any input that resolves to it) is
        stored as ``None`` so that the read side (:attr:`language` getter and
        :attr:`effective_language`) agrees on "no language". To explicitly
        emit ``--language TID:und`` to mkvmerge, set :attr:`language_ietf` to
        ``"und"`` instead.

        Args:
            language (str | None): The language to be set for the MKVTrack.
                Pass ``None`` to clear the language.

        Raises:
            ValueError: If the provided value is not ``None`` and cannot be
                mapped to a valid ISO 639-2 language code. The error message
                includes the offending value.
        """
        if language is None:
            self._language = None
            return
        # ``normalize_language`` collapses ``"und"`` to ``None`` per the
        # documented "und = no language" contract. Fall back to ``get_iso639_2``
        # for collective /B codes that python-iso639 does not know but mkvmerge
        # does (``afa``, ``alg``, etc.); then re-collapse ``"und"`` so the
        # stored value stays consistent with the contract.
        iso_code = normalize_language(language, self.mkvmerge_path) or get_iso639_2(language)
        if iso_code is None:
            msg = f"'{language}' cannot be mapped to a valid ISO 639-2 language code"
            raise ValueError(msg)
        if iso_code == "und":
            self._language = None
            return
        self._language = iso_code

    @property
    def pts(self) -> int:
        """
        Get the Presentation Timestamp (PTS) of the track.

        The PTS in multimedia files indicates the exact time when a frame or audio sample
        should be presented to the user, ensuring accurate synchronization between audio and video streams.

        Returns:
            int: The PTS value.
        """
        return self._pts

    @property
    def sync(self) -> int | None:
        """
        Get the synchronization offset for the track.

        This property represents the synchronization offset for the track.
        Positive values delay the track, while negative values advance it.

        Returns:
            int: The current synchronization offset in milliseconds.

        Note:
            Setting this property allows you to adjust the track timing:
            - Positive values delay the track (shift it later in time)
            - Negative values advance the track (shift it earlier in time)

        Example:
            track.sync = 1000  # Delay the track by 1 second
            track.sync = -500  # Advance the track by 0.5 seconds
        """
        return self._sync

    @sync.setter
    def sync(self, sync: int | None) -> None:
        """
        Set the synchronization offset for the track.

        Args:
            sync (int): The synchronization offset in milliseconds.
        """
        self._sync = sync

    @property
    def language_ietf(self) -> str | None:
        """
        Get the language of the track with BCP47 format.

        Returns:
            str: The language of the track in BCP47 format, or ``None``.
        """
        return self._language_ietf

    @language_ietf.setter
    def language_ietf(self, language_ietf: str | None) -> None:
        """
        Set the language of the track with BCP47 format.

        Args:
            language_ietf (str): The language to set in BCP47 format.
        """
        self._language_ietf = language_ietf

    @property
    def effective_language(self) -> str | None:
        """
        Get the canonical ISO 639-2 /B language of the track.

        Resolves ``language_ietf`` first; if that field is unset *or*
        cannot be normalized to a /B code, falls back to ``language``. BCP
        47 subtags are stripped (``"zh-Hans-CN"`` → ``"chi"``), /T codes are
        mapped to /B (``"deu"`` → ``"ger"``), and ``"und"`` / unrecognized
        values resolve to ``None``.

        Returns:
            str | None: Canonical ISO 639-2 /B code, or ``None`` when the
            track has no recognized language.
        """
        # Mirror the writer's gate in ``TrackOptions._generate_properties``: an
        # ``language_ietf`` value mkvmerge rejects (e.g. an English language
        # name) is silently dropped at mux time, so the read side must fall
        # through to ``language`` to stay consistent.
        if is_known_language(self.language_ietf, self.mkvmerge_path):
            ietf_norm = normalize_language(self.language_ietf, self.mkvmerge_path)
            if ietf_norm is not None:
                return ietf_norm
        return normalize_language(self.language, self.mkvmerge_path)

    def matches_language(self, code: str | None) -> bool:
        """
        Return ``True`` when ``code`` refers to this track's language.

        Compares ``code`` against both ``language`` and ``language_ietf``
        using :func:`pymkv.languages_match`, so any 639-1/2/B/2/T/3 code,
        English language name, or BCP 47 tag with subtags is accepted on
        either side.

        Args:
            code (str | None): A language identifier to test against the
                track. ``None``, ``""`` and ``"und"`` always return ``False``.

        Returns:
            bool: ``True`` if ``code`` matches the track's language under
            cross-format equality; otherwise ``False``.
        """
        if not code:
            return False
        return languages_match(code, self.language, self.mkvmerge_path) or languages_match(
            code, self.language_ietf, self.mkvmerge_path
        )

    @property
    def tags(self) -> str | None:
        """
        Get the tags file to include with the track.

        Returns:
            str: The path to the tags file.

        Raises:
            FileNotFoundError: If the passed in file does not exist or is not a file.
            TypeError: If the passed in file is not of type str.
        """
        return self._tags

    @tags.setter
    def tags(self, file_path: str | os.PathLike | None) -> None:
        """
        Set the tags file for the track.

        Args:
            file_path (str): The path to the tags file.

        Raises:
            TypeError: If the file_path is not a string.
            FileNotFoundError: If the file does not exist or is not a file.
        """
        if file_path is None:
            self._tags = None
            return

        if not isinstance(file_path, str):
            msg = f'"{file_path}" is not of type str'
            raise TypeError(msg)

        file_path = Path(file_path).expanduser()
        if not file_path.is_file():
            msg = f'"{file_path}" does not exist'
            raise FileNotFoundError(msg)
        self._tags = str(file_path)

    @property
    def tag_entries(self) -> int:
        """
        Gets the number of existing tag entries in the track.

        Returns:
            int: The number of entries.
        """
        return self._tag_entries

    @property
    def timestamps(self) -> str | None:
        """
        Get the timestamps file to include with the track.

        Returns:
            str: The path to the timestamps file.
        """
        return self._timestamps

    @timestamps.setter
    def timestamps(self, file_path: str | os.PathLike | None) -> None:
        """
        Set the timestamps file for the track.

        Args:
            file_path (str): The path to the timestamps file.

        Raises:
            TypeError: If the file_path is not a string.
            FileNotFoundError: If the file does not exist or is not a file.
        """
        if file_path is None:
            self._timestamps = None
            return

        if not isinstance(file_path, (str, os.PathLike)):
            msg = f'"{file_path}" is not of type str or PathLike'
            raise TypeError(msg)

        file_path = Path(file_path).expanduser()
        if not file_path.is_file():
            msg = f'"{file_path}" does not exist'
            raise FileNotFoundError(msg)
        self._timestamps = str(file_path)

    @property
    def track_codec(self) -> str | None:
        """
        Get the codec of the track.

        Returns:
            str: The codec of the track, such as h264 or AAC.
        """
        return self._track_codec

    @property
    def track_type(self) -> str | None:
        """
        Get the type of the track.

        Returns:
            str: The type of track, such as video or audio.
        """
        return self._track_type

    def extract(
        self,
        output_path: str | os.PathLike | None = None,
        silent: bool | None = False,
    ) -> str:
        """
        Extract the track as a file.

        Args:
            output_path (str | os.PathLike | None, optional): The path to be used as the output file
                in the mkvextract command.
            silent (bool | None, optional): By default the mkvmerge output will be shown unless silent is True.

        Returns:
            str: The path of the extracted file.

        Examples
        --------
        >>> track = MKVTrack("path/to/media.mkv", track_id=0)  # doctest: +SKIP
        >>> extract_path = track.extract()  # doctest: +SKIP
        """
        extract_info_file = f"_[{self.track_id}]"
        if self.language:
            extract_info_file += f"_{self.language}"
        if self.extension:
            extract_info_file += f".{self.extension}"
        # TODO: Should this be extension?
        if (not self.language and not self.extension) and self.track_name and self.track_name.strip("."):
            extract_info_file += f"_{self.track_name}"
        extract_info_file = extract_info_file.translate(str.maketrans("/\\\0", "___"))
        if output_path is None:
            output_path = f"{self.file_path}{extract_info_file}"
        else:
            file = Path(self.file_path)
            output_path = Path(output_path, f"{file.name}{extract_info_file}")
        output_path = str(Path(output_path).expanduser())
        command = [
            *self.mkvextract_path,
            "tracks",
            f"{self.file_path}",
            f"{self.track_id}:{output_path}",
        ]
        if silent:
            sp.run(  # noqa: S603
                command,
                stdout=sp.DEVNULL,
                check=True,
            )
        else:
            sp.run(command, check=True, capture_output=True)  # noqa: S603
        return output_path

    def extract_timestamps(
        self,
        output_path: str | os.PathLike | None = None,
        silent: bool | None = False,
    ) -> str:
        """
        Extract the timestamps of the track as a file (v2 format).

        Examples
        --------
        >>> track = MKVTrack("path/to/media.mkv", track_id=0)  # doctest: +SKIP
        >>> timestamp_path = track.extract_timestamps()  # doctest: +SKIP


        Args:
            output_path (str | os.PathLike | None, optional): The path to be used as the output file
                in the mkvextract command.
            silent (bool | None, optional): By default the mkvmerge output will be shown unless silent is True.

        Returns:
            str: The path of the extracted file.
        """
        extract_info_file = f"_[{self.track_id}]_timestamps.txt"

        if output_path is None:
            output_path = f"{self.file_path}{extract_info_file}"
        else:
            file = Path(self.file_path)
            output_path = Path(output_path, f"{file.name}{extract_info_file}")

        output_path = str(Path(output_path).expanduser())

        command = [
            *self.mkvextract_path,
            "timestamps_v2",
            f"{self.file_path}",
            f"{self.track_id}:{output_path}",
        ]

        if silent:
            sp.run(  # noqa: S603
                command,
                stdout=sp.DEVNULL,
                check=True,
            )
        else:
            sp.run(command, check=True, capture_output=True)  # noqa: S603

        return output_path
