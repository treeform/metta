type BardoPathArgs = {
  nameFilter?: string;
};

export function buildEmbeddedBardoUrl(
  baseUrl: string,
  { nameFilter }: BardoPathArgs = {},
): string {
  const url = new URL(baseUrl);

  if (nameFilter) {
    url.searchParams.set("q", nameFilter);
  }

  return url.toString();
}
