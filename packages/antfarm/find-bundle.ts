import { readdirSync } from "node:fs";
import { join, resolve } from "node:path";

/**
 * Locate the JS file inside a bazel-built esbuild bundle directory.
 * Used to point Worker resources at the right entrypoint at deploy time.
 */
export function findBundle(bundleTarget: string): string {
  const repoRoot = process.env.BUILD_WORKSPACE_DIRECTORY ?? resolve("../..");
  const dir = join(repoRoot, "bazel-bin/packages/antfarm", bundleTarget);
  const entry = readdirSync(dir).find((f) => f.endsWith(".js") && !f.endsWith(".map"));
  if (!entry) {
    throw new Error(`No bundle found in ${dir}. Run: bazel build //packages/antfarm:bundles`);
  }
  return join(dir, entry);
}
