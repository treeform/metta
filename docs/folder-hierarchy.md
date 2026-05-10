# Folder Hierarchy

> **Note:** This diagram is experimental and not very useful in its current form. Improvements are welcome.

The `metta/` package has a folder hierarchy where higher folders can import from lower folders, but not vice versa. To
add or reorder folders, edit `.importlinter` then run `metta codebase generate-folder-diagram`. Run
`uv run lint-imports` to check for violations.

<!-- FOLDER_DIAGRAM_START -->

```mermaid
graph TD
    tools[tools]
    gridworks[gridworks]
    setup[setup]
    sim[sim]
    rl[rl]
    sweep[sweep]
    adaptive[adaptive]
    map[map]
    replay_analysis[replay_analysis]
    common[common]
    tools --> gridworks
    gridworks --> setup
    setup --> sim
    sim --> rl
    rl --> sweep
    sweep --> adaptive
    adaptive --> map
    map --> replay_analysis
    replay_analysis --> common
```

<!-- FOLDER_DIAGRAM_END -->
