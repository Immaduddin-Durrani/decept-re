# %% [markdown]
# Combined NB00 -> NB01 -> real walking episode -> NB02.
# Input: checksummed source snapshot, fresh approved quota, exact two T4s.
# Output: schema-v1 VM/model gates, results/transcripts, Tier 0 calibration report.
# The launcher supplies the approved launch record; no credentials in this file.

# %%
from decept_re.orchestration.pilot import run


def main(approved_launch_record):
    return run(approved_launch_record)
