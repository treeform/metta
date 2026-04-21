# Architecture plans

Separate dimensions:
- workspace type (local worktree, local clone, cloud)
- isolation backend (nono, devcontainer, sbx, raw)
- shell mode (claude, shell, codex)
- security profile (share credentials, allow networking, etc.)
- initialization config (`uv sync`, `metta install`, etc. - but optional)

For now:
- workspace type: `worktree`
- container backend: `nono`, `raw`
- shell mode: claude, shell
- security profile:

General workflow:
1. Create the workspace.
2. Attach to the workspace (mutliple shells in different modes possible)
3. Run, edit, etc.
4. Submit changes.
5. Destroy the workspace.

Create:
- choose all dimension params + name

Attach:
- should allow backend override (`raw` when initially it was `devcontainer`) and security profiles (several surfaces with different permissions)
