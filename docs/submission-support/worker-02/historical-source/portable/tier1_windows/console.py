"""Console formatting only; complete progress records remain unchanged on disk."""
from tier1_view import tail_lines, clean, fmt_event as original_fmt_event, QUIET as original_quiet
QUIET=original_quiet | {
    'VM_PARK_CONTROL_STARTED','VM_PARK_STOP_STARTED','VM_PARK_VERIFY_STARTED',
    'VM_PARK_SAVE_FINISHED','VM_RESTORE_QMP_WAIT','VM_RESTORE_QMP_READY',
    'VM_RESTORE_LOAD_STARTED','VM_RESTORE_LOAD_FINISHED','VM_RESTORE_READY',
}

def fmt_event(row):
    name=row.get('event','')
    if name.startswith('VM_'):
        keys=('role','attempt','remaining_startup_s','park_stage','park_elapsed_s','error_type','reason','pid')
        detail=' '.join(f'{k}={clean(row[k],48)}' for k in keys if row.get(k) is not None)
        return f"{row.get('elapsed_s',0):>8.0f}s | {clean(row.get('stage',''),16):<16} | {name} {detail}"
    return original_fmt_event(row)
