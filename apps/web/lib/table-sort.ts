/** Sort the rows already loaded for a lab list. The API has no sort query. */

export type SortDirection = "asc" | "desc";

export const SEVERITY_ORDER = ["critical", "major", "warning", "minor", "info"] as const;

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

export function severityRank(value: string): number {
  const index = SEVERITY_ORDER.indexOf(
    value.trim().toLowerCase() as (typeof SEVERITY_ORDER)[number],
  );
  return index === -1 ? SEVERITY_ORDER.length : index;
}

export function compareSortText(left: string, right: string): number {
  return left.localeCompare(right, "en", { numeric: true, sensitivity: "base" });
}

export function sortRows<T>(
  rows: readonly T[],
  valueOf: (row: T) => string,
  direction: SortDirection,
  rank?: (value: string) => number,
): T[] {
  const factor = direction === "desc" ? -1 : 1;
  return [...rows].sort((left, right) => {
    const leftValue = valueOf(left);
    const rightValue = valueOf(right);
    const primary = rank
      ? rank(leftValue) - rank(rightValue)
      : compareSortText(leftValue, rightValue);
    if (primary !== 0) {
      return primary * factor;
    }
    return compareSortText(leftValue, rightValue) * factor;
  });
}
