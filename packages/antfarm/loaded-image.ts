import { execSync } from "node:child_process";
import { Resource, type Context } from "alchemy";
import type { Image } from "alchemy/docker";

interface LoadedImageProps {
  // Either point at a tarball (docker load -i) or an existing local image ref.
  tarball?: string;
  imageRef?: string;
}

/**
 * Alchemy resource that resolves to an Image reference suitable for a
 * Container resource. With `tarball`, runs `docker load`. With `imageRef`,
 * trusts that the image is already present in the local docker daemon.
 *
 * The resource output includes the local image's content ID so a rebuilt
 * image (same tag, new content) presents as a changed prop and triggers a
 * push instead of being skipped.
 */
export const LoadedImage = Resource(
  "docker::LoadedImage",
  async function (this: Context<Image>, _id: string, props: LoadedImageProps): Promise<Image> {
    if (this.phase === "delete") {
      return this.destroy();
    }
    const ref = props.imageRef ?? loadFromTarball(props.tarball!);
    const lastColon = ref.lastIndexOf(":");
    const lastSlash = ref.lastIndexOf("/");
    const [name, tag] =
      lastColon > lastSlash ? [ref.slice(0, lastColon), ref.slice(lastColon + 1)] : [ref, "latest"];
    return {
      kind: "Image",
      name,
      tag,
      imageRef: ref,
      build: undefined,
      builtAt: Date.now(),
    };
  },
);

function loadFromTarball(tarball: string): string {
  const out = execSync(`docker load -i ${tarball}`, { encoding: "utf8" });
  const ref = /Loaded image:\s*(\S+)/.exec(out)?.[1];
  if (!ref) throw new Error(`Could not parse loaded image ref from:\n${out}`);
  return ref;
}

/**
 * Returns the input ref re-tagged with a `:cid-<short-image-id>` suffix
 * derived from the local image content. Use this in alchemy.run.ts when
 * passing `imageRef` to LoadedImage — the suffix changes whenever the
 * user docker-builds new content, which is what alchemy's resource diff
 * needs to see in order to actually re-push the image.
 */
export function imageRefWithContentTag(baseRef: string): string {
  const out = execSync(`docker inspect --format '{{.Id}}' ${baseRef}`, { encoding: "utf8" });
  const id = out.trim();
  if (!id) throw new Error(`Could not get image id for ${baseRef}`);
  const shortId = id.replace(/^sha256:/, "").slice(0, 12);
  const lastColon = baseRef.lastIndexOf(":");
  const lastSlash = baseRef.lastIndexOf("/");
  const baseName = lastColon > lastSlash ? baseRef.slice(0, lastColon) : baseRef;
  const tagged = `${baseName}:cid-${shortId}`;
  if (tagged !== baseRef) {
    execSync(`docker tag ${baseRef} ${tagged}`);
  }
  return tagged;
}
