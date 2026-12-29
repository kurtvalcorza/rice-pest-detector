"""Group photo families into capture sessions from the capture order their filenames carry.

The dataset's EXIF and metadata are blank, but its filenames are camera sequence numbers (`img_0725`),
19-digit sequential IDs, or capture timestamps (`img_20260110_145527`, `20251107_142740`), and burst frames
share their timestamp (`..._burst001_cover`, `..._burst002`). Photos taken one after another show the same
tray, so they must not be split apart: see "Split v2" in docs/evaluation-record.md.
"""

import calendar
import re
from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime
from itertools import pairwise

# Measured on the real dataset: see "Split v2" in docs/evaluation-record.md.
MAX_SEQUENCE_GAP = 1  # consecutive numbers (img_0725, img_0726) are one session
MAX_SECONDS_GAP = 60  # timestamps at most a minute apart are one session

_BURST = re.compile(r"_burst\d+(?:_cover)?$")
_SEQUENCE = re.compile(r"^img_(\d{1,5})$")
_ID19 = re.compile(r"^(\d{19})$")
_TIMESTAMP = re.compile(r"^(?:img_)?(\d{8})_(\d{6})$")

_GAP = {"sequence": MAX_SEQUENCE_GAP, "id19": MAX_SEQUENCE_GAP, "time": MAX_SECONDS_GAP}


def capture_position(family: str) -> tuple[str, int] | None:
    """The family's (series, position) in capture order, or None when its name carries no order."""
    stem = _BURST.sub("", family)
    if m := _SEQUENCE.match(stem):
        return "sequence", int(m[1])
    if m := _ID19.match(stem):
        return "id19", int(m[1])
    if m := _TIMESTAMP.match(stem):
        try:
            when = datetime.strptime(m[1] + m[2], "%Y%m%d%H%M%S")
        except ValueError:  # timestamp-shaped but not a date (20250230_120000): it carries no order
            return None
        return "time", calendar.timegm(when.timetuple())
    return None


def group_sessions(families: Iterable[str]) -> list[frozenset[str]]:
    """Runs of families whose capture positions are within the series' gap; unordered names stand alone."""
    series: dict[str, list[tuple[int, str]]] = defaultdict(list)
    groups: list[frozenset[str]] = []
    for fam in sorted(set(families)):
        pos = capture_position(fam)
        if pos is None:
            groups.append(frozenset([fam]))
        else:
            series[pos[0]].append((pos[1], fam))
    for name, items in sorted(series.items()):
        items.sort()
        run = [items[0][1]]
        for (prev, _), (cur, fam) in pairwise(items):
            if cur - prev <= _GAP[name]:
                run.append(fam)
            else:
                groups.append(frozenset(run))
                run = [fam]
        groups.append(frozenset(run))
    return groups


def merge_groupings(*groupings: Iterable[frozenset[str]]) -> list[frozenset[str]]:
    """Union of several groupings of the same families: two families sharing a group in any one share a group."""
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for grouping in groupings:
        for group in grouping:
            first, *rest = sorted(group)
            find(first)
            for other in rest:
                parent[find(other)] = find(first)
    merged: dict[str, set[str]] = defaultdict(set)
    for fam in parent:
        merged[find(fam)].add(fam)
    return [frozenset(g) for g in merged.values()]
