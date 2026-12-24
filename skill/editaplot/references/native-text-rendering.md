# Native editable text and unwanted overbars

Read this when creating an editable OPJU, when plain labels acquire horizontal bars, or when
the user sees image/size properties instead of Origin's Text properties dialog.

## Preserve the requested editing experience

- Keep titles, axis titles, legends and annotations as native Origin text objects. Keep real
  tick labels on their axes so changing a range updates their numbers. Use Origin rich-text
  escapes for subscripts/superscripts, not Matplotlib math strings in native text.
- Do not silently replace text with SVG/glyph outlines, PNG, EMF, or another image object.
  Hidden source text plus visible outlines does **not** satisfy directly editable text.
  Outline text is appropriate only when explicitly requested by the user.
- Test at least one native label by editing it, reading it back, and restoring it. A native
  legend should reference the real plot samples and be editable in one Text/Legend dialog.
- A text renderer fault is separate from Automation activation failure. Keep doctor, session
  ownership, scientific mapping and smoke gates; never change scientific values to improve output.

## Diagnose before changing formatting

1. Confirm the real Origin build. Plain native text with no `\ab(...)` should not have a bar.
   Compare a minimal plain label and the affected project. Do not assume font corruption or a
   license problem merely from a similar forum post.
2. If COM output has bars, reopen the **same** OPJU in a separately launched ordinary Origin
   process and export it using that process's embedded Python. Compare the two exports.
3. On Origin 2024 / 2024 SR1 (verified on numeric `@V=10.100178`, product build `10.1.0.178`),
   this comparison reproduced overbars under external COM and clean native text under standalone
   embedded-Python execution. On **any Origin 2024 (`10.1.x`) installation** (or any build where
   COM exports show unwanted overbars), proactively use dedicated standalone execution for final
   native-text save/export instead of delivering COM exports:
   - **Custom/scripted figures (preferred single-pass route)**: use `scripts/launch_standalone_worker.py`
     so table creation, plotting, text edit/readback verification, OPJU save/reopen, and image export
     all run inside one dedicated standalone Origin process (avoiding COM export altogether).
   - **Built-in `editaplot.cmd render` templates (post-render recovery)**: run `scripts/launch_standalone_export.py`
     with `scripts/standalone_origin_export.py` immediately after render to reopen and re-export
     clean native text without overbars.
   Other Origin versions (such as 2024b+) remain capability-gated and still require visual overbar
   inspection; do not assume a passing COM smoke guarantees clean text rendering.

## Bounded standalone save/export recovery

This is an allowed **post-render recovery**, not a way around failed COM activation or approval.
The normal smoke must already have passed. Release the active owned render worker before
starting the launcher. The launcher holds the runtime's existing Origin job slot for the entire
standalone process, preventing a queued render from racing this recovery. Do not invoke the
embedded worker directly: the launcher writes a one-use PID/config-hash receipt that the worker
checks before opening any project or allowing itself to close a process.
The receipt is published atomically; the worker waits at most 15 seconds for it. The config
filename must be exactly `standalone-export-config.json`. If receipt publication or worker
startup fails, the launcher requests normal window closure only for its own child PID. If this
does not finish, report that PID and stop recovery; never force-kill, bypass a dialog or relaunch.

Use the official command-line entry point to create a new dedicated process, then run embedded
Python there. Do not attach to, reset, hide or close the user's existing Origin session. Do not
modify Origin installation, registration, license, global themes, fonts, or application settings.
An exact-command sandbox/current-user approval handoff still applies to launching the process.
Only the owned dedicated process may execute `doc -s;exit;`. Keep diagnostics on failure and do
not hard-kill a timed-out process or keep launching duplicates.

1. Make a fresh output folder inside the active working directory (never inside the read-only
   source data folder) and write `standalone-export-config.json` there:

   ```json
   {
     "dedicated_standalone_process": true,
     "source_project": "C:\\data\\existing_native_text.opju",
     "result_name": "result.opju",
     "graphs": ["BulkTrend"],
     "width_px": 2400,
     "edit_test": {"graph": "BulkTrend", "layer": 2, "name": "PeakAnnotation"}
   }
   ```

   Use actual graph short names and a native text object read from this project. Layer indexes
   are one-based. Omit `graphs` to export all graph pages; omit `edit_test` only if another
   explicit native-text edit/readback test has already been recorded. The helper does not
   convert old outlined labels back into text: restore native objects first and verify layout.

2. Launch through the agent's command tool in the verified interactive user context, for example:

   ```powershell
   & '<managed Python.exe>' '<skill folder>\scripts\launch_standalone_export.py' --engine-home '<detected engine_home>' --origin-exe '<detected Origin64.exe>' --config 'C:\data\delivery\standalone-export-config.json'
   ```

   The launcher copies its embedded worker into the new output folder. It uses Origin's official
   `-h -rs run -pyf "<worker>";` startup syntax without COM. This is not a new `editaplot.cmd`
   command. Use the detected paths. Do not ask the user to paste commands into a terminal. Poll with
   bounded waits and communicate progress; process launch alone is never success.

3. The worker refuses a wrong/reused process receipt, external `op.oext` mode, source overwrite, an existing target project,
   and overwriting reviewed exports. It saves/reopens the new OPJU, compares worksheet hashes,
   graph bindings, axis/geometry/text state, and exports PNG/PDF/TIF inside the same standalone
   process. `standalone-verify.json` records evidence; errors go to `standalone-error.json`.
4. Inspect the final PNG/TIF for bars, clipping and native text placement; inspect PDF text/fonts
   where required. Set visual QA to passed only after inspection. Link the standalone report and
   output paths from the normal delivery report. Existing template verification remains required.
   Complete normal runtime verification before this final rendering step; apply final project
   readbacks and template checks to the reopened standalone output. Do not overwrite the clean
   final exports by running another COM export afterwards.

## Bundled Python compatibility

Origin's bundled `originpro` may differ from the external managed package. Origin 2024's bundled
`axis('y2')` raised `KeyError`; use `layer.get_float('y2.from')`, `.to`, `.inc` as needed.
Use `label.text` for embedded Python, rather than assuming external-only object methods exist.
Normalize CRLF/LF when comparing text content. Do not install packages into Origin to repair this.
`layer.y.showLabels` is a bit mask: 1=left, 2=right, 3=both. Verify both sides visually.

## Other valid remedies

- For ordinary editing, open the OPJU directly in standalone Origin and export there. On the
  reproduced fault, no label formatting repair was needed after changing execution context.
- Origin support reported that upgrading affected installations from 2024 to 2024b resolved
  matching embedded-text cases. An upgrade is a separate user-managed software change; never
  install or update Origin as part of plotting. Use the official account/installer, not expired
  forum download links, and re-run smoke plus a native-text export check after upgrading.
- For Office reports, a verified PNG/PDF avoids activating an OLE editing session. Keep the OPJU
  separately for editing; this does not replace the user's editable Origin deliverable.

## Primary sources

- [Origin support: Lines appear above any text](https://my.originlab.com/forum/topic.asp?TOPIC_ID=48427)
- [Official command-line startup](https://docs.originlab.com/origin-help/startup-adjustbycomline/)
- [Official native text properties](https://docs.originlab.com/origin-help/textob-prop-text-tab/)
