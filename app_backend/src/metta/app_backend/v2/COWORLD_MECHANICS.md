# Coworld Mechanics

## Image publication

Coworld upload keeps image identity separate from registry location:

- The stored Coworld manifest references Softmax-managed images by `container_image_id`.
- Observatory jobs resolve those IDs to private pull-registry digest URIs.
- The public digest URI is written to the container image row after Observatory mirrors the image into ECR Public.

`upload-coworld` only pushes to the private upload destination returned by `/v2/container_images/upload`. It rewrites the
submitted manifest to `container_image_id` references, then posts that standalone manifest to `/v2/coworlds/upload`.

The public mirror is backend-owned but not inline with upload completion. `/v2/container_images/upload/complete` records
the private ECR digest and marks the image ready. A singleton `coworld-image-publisher` deployment scans ready container
images with no `public_image_uri`, copies their manifest blobs into `ARTIFACTS_ECR_PUBLIC_REPOSITORY` in ECR Public, and
records `ContainerImage.public_image_uri`. Failed copies leave the row unpublished so the worker retries later.

Public Coworld downloads are resolved at read time. `GET /v2/coworlds/{id}` returns the stored manifest with known
Softmax `container_image_id` references replaced by their recorded public digest URIs. External image references pass through.
If a referenced Softmax image has not been mirrored yet, the endpoint returns `409` instead of exposing a private ECR URI.

ECR private repositories cannot be made public in place. ECR Public is a separate registry, so Observatory must mirror
images into it before anonymous clients can pull them.
