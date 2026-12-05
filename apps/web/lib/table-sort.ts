/** Sort the rows already loaded for a lab list. The API has no sort query. */

export type SortDirection = "asc" | "desc";

export function parseSortDirection(value: string | undefined): SortDirection {
  return value === "desc" ? "desc" : "asc";
}

export function nextSortDirection(
  activeColumn: string,
  direction: SortDirection,
  column: string,
): SortDirection {
  if (activeColumn === column && direction === "asc") {
    return "desc";
  }
  return "asc";
}

export function compareSortText(left: string, right: string): number {
  return left.localeCompare(right, "en", { numeric: true, sensitivity: "base" });
}

export function sortRows<T>(
  rows: readonly T[],
  valueOf: (row: T) => string,
  direction: SortDirection,
): T[] {
  const factor = direction === "desc" ? -1 : 1;
  return [...rows].sort((left, right) => compareSortText(valueOf(left), valueOf(right)) * factor);
}
