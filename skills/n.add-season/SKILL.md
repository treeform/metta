---
name: n.add-season
description:
  Use when adding a new tournament season, creating a new commissioner, rolling a season to a new version, updating a
  season's compat version, or setting up new referees for the Observatory tournament system.
---

# Add Or Roll Tournament Season

**Announce at start:** "Checking existing seasons, commissioners, and referees."

There are two paths: roll an existing season version, or add a new season type.

## Roll Existing Season

Use this for compat-version bumps or new season versions that keep the same commissioner/referee logic.

```bash
metta observatory tournament roll-season beta
metta observatory tournament roll-season beta-cogsguard --migrate-players --compat-version "0.16"
```

UI path: tournament page -> "Make new season" -> choose compat version -> optionally migrate active players. Migration
kicks off jobs for all migrated players, so be deliberate.

API path:

```text
POST /tournament/seasons/{season_id}/roll
{"compat_version": "0.16", "migrate_active_players": false}
```

To change the current season's compat version without rolling:

```text
POST /tournament/seasons/{season_id}/update-current-season-compat-version
{"compat_version": "0.16"}
```

If the compat version is missing, publish cogames first:

```bash
metta publish cogames
```

Compat tags come from `ghcr.io/metta-ai/episode-runner:compat-v{major}.{minor}`.

## Add New Season Type

Use this for a fundamentally new tournament format.

1. Choose or add referees in `app_backend/src/metta/app_backend/tournament/referees/`.
2. Add a commissioner in `app_backend/src/metta/app_backend/tournament/commissioners/`.
3. Register it in `app_backend/src/metta/app_backend/tournament/registry.py`.
4. Run local tournament startup and verify seasons/pools were seeded.

Typical commissioner shape:

```python
from metta.app_backend.tournament.commissioners.beta import BetaCommissioner
from metta.app_backend.tournament.referees.pairing import PairingReferee
from metta.app_backend.tournament.referees.selfplay import SelfPlayReferee


class MySeasonCommissioner(BetaCommissioner):
    season_name = "my-season"
    display_name = "My Season"
    entry_pool = "qualifying"
    leaderboard_pool = "competition"
    referees = {"qualifying": SelfPlayReferee(), "competition": PairingReferee()}
    summary = "Description of what this season does"
```

Override `get_referees(season_version)` for version-aware referee configs.

## Verify

```bash
metta observatory up
metta observatory tournament run
docker exec app_backend-postgres-1 psql -U postgres -d metta \
  -c "SELECT name, version, canonical FROM seasons ORDER BY name"
docker exec app_backend-postgres-1 psql -U postgres -d metta \
  -c "SELECT p.name, s.name AS season FROM pools p JOIN seasons s ON p.season_id = s.id"
```

## Key Files

| Area              | Path                                                                              |
| ----------------- | --------------------------------------------------------------------------------- |
| Commissioner base | `app_backend/src/metta/app_backend/tournament/commissioners/base.py`              |
| Beta commissioner | `app_backend/src/metta/app_backend/tournament/commissioners/beta.py`              |
| CvC example       | `app_backend/src/metta/app_backend/tournament/commissioners/beta_cvc.py`          |
| Registry          | `app_backend/src/metta/app_backend/tournament/registry.py`                        |
| Roll logic        | `app_backend/src/metta/app_backend/tournament/scripts/roll_season.py`             |
| Compat versions   | `app_backend/src/metta/app_backend/episode_runner_images.py`                      |
| Season versioning | `docs/specs/0020-season-versions.md`, `docs/specs/0026-season-version-pinning.md` |

## Integration

**Pairs with:** `n.observatory-up`, `n.monitor-infra`, `n.debug-jobs`
