import { execSync } from "node:child_process";
import { Resource, type Context } from "alchemy";
import type { Image } from "alchemy/docker";

interface LoadedImageProps {
  tarball: string;
}

/**
 * Alchemy resource that runs `docker load` against a tarball and returns the
 * resulting Image reference (name, tag, imageRef) so it can be passed to a
 * Container resource as `image:`.
 */
export const LoadedImage = Resource(
  "docker::LoadedImage",
  async function (this: Context<Image>, _id: string, props: LoadedImageProps): Promise<Image> {
    if (this.phase === "delete") {
      return this.destroy();
    }
    const out = execSync(`docker load -i ${props.tarball}`, {
      encoding: "utf8",
    });
    const ref = /Loaded image:\s*(\S+)/.exec(out)?.[1];
    if (!ref) {
      throw new Error(`Could not parse loaded image ref from:\n${out}`);
    }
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
