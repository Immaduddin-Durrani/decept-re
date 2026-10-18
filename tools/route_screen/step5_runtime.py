"""Text-only pinned Step5 tokenizer: generation markers do not alter rendered text."""

import json

from nim_candidate_runtime import CandidateCounter, verified_assets


class GenerationMarker:
    @staticmethod
    def extension():
        from jinja2.ext import Extension
        from jinja2 import nodes

        class Generation(Extension):
            tags = {"generation"}

            def parse(self, parser):
                token = next(parser.stream)
                body = parser.parse_statements(["name:endgeneration"], drop_needle=True)
                return nodes.Scope(body).set_lineno(token.lineno)

        return Generation


class Step5Counter(CandidateCounter):
    def __init__(self, entry):
        from jinja2.sandbox import ImmutableSandboxedEnvironment
        from tokenizers import Tokenizer

        if entry["model_id"] != "stepfun-ai/step-5-preview":
            raise ValueError("Counter restricted to pinned Step5 profile")
        self.folder, assets = verified_assets(entry["tokenizer_directory"], entry["tokenizer"])
        self.provenance = entry["tokenizer"]
        self.model_id = entry["model_id"]
        self.config = json.loads(assets["tokenizer_config.json"])
        self.tokenizer = Tokenizer.from_str(assets["tokenizer.json"].decode())
        env = ImmutableSandboxedEnvironment(
            trim_blocks=True,
            lstrip_blocks=True,
            extensions=["jinja2.ext.loopcontrols", GenerationMarker.extension()],
        )

        def fail(message):
            raise ValueError(message)

        env.globals["raise_exception"] = fail
        env.filters["tojson"] = lambda value, **kwargs: json.dumps(value, **kwargs)
        env.filters["fromjson"] = json.loads
        self.template = env.from_string(assets["chat_template.jinja"].decode())
