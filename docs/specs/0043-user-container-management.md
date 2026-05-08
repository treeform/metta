# User Container Management

> **Status:** Draft **Author:** Codex **Created:** 2026-05-06

## Solution

Split user container management into three concepts:

- **Container image**: an uploaded OCI image version stored in our artifacts ECR account.
- **Runnable**: a typed role invocation of an image, with an optional explicit process command.
- **Coworld release**: a published manifest plus runnable references.

This lets one Docker image implement many Coworld entities. For example, a single `paintarena-runtime` image can provide
the game, player, reporter, and commissioner by defining different runnables with different `run` commands.

## Container Images

Container image uploads are untyped. Users provide only:

```json
{
  "name": "paintarena-runtime",
  "client_hash": "sha256:client-computed-content-hash"
}
```

The backend allocates an ECR repository in the artifacts account:

```text
<artifacts-account>.dkr.ecr.<region>.amazonaws.com/cogames/<user_id>/<name>:v<N>
```

The upload flow can use an optional `(user_id, client_hash)` preflight dedupe key:

1. `POST /v2/container_images/upload` checks for an existing row with the same `client_hash` when one is provided.
   - If it is `ready`, return the existing image metadata.
   - If it is `pending`, return the existing scoped ECR push credentials and version tag.
   - If it does not exist, allocate the next version tag and return scoped ECR push credentials.
2. Client pushes the image when credentials were returned.
3. `POST /v2/container_images/upload/complete` reads the pushed tag from ECR and records ECR's immutable digest.

The image table is `container_images`:

| Column             | Meaning                                      |
| ------------------ | -------------------------------------------- |
| `id`               | UUID primary key                             |
| `container_image_id` | Public `img_`-prefixed image id           |
| `user_id`          | Owner                                        |
| `name`             | User-visible image name                      |
| `version`          | Monotonic image version for this user/name   |
| `client_hash`      | Optional client-provided preflight dedupe key |
| `ecr_repository`   | Private artifacts ECR repository             |
| `ecr_tag`          | Upload/version tag, e.g. `v7`                |
| `image_digest`     | Verified private ECR digest                  |
| `public_image_uri` | Public digest-pinned image URI, when mirrored |
| `status`           | `pending`, `ready`, `deleted`                |
| `created_at`       | Creation time                                |
| `ready_at`         | Upload completion time                       |
| `published_at`     | Public mirror completion time                |
| `deleted_at`       | Deletion time                                |

Use unique constraints on `(user_id, name, version)` and `(user_id, client_hash)`. Private image URIs are derived from
the artifacts registry, `ecr_repository`, and `image_digest`; runtime paths use that digest-pinned URI, not the mutable
version tag.

## Runnables

A Coworld must specify various runnables. V1 runnable types match `packages/cogames/src/cogames/coworld/coworld_manifest_schema.json`:

```text
game, player, grader, reporter, commissioner, diagnoser, optimizer
```

Runnable shape:

```json
{
  "name": "paintarena-reporter",
  "type": "reporter",
  "image": "paintarena-runtime:latest",
  "run": ["python", "-m", "paintarena.reporter", "--format=json"],
  "env": {
    "LOG_LEVEL": "info"
  }
}
```

`run` is the complete argv to execute. We should not expose Docker/Kubernetes `command` plus `args` in the public API;
that split is confusing because it maps to `ENTRYPOINT` and `CMD` override semantics. If `run` is omitted, the image's
default `ENTRYPOINT`/`CMD` is used.

`env` is for public, reproducible config only. Secrets remain a separate mechanism.

Do not expose generic `working_dir` or `ports` in v1. Games use the Cogame contract and listen on the fixed game port;
other roles should be process-style containers unless their role contract later requires networking.

## Pinning

Runnables may reference only `:latest` or a specific image version at authoring time:

```text
paintarena-runtime:latest
paintarena-runtime:v7
```

Publishing a Coworld may preserve those refs for readability and public distribution. Executing a commissioner round must
resolve them into a round snapshot:

```text
paintarena-runtime:latest -> paintarena-runtime:v7 -> ...@sha256:<digest>
```

The round snapshot is what executes for the whole round lifecycle. Moving refs may be resolved again between rounds, but
never during a round.

## Public Coworlds

When a Coworld is uploaded to Observatory, the manifest becomes public once its Softmax-managed runnable image references
have been mirrored to public image URIs.

The canonical upload store should remain private ECR in the artifacts account. Public pulls should be served by the
backend mirror worker, either by mirroring selected digests to ECR Public or another public registry, or by creating
explicit public release artifacts. The mirror step writes `public_image_uri` on each published `container_images` row. Do
not rely on private ECR for anonymous public pulls.

## Pull Access

Tournament jobs should pull only the images needed for that job. Since ECR authorization is repository-scoped enough that
it cannot act like an S3 object presign, keep the repository boundary narrow and create job-scoped pull credentials or
pull secrets for only the resolved image repositories.

V1 can use direct cross-account pull from the artifacts ECR account. Long term, use tournament-local ECR replication or
pull-through caching if cold pulls or cross-account dependency become a bottleneck.
