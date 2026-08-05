#!/usr/bin/env python3
"""
organize_photos.py — file phone photos arriving through Syncthing into a
year/month archive.

It HARDLINKS instead of moving. The file stays in the Syncthing folder (which
remains a faithful mirror of the phone) and gains a second name inside the
archive. Same inode, no extra space.

Why: moving files out of a receive-only folder registers as a local deletion.
The phone then shows "Out of Sync", tapping Override re-downloads everything,
and the cycle produces _1 _2 _3 duplicates forever.

Usage:
    organize_photos.py               # archive
    organize_photos.py --dry-run     # print what it would do, write nothing
    organize_photos.py --self-test   # check the archiving logic
"""

import hashlib
import os
import re
import sys
from datetime import datetime
from pathlib import Path

try:
    from PIL import Image
    PILLOW_OK = True
except ImportError:
    PILLOW_OK = False

try:
    from hachoir.parser import createParser
    from hachoir.metadata import extractMetadata
    import hachoir.core.config as hachoir_config
    hachoir_config.quiet = True
    HACHOIR_OK = True
except ImportError:
    HACHOIR_OK = False

MONTHS = {
    1: "01 - January",
    2: "02 - February",
    3: "03 - March",
    4: "04 - April",
    5: "05 - May",
    6: "06 - June",
    7: "07 - July",
    8: "08 - August",
    9: "09 - September",
    10: "10 - October",
    11: "11 - November",
    12: "12 - December",
}

UNDATED_FOLDER = "00 - No Date"

BASE_DIR = Path(os.environ.get("PHOTOS_ROOT", "/storage/Photos"))
SOURCE_DIR = BASE_DIR / os.environ.get("PHOTOS_SOURCE", "Syncthing")

# "No Date" lives OUTSIDE the synced folder — inside it, even a rename counts
# as a local change for Syncthing.
UNDATED_DIR = BASE_DIR / UNDATED_FOLDER

# Folder markers written by Syncthing-Fork (Android). Not media, and the old
# move-based flow had already scattered DO_NOT_DELETE_1..3.txt through the
# archive.
MARKERS = re.compile(r'^DO_NOT_DELETE(_\d+)?\.txt$', re.IGNORECASE)


def date_from_name(name: str):
    """
    Extract (year, month) from the filename. Tried in order:

      1. YYYY-MM-DD or YYYY_MM_DD with hyphen/underscore separators
         (e.g. Screenshot_2024-04-25-22-54-45.jpg)
      2. contiguous YYYYMMDD, extra digits allowed after
         (e.g. IMG-20221231-WA0004.jpg, 20241014173408079.mp4)
      3. a 10- or 13-digit Unix timestamp anywhere in the name
         (e.g. FB_IMG_1705698598410.jpg, 1728938055875.jpg)

    Returns (year, month), or None if no pattern matches.
    """
    stem = Path(name).stem

    # 1. YYYY-MM-DD or YYYY_MM_DD
    match = re.search(r'(?<!\d)(\d{4})[-_](0[1-9]|1[0-2])[-_](0[1-9]|[12]\d|3[01])(?!\d)', name)
    if match:
        year = int(match.group(1))
        if 2000 <= year <= 2035:
            return year, int(match.group(2))

    # 2. contiguous YYYYMMDD (no separators, may be followed by more digits)
    match = re.search(r'(?<!\d)(\d{4})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])', name)
    if match:
        year = int(match.group(1))
        if 2000 <= year <= 2035:
            return year, int(match.group(2))

    # 3. 10- or 13-digit Unix timestamp anywhere in the name
    for ts_str in re.findall(r'(?<!\d)(\d{10,13})(?!\d)', stem):
        try:
            ts = int(ts_str)
            if len(ts_str) == 13:
                ts //= 1000  # milliseconds → seconds
            dt = datetime.fromtimestamp(ts)
            if 2000 <= dt.year <= 2035:
                return dt.year, dt.month
        except (ValueError, OSError):
            pass

    return None


def date_from_metadata(path: Path):
    """
    Try (year, month) from the file's own metadata.
    - images: EXIF DateTimeOriginal / DateTime via Pillow
    - video and everything else: creation_date via hachoir
    Returns (year, month) or None.
    """
    ext = path.suffix.lower()

    if PILLOW_OK and ext in {'.jpg', '.jpeg', '.png', '.tiff', '.webp', '.heic'}:
        try:
            with Image.open(path) as img:
                exif = img._getexif()
                if exif:
                    for tag_id in (36867, 36868, 306):
                        val = exif.get(tag_id)
                        if val:
                            dt = datetime.strptime(val[:19], "%Y:%m:%d %H:%M:%S")
                            if 2000 <= dt.year <= 2035:
                                return dt.year, dt.month
        except Exception:
            pass

    if HACHOIR_OK:
        try:
            parser = createParser(str(path))
            if parser:
                with parser:
                    metadata = extractMetadata(parser)
                if metadata:
                    for field in ('creation_date', 'date_time_original', 'last_modification'):
                        val = metadata.get(field)
                        if val:
                            if hasattr(val, 'month') and 2000 <= val.year <= 2035:
                                return val.year, val.month
        except Exception:
            pass

    return None


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def _same_content(a: Path, b: Path, cache: dict) -> bool:
    """Compare size first (cheap), hash only if sizes match."""
    if a.stat().st_size != b.stat().st_size:
        return False
    if a not in cache:
        cache[a] = sha256(a)
    return cache[a] == sha256(b)


def _unify(source: Path, target: Path):
    """Point target at source's inode, freeing the duplicate inode.

    Links to a temporary name and uses os.replace (atomic), so the target is
    never missing — even if the process dies halfway.
    """
    tmp = target.with_name(target.name + '.unify-tmp')
    if tmp.exists():
        tmp.unlink()
    os.link(source, tmp)
    os.replace(tmp, target)


def archive(source: Path, target_dir: Path, dry_run: bool = False) -> str:
    """Hardlink source into target_dir.

    Returns the action taken:
      'already'  — target is already the same inode, nothing to do
      'unified'  — target held identical content on a separate inode
      'archived' — new hardlink created
    """
    if not dry_run:
        target_dir.mkdir(parents=True, exist_ok=True)

    cache: dict = {}
    stem, ext = source.stem, source.suffix

    # Walk target, target_1, target_2 ... until a free slot or a match.
    counter = 0
    while True:
        name = f"{stem}{ext}" if counter == 0 else f"{stem}_{counter}{ext}"
        target = target_dir / name

        if not target.exists():
            if not dry_run:
                os.link(source, target)
            return 'archived'

        if os.path.samefile(source, target):
            return 'already'

        if _same_content(source, target, cache):
            # Same photo on a separate inode. Only worth unifying if the target
            # is an isolated copy (nlink 1) — a leftover from the old
            # move-based flow. If it already has a hardlink the content is
            # stored once anyway, and relinking would make the target flip
            # between identical sources (the same file arrives both as
            # WhatsApp-Downloads and WhatsApp-Images) so a run never converged.
            if target.stat().st_nlink == 1:
                if not dry_run:
                    _unify(source, target)
                return 'unified'
            return 'already'

        # Genuinely different content — try the next suffix.
        counter += 1


def collect_files(folder: Path):
    """Files under folder, skipping Syncthing's hidden directories
    (.stfolder, .stversions, .stfolder.removed-*) and folder markers."""
    for item in folder.rglob("*"):
        if not item.is_file():
            continue
        if any(part.startswith(".") for part in item.relative_to(folder).parts):
            continue
        if MARKERS.match(item.name):
            continue
        yield item


def target_for(file: Path):
    """Archive folder for a source file."""
    date = date_from_name(file.name)
    if date is None:
        date = date_from_metadata(file)
    if date is None:
        return UNDATED_DIR, None
    year, month = date
    return BASE_DIR / f"Photos {year}" / MONTHS[month], (year, month)


def main(dry_run: bool = False):
    if not SOURCE_DIR.is_dir():
        print(f"Source folder not found: {SOURCE_DIR}")
        return

    files = list(collect_files(SOURCE_DIR))
    if not files:
        print(f"Nothing to organize in {SOURCE_DIR.name}.")
        return

    prefix = "[DRY-RUN] " if dry_run else ""
    print(f"=== {prefix}Organizing {len(files)} file(s) from {SOURCE_DIR.name} ===")

    counts = {'archived': 0, 'unified': 0, 'already': 0}
    undated = 0

    for file in files:
        target_dir, date = target_for(file)
        if date is None:
            undated += 1

        action = archive(file, target_dir, dry_run=dry_run)
        counts[action] += 1

        if action != 'already':
            rel = target_dir.relative_to(BASE_DIR)
            verb = "Archived" if action == 'archived' else "Unified"
            print(f"  {verb}: {file.name}  ->  {rel}/")

    print("\nDone.")
    print(f"  Archived        : {counts['archived']}")
    print(f"  Unified         : {counts['unified']}")
    print(f"  Already archived: {counts['already']}")
    print(f"  No date         : {undated}")


def self_test():
    """Check the archiving logic in a temporary directory."""
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        source_dir = root / "sync"
        target_dir = root / "archive"
        source_dir.mkdir()

        src = source_dir / "IMG-20260429-WA0031.jpg"
        src.write_bytes(b"content-A")

        # 1. first pass creates the hardlink
        assert archive(src, target_dir) == 'archived'
        dest = target_dir / src.name
        assert dest.exists()
        assert os.path.samefile(src, dest), "target must be the same inode"
        assert src.stat().st_nlink == 2, "hardlink must raise the link count"

        # 2. running again is a no-op (idempotent, does not create _1)
        assert archive(src, target_dir) == 'already'
        assert not (target_dir / "IMG-20260429-WA0031_1.jpg").exists()

        # 3. an independent copy with identical content is unified, not
        #    duplicated (simulates leftovers from the old move-based flow)
        dest.unlink()
        dest.write_bytes(b"content-A")
        assert not os.path.samefile(src, dest)
        assert archive(src, target_dir) == 'unified'
        assert os.path.samefile(src, dest), "unify must relink the inode"
        assert not (target_dir / "IMG-20260429-WA0031_1.jpg").exists()

        # 4. genuinely different content under the same name becomes _1
        dest.unlink()
        dest.write_bytes(b"content-B-different")
        assert archive(src, target_dir) == 'archived'
        alt = target_dir / "IMG-20260429-WA0031_1.jpg"
        assert alt.exists() and os.path.samefile(src, alt)
        assert dest.read_bytes() == b"content-B-different", "must not overwrite"

        # 5. and it is idempotent again from there
        assert archive(src, target_dir) == 'already'
        assert not (target_dir / "IMG-20260429-WA0031_2.jpg").exists()

        # 6. two identical sources with the same name (the same file arrives
        #    via WhatsApp-Downloads and WhatsApp-Images) converge, no ping-pong
        other_dir = root / "sync2"
        other_dir.mkdir()
        src2 = other_dir / src.name
        src2.write_bytes(b"content-A")
        target_2 = root / "archive2"
        assert archive(src, target_2) == 'archived'
        final = target_2 / src.name
        inode_before = final.stat().st_ino
        assert archive(src2, target_2) == 'already', "must not relink an already-hardlinked target"
        assert final.stat().st_ino == inode_before, "target must not flip inode"
        # and stays stable across further runs
        for _ in range(3):
            assert archive(src, target_2) == 'already'
            assert archive(src2, target_2) == 'already'
        assert final.stat().st_ino == inode_before
        assert not (target_2 / "IMG-20260429-WA0031_1.jpg").exists()

        # 7. Syncthing's hidden files are skipped by the collector
        stfolder = source_dir / ".stfolder"
        stfolder.mkdir()
        (stfolder / "marker").write_bytes(b"x")
        assert list(collect_files(source_dir)) == [src]

    print("self-test OK")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    else:
        main(dry_run="--dry-run" in sys.argv)
