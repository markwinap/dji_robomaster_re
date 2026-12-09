# 20 — Android app RE (moved)

This file was planned as the write-up of the APK RE session (cancelled agent
`ses_daf3428b0ffdGij09IOElwIa0v`, see NOTES/22 §handoff). The work landed elsewhere:

- **Census + attributed commands** (112 attributed pairs, 1645-pair key-shaped census of
  `libunitybridge.so`, the `v & 0xFF == 0x01` wire-encoding rule verified on-arm):
  [`23_app_command_extraction.md`](23_app_command_extraction.md) §3 and
  [`24_complete_extraction_summary.md`](24_complete_extraction_summary.md) §2.
- **Outputs**: `out/apk_re/app_commands.json`, `out/apk_re/metadata_*.txt`.
- **Unnamed-pair attribution pass** (`02/e4`, `3f/03`, `3f/0e`, `07/3f`):
  [`18_app_command_table.md`](18_app_command_table.md) §5.1.
- **Tooling**: `tools/il2cpp_meta.py` (works on this APK: metadata v24.2, header 0x108).

APK extracted under `android_apk/` (gitignored).