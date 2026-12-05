"use server";

import { redirect } from "next/navigation";

import { createEventWindow, formatApiError } from "@/lib/api";
import { readSession } from "@/lib/cookies";

export async function createWindowAction(
  _prev: { error?: string } | null,
  formData: FormData,
): Promise<{ error?: string }> {
  const session = await readSession();
  if (!session?.access_token) {
    redirect("/noc?view=windows");
  }
  const scope_type = String(formData.get("scope_type") ?? "").trim();
  const scope_id = String(formData.get("scope_id") ?? "").trim();
  const startsLocal = String(formData.get("starts_at") ?? "").trim();
  const endsLocal = String(formData.get("ends_at") ?? "").trim();
  const reason = String(formData.get("reason") ?? "").trim();
  if (!scope_type || !scope_id || !startsLocal || !endsLocal) {
    return { error: "Scope, start, and end are required." };
  }
  const starts_at = new Date(startsLocal).toISOString();
  const ends_at = new Date(endsLocal).toISOString();
  const result = await createEventWindow(session.access_token, {
    scope_type,
    scope_id,
    starts_at,
    ends_at,
    ...(reason ? { reason } : {}),
  });
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  redirect("/noc?view=windows");
}
