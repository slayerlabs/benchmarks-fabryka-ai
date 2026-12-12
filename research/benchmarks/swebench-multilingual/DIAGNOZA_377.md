# Diagnosis: 0/299 in SWE-bench Multilingual - tool use in the recorded run

Question: is the 0.0% result (0/299 scored) a model result, or an artifact of
our agent configuration? Evidence below comes from the committed per-task
file `results/bielik-11b-v3.1.jsonl.gz` (fields `output` and `tool_calls` per
trial), counted with a local script over the committed artifact. Raw Harbor
trajectories of this run are not in the repository, so step-level detail
(system prompts sent, provider responses per step) is not available here;
where the artifact cannot decide a question, this file says so.

## Counts (committed artifact, SWE-bench Multilingual)

- 300 rows, 299 scored, 0 resolved. One row is unscored (API-side HTTP 400,
  see PROTOCOL.md).
- Trials with recognised tool calls: 23/300, 75 calls in total
  (`bash` 20, `glob` 16, `read` 14, `task` 11, `grep` 9, `edit` 5).
  None of the 23 resolved.
- Trials whose answer text contains tool-call markup written as plain text
  (Hermes `<tool_call>` style): 4 (`google__gson-1093`,
  `preactjs__preact-3562`, `projectlombok__lombok-3422`,
  `sharkdp__bat-2393`). OpenCode did not execute these.
- Trials with no recognised tool call: 277. Of those, 80 contain a `bash`
  code block in the answer text (79 with non-comment command lines): the
  model wrote the commands it intended to run instead of emitting tool calls.
- 9 answer texts mention tool errors; 6 of them are trials that do have
  recognised calls, i.e. tools were executed and returned errors (for
  example wrong paths) in those trials.
- The `output` field in the committed file is truncated at 4000 characters
  (maximum observed length), so counts over `output` are lower bounds for
  text-form attempts; `tool_calls` is not truncated this way.

## Answers to the diagnosis questions

1. **How often did the model try to call a tool, and in what format?**
   Structured, recognised calls: 23/300 trials (75 calls). Text-form calls
   OpenCode ignored: 4 trials with Hermes markup, plus 80 trials with
   commands written into a `bash` code block in prose. The remaining trials
   answer in prose without any tool attempt visible in the artifact.
2. **Did the harness/OpenCode accept the calls?** Yes, when they arrived in
   structured form: the recorded calls use OpenCode's own tool names
   (`edit`, `bash`, `grep`, `glob`, `read`, `task`) in plausible sequences,
   and answer texts in 6 of those trials discuss errors returned by the
   tools. Text-form markup (Hermes) was shown to the user as text and not
   executed.
3. **Did the chat template and tool definitions reach the model?** In the
   23 trials with recognised calls, demonstrably yes: the model used the
   exact tool names and argument shapes of this OpenCode version. A blanket
   "tools never reached the model" failure is therefore excluded.
4. **Did the Fabryka API return tool-call fields?** Sometimes: the 75
   recorded calls prove the endpoint returned structured calls in those
   trials. For the SWE-bench Verified run on the same endpoint a separate
   direct API test with `tool_choice` set to `auto` and `required` returned
   correct `tool_calls` (see that PR's PROTOCOL.md). What the artifact
   cannot show is whether, on the much larger OpenCode-shaped requests
   (full build-agent system prompt plus all tool definitions, up to 250
   steps), the provider returned tool calls that were then lost between
   provider, OpenCode parsing and trajectory recording. No per-step
   provider responses are committed.

## Comparison runs (same count method)

- **SWE-bench Verified (PR #376)**, identical stack (Harbor 0.27.0,
  OpenCode 1.19.6, temperature 0.6, top_p 0.95, context 32768, output cap
  8192, 250 steps): 11/500 trials with recognised calls (35 calls), 489
  without; 81 of those with a `bash` code block in prose; 3 trials with
  Hermes markup as text. The single resolved trial is one of the 11 with
  tool calls. The low tool rate is therefore not specific to the
  multilingual tasks or languages; it appears on the whole
  Harbor/OpenCode/Fabryka stack with this model.
- **Claw-Eval General (PR #373)**, same model and same Fabryka API but the
  claw-eval harness: structured `tool_use` blocks in 192/249 recorded
  traces (77%); 57 traces without any tool call, 7 of them with text-form
  tool attempts. The model demonstrably can emit structured tool calls
  through this API at a high rate when the harness is claw-eval.

## Verdict

**Configuration error in our agent integration, not proven model
behaviour.** The same model uses structured tools in 77% of traces under
the Claw-Eval harness and in a direct API test, but in only 23/300 trials
here, mostly answering in prose or writing intended shell commands as a
code block, with a few tool calls leaking as unrecognised Hermes text.
Tools demonstrably reached the model and were accepted when emitted
correctly, so this is not a total template/tool-definition failure either;
somewhere in the OpenCode-shaped request path (provider handling of the
tool definitions/system prompt, or OpenCode's parsing expectations for
this provider) the model's tool calls are usually not produced or not
converted. The committed artifact cannot pin the exact sub-cause; that
needs a limit-5 smoke run (below) with per-step provider responses kept.

Consequence: **0/299 must not enter a results table as a model score**
until a corrected run reproduces tool use. The same caveat applies to
SWE-bench Verified (PR #376), where only 11/500 trials used tools.

## Proposed correction and rerun gate

1. Limit-5 smoke run on a VM with the corrected configuration, keeping raw
   Harbor trajectories. Pass condition before any full rerun: in the smoke
   trajectories the model issues recognised tool calls and edits files
   (recorded `tool_calls` non-empty in the majority of trials, read/edit
   calls present), with the exact OpenCode/Fabryka request shape logged.
2. Check, with that logged request, whether the Fabryka endpoint returns
   `tool_calls` for OpenCode-shaped payloads (the direct simple-request
   test already passes); if the provider drops them there, fix the serving
   path or choose the harness configuration that demonstrably elicits
   structured calls, and record the choice as a deviation.
3. Use Bielik's own decoding (temperature 0.3, top_p neutral) unless the
   team agrees an exception in advance; the 0.6/0.95 used here came from
   the LFM3 card. Respect the account concurrency limit (4, advertised in
   the response header) instead of configuring 6.
4. Only then rerun the full set, SWE-bench Multilingual first, then
   SWE-bench Verified, each preceded by its limit-5 smoke result recorded
   in the PR.
