"""New model uses its own pinned text tokenizer. Other models unchanged."""
from pathlib import Path

def counters(inputs,spec,entry):
    if entry['model_id']=='nvidia/nemotron-3.5-super-vl-120b-a12b':
        from scripts.nim_token_counter import TokenCounter
        counter=TokenCounter((Path(inputs)/'data/nemotron-super35-tokenizer/tokenizer.zip').read_bytes())
        if counter.provenance!=entry['tokenizer']:raise ValueError('Super3.5 tokenizer provenance mismatch')
        return counter
    from serving_validation import counters as original
    return original(inputs,spec,entry)
