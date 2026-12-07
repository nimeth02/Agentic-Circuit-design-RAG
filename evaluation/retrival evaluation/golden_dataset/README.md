# Golden dataset for the retrieval evaluation

177 requests for the Agentic Hardware RAG. Each one comes with its ground truth: what the service
should read from the knowledge base for it, and the ideal answer that this text gives. Use it to
measure the retrieval of all three lanes: reference, errors and examples.

Built on 2026-11-26 from the knowledge base of that day: 10 reference documents (3,854 sections),
40 known errors and 3 example designs.

## Files

| File | Goldens | Kind of request | What it tests |
|---|---|---|---|
| `reference.json` | 72 | instruction | Questions that a section of a reference document answers. 4 of them have no answer in the knowledge base. |
| `errors.json` | 59 | error | Failure reports. Each of the 40 known errors is expected at least once. 3 report a failure that no known error covers. |
| `tasks.json` | 28 | task | Requests to write code. 18 test the examples lane (the team's earlier designs). 10 expect a coding template or a rule from a reference section. |
| `real_requests.json` | 18 | task (7), error (11) | Real requests of the Hardware Agent, taken from the run history, with their full JSON state (3,367 to 49,591 characters each). |
| `FINDINGS.md` | | | What the work on this dataset showed about the knowledge base and the service. |

This dataset replaces the first small test file, `evaluation/dataset.json`, which was removed on
2026-11-26. Its six goldens are in this dataset too. They were checked again, and three of them
were corrected.

`run_eval.py`, one folder up, reads these files as they are:

```
python "evaluation/retrival evaluation/run_eval.py" golden_dataset/reference.json
```

## One golden

```json
{
  "name": "ref-ug903-false-path-vs-multicycle",
  "input": "What is a false path in Vivado timing analysis, and when should I use a multicycle constraint instead?",
  "expected_output": "A false path is a path that topologically exists in the design but is either not functional or does not need to be timed, so it is ignored during timing analysis. ...",
  "additional_metadata": {
    "kind": "instruction",
    "target": "other",
    "expected_sections": ["AMD_UG903/false_paths"],
    "expected_examples": [],
    "expected_errors": [],
    "acceptable_sections": [],
    "acceptable_examples": [],
    "acceptable_errors": [],
    "expect_none": [],
    "answerable": true,
    "style": "question",
    "difficulty": "easy",
    "evidence": [
      {"id": "AMD_UG903/false_paths", "quote": "A false path is a path that topologically exists in the design but is either not functional or does not need to be timed. ..."}
    ]
  },
  "comments": "A constraints concept with a second half (multicycle instead) that only the False Paths section of the constraints guide states."
}
```

| Field | Meaning |
|---|---|
| `name` | The id of the golden. Unique over all four files. |
| `input` | The request, exactly as it is sent to the service. |
| `expected_output` | The ideal answer, in 1 to 4 sentences. Every statement in it stands in the `evidence` quotes. |
| `comments` | What the golden tests, and why the expected ids are the right ones. |
| `kind` | What the query analyzer should decide: `instruction`, `task` or `error`. |
| `target` | What the query analyzer should say the request is for: `rtl`, `testbench`, `test_vectors` or `other`. |
| `expected_sections` | Reference sections that hold the answer and should be read. |
| `expected_errors` | Known errors that should be read. |
| `expected_examples` | Example designs that should be read: `demapper`, `equalizer`, `timing recovery`. |
| `acceptable_sections`, `acceptable_errors`, `acceptable_examples` | Other ids that hold the same answer: the same rule in the other edition of the standard, a duplicated section, a second known error with the same cause. Reading one of them is also right. |
| `expect_none` | The lanes where the right result is nothing: `sections`, `errors` or `examples`. Mostly empty. |
| `answerable` | `false` when nothing in the knowledge base is expected for this request (all three expected lists are empty). |
| `style` | `question`: written by a person. `agent_line`: the request line of the Hardware Agent, without its state. `agent_request`: a real request with its state. |
| `difficulty` | `easy`: the request uses the words of the section or entry title, names the entity, or carries the message code. `hard`: the user's own words, an answer in two sections, or look-alikes that must be told apart. |
| `evidence` | The proof: quotes copied word for word from the knowledge base. `id` says where from. For an example file it is `example:<example id>/<file>`. |
| `source_run` | Only in `real_requests.json`: the run of the history that the request was taken from. |

## How to score a run

Compare what the service read with the lists of the golden. The ids are compared as exact strings:
`node_id` for sections and known errors, `example` for example files.

For each of the three lists (sections, errors, examples) there are three cases:

1. **`expected_...` is not empty.** The list is scored. Every id in it should be read. An id from
   `acceptable_...` that was read is also right, and never a wrong read.
2. **`expected_...` is empty and the lane is named in `expect_none`.** The list is scored. The right
   result is to read nothing in that lane. An id from `acceptable_...` is tolerated.
3. **`expected_...` is empty and the lane is not in `expect_none`.** The list is not scored.
   Example: a failure report expects a known error. Which reference sections are read beside it
   is not judged.

Which list matters depends on the kind, because the service searches other collections for each kind:

| kind | the service searches | scored |
|---|---|---|
| instruction | reference | sections |
| error | errors and reference | errors, and sections where the golden lists some |
| task | examples and reference | examples or sections, whichever the golden lists |

Two numbers are useful for a scored list:

- **recall** = expected ids that were read / expected ids. This is the strict number.
- **hit** = 1 when at least one expected or acceptable id was read, else 0. This is the lenient number.

More checks that the fields allow:

- `kind` and `target` against what the query analyzer decided.
- `answerable` against the `sufficient` flag of the service. This is clear for kind instruction:
  the 4 questions without an answer should give `sufficient = false`. It is less clear for tasks
  and errors, because the reference lane always reads something.
- The same numbers split by `style`, by `difficulty` or by document, to see where the retrieval is weak.

### With DeepEval

`name`, `input`, `expected_output`, `comments` and `additional_metadata` are the fields of a DeepEval
golden, so every file loads as it is:

```python
from deepeval.dataset import EvaluationDataset

dataset = EvaluationDataset()
dataset.add_goldens_from_json_file("evaluation/retrival evaluation/golden_dataset/reference.json")
```

The judge metrics use: contextual relevancy: `input` and the text read. Contextual recall and
contextual precision: also `expected_output`. The id lists need no judge model. They are compared
directly, which costs nothing and is exact.

The real requests are long. A judge metric on `real_requests.json` costs many more tokens than
on the other three files.

## What is covered

**Reference** (`reference.json`): 68 questions with an answer, and 4 without.

| Document | Goldens |
|---|---|
| IEEE_1076_2008, the VHDL standard | 16 |
| IEEE_1076_2000, the older edition | 6 |
| AMD_UG901 Synthesis | 11 |
| AMD_UG903 Using Constraints | 8 |
| AMD_UG904 Implementation | 4 |
| AMD_UG906 Design Analysis and Closure | 7 |
| AMD_UG907 Power | 3 |
| AMD_UG912 Properties Reference | 3 |
| AMD_UG949 UltraFast Methodology | 7 |
| AMD_UG974 UltraScale Libraries | 3 |

- 20 need two sections. 28 list acceptable sections.
- The 6 goldens of the older edition name it in the request ("In VHDL-93 ...", "under IEEE 1076-2000 ...").
  Where the two editions say different things, the clause of the 2008 edition is not acceptable.
- The 4 questions without an answer are about the Vivado simulator options, Intel Quartus, cocotb and UVM.

**Errors** (`errors.json`): all 40 known errors.

- 32 requests carry a message code in square brackets, so the code rule can find the entry.
  27 give only the symptom or a message without such a code, so the model must choose from the titles.
- 9 are in the wording of the Hardware Agent ("Fix this compiler error in the VHDL-93 RTL of entity ...").
- 2 report two failures at once. 3 report a failure that no known error covers.
- 8 also expect the reference section that states the rule behind the failure.

**Tasks** (`tasks.json`):

- Examples lane, 18 goldens: demapper 5, equalizer 6, timing recovery 5, and 2 blocks for which no
  example fits (a UART transmitter, a seven-segment driver). The entity is named in some (the rule
  takes the example), described in the user's own words in others (the model must choose), and 3 ask
  for a related block that the team has not built.
- Targets: rtl 13, testbench 7, test_vectors 4, other 4.
- Reference templates, 10 goldens: VHDL coding examples of the synthesis guide (4), XDC commands of
  the constraints guide (3), testbench constructs of the VHDL standard (3).

**Real requests** (`real_requests.json`):

| Request line | Goldens |
|---|---|
| Write the synthesizable VHDL-93 RTL of entity 'X' ... | 3 |
| Write the VHDL-2008 testbench of entity 'X' ... | 4 (one for `up_counter_4bit`, an entity without an example) |
| Fix this compiler error in the VHDL-93 RTL of entity 'X': ... | 4 |
| Fix the N problem(s) the checks found ... | 4 |
| Write the VHDL-93 RTL of entity 'X' again: ... | 3 |

For 6 of the 11 failure requests no known error covers the failure. There the right result of the
errors lane is nothing (`expect_none`).

## How it was made and checked

1. **Written from the text.** Every golden was written by reading the sections, known errors or example
   files that it points to. The requests follow the real traffic of the run history (83 runs).
2. **Checked by a program.** Every id exists. Every quote stands word for word in the source that it
   names, inside the part that the service reads: the first 12,000 characters of a section's own text,
   the first 6,000 of a known error, and for an example only the files that are read for the golden's
   target. The program uses the reading code and the limits of the service itself. 721 quotes, no failure.
3. **Checked by a second reader.** Every golden went to an independent reviewer whose task was to prove
   it wrong: is every statement in the text, does another section or entry answer the request as
   well, are the labels right. 71 of the 177 goldens were corrected. None had to be dropped.
4. **Blind test.** The 86 requests whose answer is in reference sections went to readers who did not
   see the answers and had to find the sections themselves. For all 86 they found every expected
   section. They also named 13 sections that the dataset did not list. Two independent judges looked
   at each of them. 2 led to a correction. 11 stayed out: for 10 both judges said that the section
   gives only a part of the answer, and on 1 the judges did not agree.

## Limits

- The ground truth belongs to the knowledge base of 2026-11-26. When documents are ingested again,
  section ids and text can change. Then the dataset has to be checked again.
- The `acceptable_...` lists can be incomplete. With 3,854 sections, one more section may hold an
  answer too. So a missed expected id is a reliable finding, but look at a read that the golden
  does not list before you count it as a fault.
- `kind` is a judgment for the "Fix ..." and "Write ... again" requests of the Hardware Agent. Here
  they are `error`, because they report something that failed and ask for the fix.
- Some goldens cannot pass with the service as it is built today. That is intended: they measure real
  gaps. `FINDINGS.md` lists them.
