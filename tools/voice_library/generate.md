# Generating Inky's voice library

The library is generated once, with the ElevenLabs MCP tools, and shipped as mp3 files. At runtime
nothing touches the internet.

Voice: **Posh Josh**, `NXaTw4ifg0LAguvKuIwZ`. Model: `eleven_v4` (audio tags like `[deadpan]`).
Cost: about 0.5 credits per prompt character, tags included.

## Steps

1. Edit `lines.py` (add or change lines), then `python tools/voice_library/lines.py`. It refuses
   duplicate ids and duplicate subtitle texts, and prints the credit estimate.
2. `python tools/voice_library/batches.py <dir> --size 80` writes `batchNN.json` files with only the
   clips that have no mp3 yet, demo-critical lines first.
3. For each batch, in chunks of about 6 clips:
   - `creative_generate_speech` once per clip: `prompt` exactly as in the batch, `model_id` `eleven_v4`,
     `voice_id` `NXaTw4ifg0LAguvKuIwZ`, `generations_count` 1, and the same `flow_id` for all.
   - `creative_get_flow_run_status` with the chunk's session ids until `all_completed` or `has_failures`.
   - `python tools/voice_library/record.py tools/voice_library/generated/<batch>.jsonl --id <id> --gen <generation id> --session <session id> --status completed --credits <credits> --url '<media url>'`
     (repeat the `--id ...` group per clip). It logs the generation and downloads and checks the mp3.
   - A failed generation: record it with `--status failed` and move on. **Never call generate again
     to retry**: every call is charged.
4. Check `account_get_usage` before and after each batch.
5. `python tools/voice_library/build_index.py` writes `assets/voice/posh_josh/index.json` from
   `lines.json` plus the mp3s on disk (with durations from `afinfo`), and `docs/voice-library.html`.
