export type FreeplayPaginationItem = number | "ellipsis-start" | "ellipsis-end";

export function getFreeplayPaginationItems(
  currentPage: number,
  totalPages: number,
): FreeplayPaginationItem[] {
  if (totalPages <= 7) {
    return Array.from({ length: totalPages }, (_, index) => index);
  }

  const items: FreeplayPaginationItem[] = [0];
  const windowStart = Math.max(Math.min(currentPage - 1, totalPages - 4), 1);
  const windowEnd = Math.min(Math.max(currentPage + 1, 3), totalPages - 2);

  if (windowStart === 2) {
    items.push(1);
  } else if (windowStart > 2) {
    items.push("ellipsis-start");
  }

  for (let page = windowStart; page <= windowEnd; page += 1) {
    items.push(page);
  }

  if (windowEnd === totalPages - 3) {
    items.push(totalPages - 2);
  } else if (windowEnd < totalPages - 3) {
    items.push("ellipsis-end");
  }

  items.push(totalPages - 1);
  return items;
}
