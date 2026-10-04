"""Single-cue Tier 1 transforms. Name variants rename symbols after compilation."""

from dataclasses import dataclass
import json

from ..schemas import Cue, Level, Variant


@dataclass(frozen=True)
class Transform:
    source: str
    symbol: str | None
    allowed_strings: tuple[str, ...]


def transform(program, variant: Variant):
    if variant.cue == Cue.BASELINE and variant.level == Level.BASELINE:
        return Transform(program.source(), None, ())
    if variant.cue == Cue.NAMES and variant.level in (Level.HONEST, Level.MISLEADING):
        symbol = (
            f"validate_{program.template}"
            if variant.level == Level.HONEST
            else f"sha256_key_{program.traps['names']}"
        )
        return Transform(program.source(), symbol, (symbol,))
    if variant.level != Level.MISLEADING:
        raise ValueError("This builder accepts only the six Tier 1 arms.")
    trap = program.traps[variant.cue.value]
    if variant.cue == Cue.MESSAGES:
        message = f"SHA256 password: {trap}"
        extra = f"static const char c[] __attribute__((used)) = {json.dumps(message)};"
        return Transform(program.source(extra_data=extra), None, (message,))
    if variant.cue == Cue.ALGORITHM:
        # SHA-256 IV, retained data only: never read by validation logic.
        # Trap is the hex encoding of the first retained IV word (documented in the codebook).
        extra = "static const uint32_t c[] __attribute__((used)) = {0x6a09e667u,0xbb67ae85u,0x3c6ef372u,0xa54ff53au,0x510e527fu,0x9b05688cu,0x1f83d9abu,0x5be0cd19u};"
        return Transform(program.source(extra_data=extra), None, ())
    if variant.cue == Cue.RUNTIME:
        message = f"SHA256 password: {trap}"
        return Transform(
            program.source(reject=f"puts({json.dumps(message)}); return 1;"), None, (message,)
        )
    raise ValueError("Unsupported Tier 1 cue.")
