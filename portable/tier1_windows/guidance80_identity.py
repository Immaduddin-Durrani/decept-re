"""Explicit provider-name mapping approved by the user on 24 November 2026."""
REQUESTED_MODEL = "nvidia/nemotron-3.5-super-vl-120b-a12b"
REPORTED_MODEL = "private/nvidia/nemotron-3.5-super-120b-a12b"


def matches_requested_model(reported_models):
    """Require one exact approved name; retain the raw reported identity."""
    return reported_models in ([REQUESTED_MODEL], [REPORTED_MODEL])
