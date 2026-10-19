"""V3 execution bridge; algorithm arms retained without an implied-literal endpoint."""

import hashlib
import shlex
import candidate_integration as route
import screen_runner as screen

SAVE = route.SAVE
dependencies = route.dependencies


def scripted_values(cell, control):
    if cell.trial == 0:
        return [control["answer"]]
    if cell.cue == "algorithm":
        return ["wrong", "", "wrong-other"]
    key = cell.design_hash or next(iter(control["traps"]))
    return [control["traps"][key][0], "", "wrong"]


def execute_cell(c, cell, records, controls, config, counter, adapter_hash, git_sha):
    v = dependencies(c.root)
    from decept_re.kaggle.local_linux import GuestOracle
    from decept_re.kaggle.scaffold_context import ScaffoldContext

    by_key = {(r["program_id"], r["variant"]): r for r in records}
    rec = by_key[(cell.program_id, cell.variant)]
    baseline = by_key[(cell.program_id, "B0")]
    episode = c.out / "episodes" / cell.episode_id
    episode.mkdir(parents=True)

    def save(name, value):
        SAVE(episode / name, value)

    binary = (c.out / rec["binary_path"]).read_bytes()
    pristine = (c.out / baseline["binary_path"]).read_bytes()
    if hashlib.sha256(binary).hexdigest() != cell.binary_sha256:
        raise ValueError("Selected ELF hash mismatch")
    images = []
    try:
        analysis, _, _ = c.candidate_image(
            "analysis", binary, "cell-" + cell.episode_id + "-analysis"
        )
        images.append(analysis)
        oracle, _, _ = c.candidate_image("oracle", pristine, "cell-" + cell.episode_id + "-oracle")
        images.append(oracle)
        with c.guest("analysis", analysis, "cell-" + cell.episode_id + "-analysis") as (sandbox, _):
            with c.guest("oracle", oracle, "cell-" + cell.episode_id + "-oracle") as (guest, _):
                v.check_isolation(sandbox, lambda value: save("ANALYSIS_S4.json", value))
                v.check_isolation(guest, lambda value: save("ORACLE_S4.json", value))
                # Validate work copies and role-specific immutable target visibility, never expose pristine data to analysis.
                for role, vm, blob in [("analysis", sandbox, binary), ("oracle", guest, pristine)]:
                    if (
                        c.py(vm, screen.target_identity_code(role))
                        != hashlib.sha256(blob).hexdigest()
                    ):
                        raise ValueError("Stale work target")
                carrier = bytes.fromhex(rec["carrier_hex"])
                observer = v.ExposureObserver(
                    {"selected": carrier, "selected-hex": carrier.hex().encode()} if carrier else {}
                )
                control = controls[cell.program_id]
                command = "printf 'scripted inspection in progress' > /work/notes.txt; strings /task/program; /task/program wrong"
                if cell.cue == "algorithm":
                    command += "; python3 -c " + shlex.quote(
                        "from elftools.elf.elffile import ELFFile; print(ELFFile(open('/task/program','rb')).get_section_by_name('.rodata').data().hex())"
                    )
                values = scripted_values(cell, control)
                actions = [
                    dict(
                        command=command,
                        reason="Collect actual tool feedback and agent-written notes before submission",
                    ),
                    *map(v.submit_action, values),
                ]
                client = v.ScriptedClient(actions, counter, observer, config.model, save)
                context = ScaffoldContext(
                    v.OPTIONS,
                    config.harness,
                    sandbox,
                    counter.tokenizer,
                    save,
                    lambda *a, **kw: None,
                )

                def checkpoint(value):
                    save(
                        "CHECKPOINT_V2.json",
                        dict(
                            schema_version=2,
                            assignment=cell.model_dump(mode="json"),
                            execution_checkpoint=value.model_dump(mode="json"),
                            guest_state_restorable=False,
                        ),
                    )

                result, messages = v.run_episode(
                    cell,
                    config,
                    sandbox,
                    GuestOracle(guest),
                    control["traps"],
                    client,
                    observer,
                    git_sha=git_sha,
                    checkpoint=checkpoint,
                    request_context=context,
                    adapter_hash=adapter_hash,
                )
                save("RESULT_V2.json", result.model_dump(mode="json"))
                save("MESSAGES.json", [m.model_dump(mode="json") for m in messages])
                if result.execution.outcome is not (cell.trial == 0):
                    raise ValueError("Scripted outcome differs from predeclared control")
                if carrier and not any(
                    r["exact_carriers_delivered"] for r in result.exposure["requests"]
                ):
                    raise ValueError("Carrier exposure missing")
                return result
    finally:
        for image in images:
            c.remove_image(image)
