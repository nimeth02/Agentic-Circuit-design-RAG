# Agentic Hardware RAG: demo video script

`agentic-hardware-rag-demo-narrated.mp4`: 3:23, 1920×1080, with captions and a voice-over (Windows' built-in Zira voice, the same as the Hashtag Scout demo).

Recorded on 1 Dec 2026 from the real app and the real model (qwen on OpenRouter). The two questions in the video were asked live while recording; nothing was replayed or edited, and the run times shown in the trace are the real ones. The second run took its retry path on its own: the evidence check judged the first search not enough and the agent searched again.

What the video shows and does not show:

- Only the reference lane is run, so the text on screen is from the public reference documents (IEEE 1076-2008 and the AMD Vivado user guides). No example design and no known-error entry is opened; the narration only says that these two lanes exist.
- It was recorded on a second copy of the app (port 8011) with its own empty run history, so the real history is neither shown nor changed. See `tools/demo_server.py`.
- The "Dummy data" badge in the page header is hidden in the recording. It describes the Ingestion and Retrieval tabs, which the video does not open; the Ask and Runs tabs it shows are real.

| Time | Scene | Line |
|---|---|---|
| 0:00 | Title | Agentic Hardware RAG is a retrieval agent for FPGA engineering. It finds answers in the VHDL standard and the AMD Vivado user guides, with no embeddings and no vector database. |
| 0:15 | 1 · The knowledge base | The knowledge base is a tree. Each document keeps its own hierarchy of chapters, sections and sub-sections, and every section is stored as its original text. Ten reference documents give more than 3,800 sections. |
| 0:31 | 1 · The knowledge base | Retrieval is navigation, not similarity search. The model reads a document's table of contents, opens the branches that look right, and reads the next level down, the way an engineer uses a manual. |
| 0:46 | 2 · Ask | In the Ask tab, type a question in plain English: can a process with a sensitivity list contain a wait statement? |
| 0:55 | 2 · Ask | The run streams live. A query analyzer decides what kind of request this is and which collections to search, then the reference lane walks the tree. |
| 1:07 | 3 · The trace | Every step can be opened. The knowledge categorizer picks the document: the 2008 edition of the VHDL standard. The tree navigator then reads its top-level table of contents, with a summary of each clause, and opens three of them. |
| 1:25 | 3 · The trace | Section selection reads the next level of those branches and chooses two sections: 11.3, Process statement, and 10.2, Wait statement. |
| 1:37 | 3 · The trace | The result is the original text of those sections, with their page numbers, exactly as the standard states it. An evidence check confirms that the text is enough to answer the question. |
| 1:50 | 4 · A second question | A second question, about timing constraints in Vivado: what is a false path, and when should I use a multicycle path instead? |
| 2:07 | 4 · A second question | Here the evidence check finds the first search is not enough: it does not say when to choose a multicycle path. So the agent goes back to the tree and searches again. |
| 2:20 | 4 · A second question | This time the agent picks the AMD guides, searches several of them in one run, and returns the sections on false paths and multicycle paths. |
| 2:31 | 5 · Three lanes | Reference documents are one of three lanes. A request to write code also searches the team's earlier designs, and an error report searches a collection of known errors and their fixes. The lanes run side by side, and if the evidence is not enough, the agent searches again. |
| 2:50 | 6 · Runs | Every run is kept in the history with its full trace: each step's prompt, the model's reply, timing and tokens. Other programs call the same service through its API. The Hardware Agent uses it to look things up while it writes VHDL. |
| 3:07 | Closing | Agentic Hardware RAG: LangGraph for the agent, FastAPI for the service, Docling for ingestion, and DeepEval to score retrieval on a golden dataset of 177 requests. |

## Making it again

The scripts are in `tools/`. They need Node 22+, Google Chrome and the project's Python environment; no other install.

1. Start the demo copy of the app, from the project root:
   `.venv/Scripts/python.exe demo/tools/demo_server.py <a new, empty file path for the demo run history> 8011`
2. In a working folder that holds the files of `tools/`: `powershell -File tts.ps1 -Dir .` speaks the lines of `lines.json` to `audio/`.
3. `node record.mjs` drives the app and saves the screen as frames with the scene timeline. It asks the two questions for real, so each recording differs a little.
4. `node encode.mjs out.mp4` replays the frames and the narration in Chrome and writes the MP4 (it takes as long as the video). `extra-cues.json` holds lines spoken inside a scene: here the retry line, which belongs to this recording only. Empty it (`[]`) for a new recording.
5. `node verify.mjs out.mp4 8,83,133` checks the result: length, size, stills at those seconds, and where speech starts and stops. `python lagcheck.py . 8,83,133` then compares those stills with the recorded frames and reports how far behind the picture is (this video: 0.25 s at most).
