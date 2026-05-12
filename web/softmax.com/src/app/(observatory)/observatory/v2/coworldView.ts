export type CoworldRoleKey =
  | "player"
  | "grader"
  | "reporter"
  | "commissioner"
  | "diagnoser"
  | "optimizer";

type RunnableSpec = {
  image: string;
  run?: string[];
};

export type CoworldRoleSpec = RunnableSpec & {
  id: string;
  name: string;
  description: string;
  type: CoworldRoleKey;
};

export type CoworldVariantSpec = {
  id: string;
  name: string;
  description: string;
};

export type CoworldDoc =
  | { type: "text"; value: string }
  | { type: "uri"; value: string };

export type CoworldDocPage = {
  id: string;
  title: string;
  content: CoworldDoc;
};

export type CoworldDocs = {
  readme?: CoworldDoc | null;
  pages?: CoworldDocPage[];
};

export type CoworldManifestView = {
  game: {
    name: string;
    version: string;
    description: string;
    owner: string;
    runnable: RunnableSpec & { type: "game" };
    protocols: { player: CoworldDoc; global: CoworldDoc };
    docs?: CoworldDocs | null;
  };
  player: CoworldRoleSpec[];
  variants: CoworldVariantSpec[];
} & Partial<Record<Exclude<CoworldRoleKey, "player">, CoworldRoleSpec[]>>;

export const COWORLD_ROLE_KEYS: CoworldRoleKey[] = [
  "player",
  "grader",
  "reporter",
  "commissioner",
  "diagnoser",
  "optimizer",
];

export function coworldManifest(coworld: {
  manifest: Record<string, unknown>;
}): CoworldManifestView {
  return coworld.manifest as unknown as CoworldManifestView;
}

export function roleEntries(
  manifest: CoworldManifestView,
  role: CoworldRoleKey,
): CoworldRoleSpec[] {
  return role === "player" ? manifest.player : (manifest[role] ?? []);
}

export function totalRoles(manifest: CoworldManifestView): number {
  return COWORLD_ROLE_KEYS.reduce(
    (total, role) => total + roleEntries(manifest, role).length,
    0,
  );
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const kib = bytes / 1024;
  if (kib < 1024) return `${kib.toFixed(1)} KiB`;
  return `${(kib / 1024).toFixed(1)} MiB`;
}

export const COWORLD_UPLOAD_COMMAND =
  "coworld upload-coworld path/to/coworld_manifest.json";

export const COWORLD_POLICY_UPLOAD_COMMAND =
  "coworld upload-policy local-policy-image:latest --name my-policy";

export function coworldPlayCommand(coworldId: string): string {
  return `coworld play ${coworldId}`;
}
