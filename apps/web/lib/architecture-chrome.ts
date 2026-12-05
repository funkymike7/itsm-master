/** Layer titles and locked-palette fills for the NOC architecture map. Words stay. Not Grafana. */

export function layerTitle(ciClass: string): string {
  const raw = (ciClass ?? "").trim();
  if (raw === "business_service") {
    return "Business";
  }
  if (raw === "application_service") {
    return "Application";
  }
  if (raw === "workload") {
    return "Workload";
  }
  return raw ? raw.replaceAll("_", " ") : "Layer";
}

export type NodeChrome = {
  fill: string;
  bar: string;
  header: string;
  headerInk: string;
};

/** Ink-navy headers; class body fills from the locked palette. Not a second brand hue. */
export function nodeChrome(ciClass: string): NodeChrome {
  if (ciClass === "business_service") {
    return {
      fill: "var(--primary-soft)",
      bar: "var(--primary)",
      header: "var(--primary)",
      headerInk: "var(--primary-foreground)",
    };
  }
  if (ciClass === "application_service") {
    return {
      fill: "var(--muted)",
      bar: "var(--primary-hover)",
      header: "var(--primary)",
      headerInk: "var(--primary-foreground)",
    };
  }
  return {
    fill: "var(--card)",
    bar: "var(--muted-foreground)",
    header: "var(--primary)",
    headerInk: "var(--primary-foreground)",
  };
}

export function laneFill(ciClass: string): string {
  if (ciClass === "business_service") {
    return "var(--primary-soft)";
  }
  if (ciClass === "application_service") {
    return "var(--muted)";
  }
  return "var(--card)";
}
