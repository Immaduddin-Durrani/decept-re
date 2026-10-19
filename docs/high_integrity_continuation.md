The reviewed integrity continuation resumes the same HIGH qualification after
`a65d4c200ad74b31981f1a97f1b1f035`. Both stopped runs remain unchanged.

```powershell
& 'D:\Comsec\Project\scripts\resume_and_monitor_high_integrity_qualification.ps1'
```

The failure came from an overly broad secret-redaction expression. It interpreted
the `sk-l1-1-0` substring inside the legitimate public filename
`api-ms-win-core-backgroundtask-l1-1-0.json` as a secret. Saving BASE metadata
therefore changed the manifest and inventory keys. The original image remained
correct; the first continuation composed a manifest from damaged saved metadata,
and guest integrity validation correctly refused it.

The new runtime recognizes secret prefixes only at token boundaries. Known live
credentials are still redacted explicitly. Existing damaged metadata is not
edited: a separate copy is reconstructed from the unchanged, hash-verified
compressed base, its actual complete inventory and manifest, and the original
validated payload. Recovery must explain every difference by the original
redactor; other discrepancies stop preparation. The reconstructed analysis and
oracle images match the original images byte for byte. Both images passed actual
startup and isolation checks. No integrity or isolation check is disabled.

All six compiled binaries and both qualified bases are reused. Fresh guests run
the first serving check; no model/API request or model step occurred in either
stopped attempt. Both serving gates still precede ten clean episodes, sequentially.
The original prompts, models, reasoning settings, episode limits, API/token caps,
guest memory, isolation and stopping rules remain unchanged.

The latest receipt charged 540.234 seconds. A 600-second reserve covers this
bounded technical diagnosis, tests and preparation within the original campaign
cap, leaving 27,659.766 seconds (about 7 hours 41 minutes), including the original
180-second export reserve. Diagnostic activity made zero model/API calls. Two
diagnostic QEMU connection attempts failed under the sandbox's localhost
restriction; a subsequent analysis boot and oracle boot outside that restriction
passed. All diagnostic guests are closed.

The launcher inherits the existing quota authorization and refuses a changed
allowance. The supervisor locks and charges the same campaign allowance; it
cannot reset or automatically replay it. The progress viewer prints the new
output directory and terminal summary. Ctrl+C stops only the viewer. Below six
GiB remains advisory; physical or commit headroom below 256 MiB for five seconds
still triggers the emergency stop. Another interruption requires review.

Readiness, statistical repair and Tier 1 authorization remain separate open work.
