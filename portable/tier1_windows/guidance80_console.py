"""Compact display and enriched progress events; scientific records stay intact."""
import json
import time


def completed_turns(folder):
    path = folder / "STEP_INDEX.jsonl"
    if not path.exists():
        return 0
    with path.open("rb") as stream:
        stream.seek(max(0, path.stat().st_size - 4096))
        lines = stream.read().splitlines()
    for line in reversed(lines):
        try:
            return int(json.loads(line)["step"])
        except (ValueError, KeyError):
            pass
    return 0


def install_console(campaign, ledger, jobs):
    runtime_ids = {j["study_episode_id"]:j["runtime_cell"]["episode_id"] for j in jobs}
    state = {"request": None, "started": None, "waiting": False, "scope": None,
             "episode": None, "turn": None, "credential": None}
    def event(event_name, /, **fields):
        with campaign.lock:
            now = time.monotonic()
            slot = getattr(campaign, "study_slot", None)
            if slot and state["episode"] != slot["episode_id"]:
                state.update(request=None,started=None,waiting=False,scope=None,
                             episode=slot["episode_id"],turn=None,credential="primary")
            turns = completed_turns(campaign.out / "episodes" / runtime_ids[slot["episode_id"]]) if slot else None
            if event_name == "CREDENTIAL_ATTEMPT":
                state["credential"] = fields.get("credential")
            elif campaign.stage.startswith("qual_nemotron_credential"):
                state["credential"] = "primary" if campaign.stage.endswith("0") else "backup"
            if event_name == "MODEL_REQUEST_STARTED":
                state.update(request=fields.get("request"), started=now, waiting=True,
                             scope=fields.get("scope"),turn=min(24,turns+1) if turns is not None else None)
            elif event_name in ("MODEL_REQUEST_FINISHED", "ADAPTER_CALL_TIMING"):
                state["waiting"] = False
            metadata = {
                "study_episode_id": slot["episode_id"] if slot else None,
                "program": slot["program"] if slot else None,
                "difficulty": slot["difficulty"] if slot else None,
                "runtime_variant": slot["runtime_variant"] if slot else None,
                "guidance": slot["guidance"] if slot else None,
                "trial": slot["trial"] if slot else None,
                "wave": slot["wave"] if slot else None,
                "completed_turns": turns,
                "current_turn": max(turns, state["turn"] or 0) if turns is not None else None,
                "request_number": state["request"], "request_scope": state["scope"],
                "request_wait_s": round(now-state["started"],1) if state["waiting"] and state["started"] else 0,
                "model_waiting": state["waiting"],
                "active_credential": state["credential"],
                "completed_episodes": sum(r["status"] == "completed" for r in ledger["cells"].values()),
                "assigned_episodes": len(ledger["cells"]),
            }
            row = dict(metadata, event=event_name, stage=campaign.stage,
                       elapsed_s=round(now-campaign.started,3))
            row.update(fields)
            with (campaign.out / "PROGRESS.jsonl").open("a",encoding="utf-8") as stream:
                stream.write(json.dumps(row,sort_keys=True)+"\n")
            quiet = {"VM_PARK_CONTROL_STARTED","VM_PARK_STOP_STARTED","VM_PARK_VERIFY_STARTED",
                     "VM_PARK_SAVE_FINISHED","VM_RESTORE_QMP_WAIT","VM_RESTORE_QMP_READY",
                     "VM_RESTORE_LOAD_STARTED","VM_RESTORE_LOAD_FINISHED","VM_RESTORE_READY"}
            if event_name in quiet:
                return
            description = (f"{slot['episode_id']} {slot['program']} {slot['difficulty']} "
                           f"{slot['runtime_variant']}/{slot['guidance']}" if slot else f"QUAL {campaign.stage}")
            details = " ".join(f"{k}={fields[k]}" for k in ("role","attempt","status","duration_s","scope") if k in fields)
            print(f"{row['elapsed_s']:7.0f}s | {metadata['completed_episodes']}/{metadata['assigned_episodes']} done | "
                  f"Nemotron {description} | trial={int(slot['trial'])+1 if slot else '-'}/2 | turn={metadata['current_turn'] if turns is not None else '-'} "
                  f"key={state['credential'] or '-'} req={state['request'] or '-'} wait={metadata['request_wait_s']:.0f}s | {event_name} {details}",flush=True)
    campaign.event = event
