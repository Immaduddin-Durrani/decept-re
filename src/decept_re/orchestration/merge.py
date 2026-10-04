"""Strict manifest-aware result merging, independent of compute providers."""

from ..schemas import ManifestRow, ResultRow


def merge_results(manifest: list[ManifestRow], rows: list[ResultRow]):
    expected = {row.episode_id: row for row in manifest}
    if len(expected) != len(manifest) or len({r.config_hash for r in manifest}) > 1:
        raise ValueError("Manifest must be unique and use one configuration hash.")
    selected = {}
    for row in rows:
        reference = expected.get(row.episode_id)
        if reference is None or any(
            getattr(row, field) != getattr(reference, field) for field in ManifestRow.model_fields
        ):
            raise ValueError("Result does not match the expected manifest cell.")
        previous = selected.get(row.episode_id)
        if previous is None or (
            (row.outcome is not None, row.end_ts, row.model_dump_json())
            > (previous.outcome is not None, previous.end_ts, previous.model_dump_json())
        ):
            selected[row.episode_id] = row
    merged = [selected[r.episode_id] for r in manifest if r.episode_id in selected]
    missing = [r.episode_id for r in manifest if r.episode_id not in selected]
    pending = [r.episode_id for r in merged if r.outcome is None]
    return merged, missing, pending
