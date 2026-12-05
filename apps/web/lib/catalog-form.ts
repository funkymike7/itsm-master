/** JSON Schema subset fields for a published catalog form revision. */

const FORBIDDEN_KEYS = new Set([
  "$ref",
  "$dynamicRef",
  "$recursiveRef",
  "$id",
  "$anchor",
  "$defs",
  "$schema",
  "definitions",
  "oneOf",
  "anyOf",
  "allOf",
  "not",
]);

const FORBIDDEN_FRAGMENTS = [
  "javascript:",
  "vbscript:",
  "data:",
  "__import__",
  "eval(",
  "function(",
  "expression:",
  "{{",
  "<%",
  "://",
];

export type CatalogFormField = {
  name: string;
  title: string;
  description?: string;
  type: "string" | "number" | "integer" | "boolean";
  required: boolean;
  enumValues?: string[];
  format?: string;
  maxLength?: number;
};

export type PublishedFormParse =
  | { ok: true; fields: CatalogFormField[] }
  | { ok: false; reason: string };

function walkForbidden(value: unknown, depth = 0): string | null {
  if (depth > 8) {
    return "form document is too deep";
  }
  if (typeof value === "string") {
    const lowered = value.toLowerCase();
    for (const fragment of FORBIDDEN_FRAGMENTS) {
      if (lowered.includes(fragment)) {
        return "form document includes an executable expression";
      }
    }
    return null;
  }
  if (!value || typeof value !== "object") {
    return null;
  }
  if (Array.isArray(value)) {
    for (const item of value) {
      const nested = walkForbidden(item, depth + 1);
      if (nested) {
        return nested;
      }
    }
    return null;
  }
  for (const [key, nested] of Object.entries(value as Record<string, unknown>)) {
    if (FORBIDDEN_KEYS.has(key)) {
      return `form document uses forbidden key ${key}`;
    }
    const child = walkForbidden(nested, depth + 1);
    if (child) {
      return child;
    }
  }
  return null;
}

export function publishedFormLooksExecutable(document: unknown): string | null {
  return walkForbidden(document);
}

function propertyToField(
  name: string,
  spec: unknown,
  required: Set<string>,
): CatalogFormField | null {
  if (!spec || typeof spec !== "object" || Array.isArray(spec)) {
    return null;
  }
  const rec = spec as Record<string, unknown>;
  const rawType = rec.type;
  const type = typeof rawType === "string" ? rawType : "string";
  if (type !== "string" && type !== "number" && type !== "integer" && type !== "boolean") {
    return null;
  }
  const enumRaw = rec.enum;
  const enumValues = Array.isArray(enumRaw)
    ? enumRaw.filter((item): item is string => typeof item === "string")
    : undefined;
  return {
    name,
    title: typeof rec.title === "string" && rec.title.trim() ? rec.title : name,
    description: typeof rec.description === "string" ? rec.description : undefined,
    type,
    required: required.has(name),
    enumValues: enumValues && enumValues.length > 0 ? enumValues : undefined,
    format: typeof rec.format === "string" ? rec.format : undefined,
    maxLength: typeof rec.maxLength === "number" ? rec.maxLength : undefined,
  };
}

export function fieldsFromPublishedDocument(document: unknown): PublishedFormParse {
  const executable = publishedFormLooksExecutable(document);
  if (executable) {
    return { ok: false, reason: executable };
  }
  if (!document || typeof document !== "object" || Array.isArray(document)) {
    return { ok: true, fields: [] };
  }
  const rec = document as Record<string, unknown>;
  const properties = rec.properties;
  if (!properties || typeof properties !== "object" || Array.isArray(properties)) {
    return { ok: true, fields: [] };
  }
  const required = new Set(
    Array.isArray(rec.required)
      ? rec.required.filter((item): item is string => typeof item === "string")
      : [],
  );
  const fields: CatalogFormField[] = [];
  for (const [name, spec] of Object.entries(properties as Record<string, unknown>)) {
    const field = propertyToField(name, spec, required);
    if (field) {
      fields.push(field);
    }
  }
  return { ok: true, fields };
}

export function formValuesFromFormData(formData: FormData): Record<string, unknown> {
  const values: Record<string, unknown> = {};
  for (const [key, raw] of formData.entries()) {
    if (!key.startsWith("fv.")) {
      continue;
    }
    const name = key.slice(3);
    if (!name) {
      continue;
    }
    const type = String(formData.get(`ft.${name}`) ?? "string");
    const text = String(raw);
    if (type === "boolean") {
      values[name] = text === "true" || text === "on";
      continue;
    }
    if (type === "integer") {
      const parsed = Number.parseInt(text, 10);
      if (!Number.isNaN(parsed)) {
        values[name] = parsed;
      }
      continue;
    }
    if (type === "number") {
      const parsed = Number(text);
      if (!Number.isNaN(parsed)) {
        values[name] = parsed;
      }
      continue;
    }
    if (text.trim() !== "") {
      values[name] = text;
    }
  }
  return values;
}
