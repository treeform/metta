import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));

// node:os is referenced by mimetext's node entrypoint (pulled in transitively
// by agents), but workerd does not implement it. A small plugin swaps the
// import for our stub, which provides only the EOL symbol mimetext uses.
const nodeOsShimPlugin = {
  name: "node-os-shim",
  setup(build) {
    const shim = resolve(here, "shims/node-os.js");
    build.onResolve({ filter: /^node:os$/ }, () => ({ path: shim }));
  },
};

export default {
  entryNames: "[name]-[hash]",
  conditions: ["workerd", "worker", "browser", "import"],
  mainFields: ["browser", "module", "main"],
  plugins: [nodeOsShimPlugin],
};
