"use client";

const PREFIX = "itsm.saved-view";

export type DeskQueueView = {
  hiddenColumns: string[];
};

export function viewStorageKey(tenantId: string, sub: string, page: string): string {
  return `${PREFIX}.${tenantId}.${sub}.${page}`;
}

export function loadDeskQueueView(tenantId: string, sub: string): DeskQueueView {
  if (typeof window === "undefined") {
    return { hiddenColumns: [] };
  }
  try {
    const raw = window.localStorage.getItem(viewStorageKey(tenantId, sub, "desk-queue"));
    if (!raw) {
      return { hiddenColumns: [] };
    }
    const parsed = JSON.parse(raw) as DeskQueueView;
    return { hiddenColumns: Array.isArray(parsed.hiddenColumns) ? parsed.hiddenColumns : [] };
  } catch {
    return { hiddenColumns: [] };
  }
}

export function saveDeskQueueView(tenantId: string, sub: string, view: DeskQueueView): void {
  if (typeof window === "undefined") {
    return;
  }
  window.localStorage.setItem(viewStorageKey(tenantId, sub, "desk-queue"), JSON.stringify(view));
}
