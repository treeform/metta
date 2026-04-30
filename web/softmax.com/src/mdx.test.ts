import { compile } from "@mdx-js/mdx";
import fs from "fs/promises";
import path from "path";
import remarkGfm from "remark-gfm";
import remarkSmartypants from "remark-smartypants";
import { describe, expect, it } from "vitest";

async function findMdxFiles(dir: string): Promise<string[]> {
  const entries = await fs.readdir(dir, { withFileTypes: true });
  const files: string[] = [];
  for (const entry of entries) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      files.push(...(await findMdxFiles(full)));
    } else if (entry.name.endsWith(".mdx")) {
      files.push(full);
    }
  }
  return files;
}

describe("mdx compilation", () => {
  it("all .mdx files compile without errors", async () => {
    const files = await findMdxFiles("src");
    expect(files.length).toBeGreaterThan(0);

    const results = await Promise.allSettled(
      files.map(async (file) => {
        const source = await fs.readFile(file, "utf-8");
        try {
          await compile(source, {
            remarkPlugins: [remarkGfm, remarkSmartypants],
          });
        } catch (e) {
          throw new Error(`${file}: ${(e as Error).message}`);
        }
      }),
    );

    const failures = results.filter(
      (r): r is PromiseRejectedResult => r.status === "rejected",
    );
    if (failures.length > 0) {
      const messages = failures.map((f) => f.reason.message).join("\n\n");
      throw new Error(
        `${failures.length} MDX file(s) failed to compile:\n\n${messages}`,
      );
    }
  });
});
