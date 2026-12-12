from pathlib import PurePosixPath

from unidiff import PatchSet
from unidiff.errors import UnidiffParseError


def safe_path(value):
    if value.startswith(("a/", "b/")):
        value = value[2:]

    path = PurePosixPath(value)
    if (
        not value
        or path.is_absolute()
        or ".." in path.parts
        or "\\" in value
        or "\x00" in value
        or ":" in value
    ):
        raise ValueError("Unsupported file path in diff.")

    return str(path)


def parse_diff(text):
    try:
        patch = PatchSet(text)
    except UnidiffParseError as error:
        raise ValueError("Malformed unified diff.") from error

    if not patch:
        raise ValueError("No file changes found.")
    if len(patch) > 30:
        raise ValueError("A review supports at most 30 files.")

    files = []
    seen = set()
    total_changed = 0

    for changed_file in patch:
        if changed_file.is_binary_file:
            raise ValueError("Binary patches are not supported.")
        if not changed_file:
            raise ValueError("Each file must contain a text hunk.")

        # Use the target filename for renamed/new files.
        raw_path = (
            changed_file.source_file
            if changed_file.target_file == "/dev/null"
            else changed_file.target_file
        )
        path = safe_path(raw_path)

        if path in seen:
            raise ValueError("Duplicate file sections are not supported.")
        seen.add(path)

        added_lines = []
        for hunk in changed_file:
            for line in hunk:
                if line.is_added:
                    added_lines.append({
                        "line": line.target_line_no,
                        "text": line.value.rstrip("\r\n"),
                    })

        total_changed += changed_file.added + changed_file.removed
        if total_changed > 3000:
            raise ValueError("A review supports at most 3,000 changed lines.")

        files.append({
            "path": path,
            "added": changed_file.added,
            "removed": changed_file.removed,
            "added_lines": added_lines,
        })

    return {
        "file_count": len(files),
        "changed_lines": total_changed,
        "files": files,
    }
