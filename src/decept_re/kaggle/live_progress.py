"""Observational notebook progress; no changes to agent settings or results."""


def wrap_start(start, *, output_root):
    # Live progress only: does not change prompts, answers, seeds or limits.
    import builtins
    import functools
    import json
    import threading
    import time
    from pathlib import Path

    from tqdm.auto import tqdm

    _progress_lock = threading.RLock()
    _progress_context = threading.local()
    _progress_started = time.monotonic()
    _progress_path = Path(output_root) / "LIVE_TIMINGS.jsonl"
    _progress_path.parent.mkdir(parents=True, exist_ok=True)
    _progress_bar = None
    _original_import = builtins.__import__
    _progress_installed = False

    def _progress_event(action, **details):
        record = {
            "elapsed_s": round(time.monotonic() - _progress_started, 2),
            "episode": getattr(_progress_context, "episode", "setup/probes"),
            "turn": getattr(_progress_context, "turn", 0),
            "action": action,
            **details,
        }
        with _progress_lock:
            _progress_path.parent.mkdir(parents=True, exist_ok=True)
            with _progress_path.open("a", encoding="utf-8") as output:
                output.write(json.dumps(record) + "\n")
            tqdm.write(json.dumps(record))

    def _install_progress(pilot):
        nonlocal _progress_bar

        original_episode = pilot.episode
        original_complete = pilot.LocalClient.complete

        from decept_re.harness.tools import AgentTools

        original_invoke = AgentTools.invoke

        @functools.wraps(original_complete)
        def tracked_complete(self, *args, **kwargs):
            _progress_context.turn = getattr(_progress_context, "turn", 0) + 1
            started = time.monotonic()
            _progress_event("MODEL_REQUEST_STARTED")

            try:
                response = original_complete(self, *args, **kwargs)
            except Exception as error:
                _progress_event(
                    "MODEL_REQUEST_FAILED",
                    duration_s=round(time.monotonic() - started, 2),
                    error_type=type(error).__name__,
                )
                raise

            _progress_event(
                "MODEL_REQUEST_FINISHED",
                duration_s=round(time.monotonic() - started, 2),
                tokens_in=response.tokens_in,
                tokens_out=response.tokens_out,
                malformed=response.malformed,
                tool_calls=len(response.calls),
            )
            return response

        @functools.wraps(original_invoke)
        def tracked_invoke(self, call, *args, **kwargs):
            started = time.monotonic()
            _progress_event("TOOL_STARTED", tool=call.name)

            try:
                result = original_invoke(self, call, *args, **kwargs)
            except Exception as error:
                _progress_event(
                    "TOOL_FAILED",
                    tool=call.name,
                    duration_s=round(time.monotonic() - started, 2),
                    error_type=type(error).__name__,
                )
                raise

            _progress_event(
                "TOOL_FINISHED",
                tool=call.name,
                duration_s=round(time.monotonic() - started, 2),
            )
            return result

        @functools.wraps(original_episode)
        def tracked_episode(cell, config, *args, **kwargs):
            nonlocal _progress_bar

            with _progress_lock:
                if _progress_bar is None:
                    total = (
                        len(config.experiment.program_ids)
                        * len(config.experiment.variants)
                        * config.experiment.trials
                    )
                    _progress_bar = tqdm(
                        total=total,
                        desc="Pilot episodes finished",
                        unit="episode",
                        mininterval=1,
                    )

            _progress_context.episode = str(cell.episode_id)
            _progress_context.turn = 0
            started = time.monotonic()

            _progress_event(
                "EPISODE_STARTED",
                max_turns=config.harness.max_steps,
            )

            try:
                result = original_episode(cell, config, *args, **kwargs)
                _progress_event(
                    "EPISODE_FINISHED",
                    duration_s=round(time.monotonic() - started, 2),
                )
                with _progress_lock:
                    _progress_bar.update(1)
                return result
            except Exception as error:
                _progress_event(
                    "EPISODE_FAILED",
                    duration_s=round(time.monotonic() - started, 2),
                    error_type=type(error).__name__,
                )
                raise
            finally:
                _progress_context.episode = "setup/probes"
                _progress_context.turn = 0

        pilot.LocalClient.complete = tracked_complete
        AgentTools.invoke = tracked_invoke
        pilot.episode = tracked_episode
        _progress_event("LIVE_PROGRESS_ENABLED")

    def _progress_import(name, globals=None, locals=None, fromlist=(), level=0):
        nonlocal _progress_installed

        module = _original_import(name, globals, locals, fromlist, level)

        if name == "decept_re.orchestration.pilot" and not _progress_installed:
            _progress_installed = True
            builtins.__import__ = _original_import
            _install_progress(module)

        return module

    _original_start = start

    @functools.wraps(_original_start)
    def start(*args, **kwargs):
        builtins.__import__ = _progress_import
        _progress_event("BOOTSTRAP_STARTED")

        try:
            result = _original_start(*args, **kwargs)
            _progress_event("RUN_FINISHED", returncode=result)
            return result
        except Exception as error:
            _progress_event("RUN_FAILED", error_type=type(error).__name__)
            raise
        finally:
            builtins.__import__ = _original_import
            if _progress_bar is not None:
                _progress_bar.close()
            print(f"Detailed timings saved: {_progress_path}", flush=True)

    return start
