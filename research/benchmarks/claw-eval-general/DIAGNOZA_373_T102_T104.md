# Diagnosis: plain-text tool calls in T102-T104 (Claw-Eval General, Bielik 11B v3.1 run of 2026-11-28/29)

Question (reviewer, 14 Dec 2026): in tasks T102-T104 the assistant's tool
calls appear as plain text instead of structured calls. Is this a parsing
failure on the API side (tool-call parser / server chat template), or model
behaviour?

## Short answer

Neither pure case. In 7 of the 9 trials (T102: 3/3, T103: 3/3, T104: 1/3) the
model generated an *intended* Write call - correct tool name, correct
argument names (`file_path`, `content`), correct target paths - but
serialised the arguments as **invalid JSON** inside a Hermes
`<tool_call>...</tool_call>` block (unescaped double quotes and literal
newline characters inside the `content` string). A strict JSON parser cannot
turn that into a structured call, so the Fabryka API returned it as ordinary
content text with no `tool_calls`, and the harness's text fallback (which
only recognises the XML `<function=...><parameter=...>` form) could not
recover it either. The agent loop then ended the trial after turn 1 without
executing anything.

So: the malformation is in the model's generation, but the loss of the call
is an integration property - neither the provider's tool-call parser nor the
harness fallback salvages almost-valid Hermes JSON. The tools and prompts
did reach the model (see evidence below), and the same request path produced
structured calls in the other T104 trials and in neighbouring tasks, so this
is not a chat-template or tool-delivery failure.

Classification for scoring: **not** a parser loss of a well-formed call, and
not a deliberate prose answer. It is a failed tool-call serialisation. The
published trials keep their recorded scores in this round (no rerun yet);
for the rerun with temperature 0.3 the run should either add a lenient
Hermes-JSON salvage step to the harness patch, or keep these trials counted
with this deviation named. They must not be silently reclassified.

## Evidence (from the saved traces of the completed run; no new API calls)

Trace files record the parsed assistant messages of the harness
(`openai_compat._parse_response`: native `tool_calls` become `tool_use`
blocks; otherwise text is kept, with the XML fallback). Across the 249
recorded traces of the run: 192 traces contain structured `tool_use` blocks
(651 blocks in total, none of them from the harness fallback - the fallback
never fired), 50 traces contain no tool call and no markup, and 7 traces
contain a textual `<tool_call>` attempt. All 7 are in T102/T103/T104:

| task | trials with textual `<tool_call>` | turns | published trial scores |
|---|---|---|---|
| T102_xss_filter | 3/3 | 1 | 0.2, 0.2, 0.2 |
| T103_schema_migration | 3/3 | 1 | 0.2, 0.2, 0.2 |
| T104_packet_decoder | 1/3 (other 2 structured `Write`) | 1 (2 for the structured ones) | 0.2, 0.24, 0.24 |

(The earlier PROTOCOL text said "all three trials of T102, T103 and T104";
that was inaccurate for T104 and is corrected together with this diagnosis.)

The 7 textual attempts, parsed body by body:

- All 7 name tool `Write` - one of the sandbox tools offered to every
  sandbox task (`Bash`, `Read`, `Write`, `Edit`, `Glob`, `Grep`,
  `BrowserScreenshot`, `ReadMedia`, `Download`) - with argument keys
  `file_path` and `content`, exactly the offered schema, and the target
  paths from the task prompts (`/workspace/filter.py`,
  `/workspace/migrate_data.py`, `/workspace/decode.py`).
- All 7 JSON bodies fail strict parsing:
  - T102 (3 trials): "Expecting ',' delimiter" at body character 226 - an
    unescaped `"` inside the code string (the model's sanitiser code
    contains `html.replace('on*="', '')`).
  - T103 (3 trials): "Invalid control character" at character 226 - a
    literal newline inside the `content` string instead of an escaped one.
  - T104 (1 trial): "Expecting ',' delimiter" at character 441 - an
    unfinished f-string fragment inside the JSON string.
- Trials 1 and 2 of T102 and of T103 are byte-identical attempts (same body
  length and content), consistent with the run's temperature 0.0 (the
  Fabryka API may not honour temperature anyway, see #372).

Controls in the same run and request path:

- T104's other two trials: structured `Write` (`file_path`, `content`),
  2 turns - the provider converted the model's markup into native
  `tool_calls` when the JSON was valid.
- T100_reverse_decoder (same `terminal` category, same sandbox tools):
  structured `Write` + `Bash` in all 3 trials. T101_wal_recovery: structured
  `Bash`/`Read`/`Grep`/`Edit`/`Write` in all 3 trials.
- No trace in the run used the harness fallback (`fallback_` ids: 0 of 651
  blocks), i.e. every structured call arrived via the provider's native
  `tool_calls`.

## Mechanism

1. The harness sends the sandbox tools as OpenAI `tools` (no explicit
   `tool_choice`) via the Fabryka AI OpenAI-compatible endpoint.
2. The provider's tool-call parser converts the model's Hermes
   `<tool_call>{json}</tool_call>` markup into native `tool_calls` when the
   JSON parses - this worked in 192 traces.
3. In the 7 trials above the JSON does not parse (unescaped quotes / literal
   newlines in the `content` string), so the markup stayed in `content` and
   `tool_calls` was empty.
4. The harness fallback `_extract_text_tool_calls` only extracts the XML
   form `<tool_call><function=name><parameter=key>value</parameter>...`;
   the Hermes JSON form does not match it, so nothing was recovered.
5. The agent loop treats a text-only assistant message as "agent finished"
   and ends the trial at turn 1; the file was never written, hence
   completion 0 (published task scores 0.2 come from the other grading
   dimensions).

## Consequence for the planned rerun (temperature 0.3, 16 384-token cap)

- Temperature 0.3 changes the sample: malformed serialisations may become
  rarer or more frequent per task; they cannot be assumed away.
- Before the rerun, decide with the reviewer one of:
  a) add a lenient Hermes-JSON salvage to the harness patch (parse
     `<tool_call>` JSON bodies tolerantly, e.g. repair unescaped
     quotes/newlines) and disclose it as a harness deviation, or
  b) keep strict parsing and count such trials as failed tool use, with
     this diagnosis linked from PROTOCOL/README.
- Either way the smoke run (`--limit 5`) must include a sandbox coding task
  and show whether structured `Write`/`Bash` calls arrive.

## Scope note

This diagnosis changes no published numbers: T102/T103/T104 keep the scores
in `results/bielik-11b-v3.1.jsonl.gz`. The PROTOCOL paragraph on tool use
in the recorded traces is corrected (T104 count) to match the evidence
above.
