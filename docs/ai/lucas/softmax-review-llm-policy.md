# Softmax Review LLM Policy Archive

This note replaces the previously committed `softmax-review-llm-policy.pdf` with a searchable text archive. It keeps
the provenance of the original artifact and captures the full repo-relevant contents of Lucas Schiavini's one-page
write-up in text so the branch can merge without the binary.

## Provenance

- previous artifact path in this branch: `docs/ai/lucas/softmax-review-llm-policy.pdf`
- original local source path: `/home/relh/Code/softmax review llm policy.pdf`
- copied into this repo: 2026-03-15
- converted into text archive and PDF removed from this branch: 2026-03-16
- source artifact page count: 1
- source artifact sha256: `bbbcc8bc7bf2c84fc6760eb461042f70ac7d6d4939d34d1fc9f8dac5f1e3f58c`
- extraction method used for this archive: macOS PDFKit text extraction plus manual formatting cleanup

## Claims Used By The Former `0032` Audit Plan And The Former Cyborg Runtime Spec

| Section | Claim used in the spec | Why it matters |
| --- | --- | --- |
| Main Results | The write-up compares 288 trials across the single-action, multi-action, subtask, and subtask-plus-tool-calling variants. | This is the quantitative basis for treating the note as more than anecdotal prompt feedback. |
| Main Results | The subtask-plus-tool-calling setup is described as reducing token use by about 60% relative to single-action control. | This is the main cost/performance claim the roadmap preserves. |
| Approaches So Far | `navigate_to` is called out as the main deterministic helper added in the stronger variant. | This is why the roadmap treats navigation/pathing helpers as a salvageable idea even though the old package shape is gone. |
| Findings By Now | The write-up argues that short evaluations hide long-run issues and recommends benchmark-style measurement. | This is the rationale for committing a fixed rollout benchmark instead of relying only on scenario probes. |

## Full Text Archive

### Approaches So Far

1. Single action.
2. Multi action.
3. Subtasks: multi action with success and interrupt conditions.
4. Subtasks with tool calling (`navigate_to`).

### Main Results

- 288 trials.
- About 60% token reduction using subtasks with tool calling versus single action.

### Development Progression

Lucas started by doing the bare minimum to make an LLM play CvC. On every single step the LLM received the prompt,
instructions for reading observations, and constrained actions.

The next steps were to add more deterministic tools, including:

- rudimentary pathfinding that showed the next action while avoiding walls
- a summary of what the agent had seen, sent back to the prompt

The agent still was not performing well and required too many prompts at every step, so the next change was a
variable-sized context window:

- the first message in each window was the full game prompt
- later messages only sent a smaller prompt each step
- the agent remembered the past `N` steps

After that, Lucas added LLM summarization of previous steps to the first prompt in the context window. He constrained
this to 100 summaries to prevent going beyond token limits over longer runs, which still happened on runs longer than
3,000 steps.

### Problems That Occurred

The game changed radically during this work. CvC was removed and Cogsguard was added, which forced a rewrite of most
of the code so the policy could adapt to changing rules faster. The rewrite also aimed to:

- make tests break when rules in the main game changed
- make it easier to add new games by copying the Cogsguard folder and editing the prompt files

Other problems called out in the write-up:

- costs were racking up too much because having an LLM act every step put too much stress on the model
- step-by-step control still did not prevent getting stuck or repeating mistakes

### Current Structure Then

Lucas and Yatharth reviewed which axes could be improved in parallel, including:

- memory
- letting the agent play while the game runs versus planning every step
- composing subtasks
- adding tools
- composing larger strategies by chaining subtasks with success conditions and interrupts

The conclusion was that everything added to the LLM policy should be benchmarked against previous versions.

After about two weeks, the architecture had added:

- multi action
- subtasks
- benchmark objective
- summary logs

The summary logs were intended to make large traces debuggable without reading every step. Lucas could inspect a
50-step chunk at a glance from the log file, then jump into the detailed logging for the first step in that chunk.

### Benchmark Objective

The benchmark objective was meant to provide a simpler 200-step task that made it easier to tell whether the LLM had
actually improved at playing the game.

The two benchmark objectives were:

1. Find three extractors, in order: carbon, silicon, germanium.
2. Find the same three extractors in any order.

The benchmark objective was introduced through the prompt by telling the LLM that the main goal of the game was to
find the extractors.

Multi action let the LLM return an array of actions, for example five `move_north` actions, so the model did not need
to be called every step.

Subtasks used a richer JSON response with:

- multiple actions
- interrupt conditions
- success conditions
- the name of the subtask, for example `find_germanium_extractor`
- tool calls such as `navigate_to`

The comparison was run across single-action, multi-action, and subtask variants.

### Findings So Far

Lucas notes that he posted some of these findings to Discord. The main findings recorded in the write-up were:

- Anthropic performed better with subtasks than with multi action.
- GPT 5.2 performed better with multi action and worse with subtasks.
- Both performed better than single action.

### Findings By Now

- Game rule changes made older benchmarks obsolete quickly, but tests that covered behavior from the main game helped
  the policy evolve without too many problems.
- Lucas tried to cover as much as possible of the game rules that were sent to the LLM, including energy levels and
  how much of one resource each action consumed, all taken from `env.cfg` at runtime.
- Because most runs were short, Lucas discovered late that runs longer than 3,000 steps could exceed token limits as
  both LLM summaries and deterministic summaries grew too large.
- The proposed improvement was to move toward a scratchpad shape like Richard's current work, where the LLM removes
  older information that is no longer relevant instead of keeping photographic memory.

### Live Policy Assessment

Lucas describes the live policy as having both advantages and disadvantages:

- LLMs are much better at writing code than composing novel JSON structures and reasoning over them.
- A live code policy takes away some of the creativity and novel exploration available in the older structure.
- The current live policy is, in his framing, a scripted agent that improves itself.

He also notes a reproducibility problem: you might take the last `step(sdk)` produced on run A and reuse it on run B
for the same agent under a different seed, and it can perform radically differently.

The alternatives he suggests are:

- store about 10 `step(sdk)` versions per session, per agent, per seed, with history and comments explaining how the
  agent was doing and why it changed the step function
- store summaries of logs so the LLM can debug from a bird's-eye view and then navigate from the summary to the
  specific step where it changed the function

### Test Maintenance

Lucas explicitly raises the question of who maintains eval tests after the PR merges. His concern is that tests which
track game rules are useful, but it is not ideal if they require constant manual maintenance.

The preferred direction in the write-up is:

- have an LLM inspect failing policy tests after game-rule changes
- if the changes are simple, let the LLM open a PR with the test updates and ask for review
- if the changes are larger, have the LLM ask for more information

An alternative proposed in the write-up is:

- let the branch that changes the game rules own the failing tests
- prompt an LLM to fix the tests for the new rules
- maintain a `POLICY.md` that teaches the agent how to alter the policy based on rule changes

### What To Work On Next

- Add helper functions to the cyborg policy.
- Add OpenAI model runs to compare with the Anthropic run.
