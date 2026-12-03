"use server";

import { redirect } from "next/navigation";

import {
  createIncident,
  declareMajorIncident,
  formatApiError,
  patchIncident,
  standDownMajorIncident,
  transitionIncident,
} from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { transitionNeedsReason } from "@/lib/transitions";

async function requireToken(): Promise<string> {
  const session = await readSession();
  if (!session?.access_token) {
    redirect("/desk");
  }
  return session.access_token;
}

export async function createIncidentAction(
  _prev: { error?: string } | null,
  formData: FormData,
): Promise<{ error?: string }> {
  const token = await requireToken();
  const summary = String(formData.get("summary") ?? "").trim();
  const impact = String(formData.get("impact") ?? "").trim();
  const urgency = String(formData.get("urgency") ?? "").trim();
  const description = String(formData.get("description") ?? "").trim();
  if (!summary || !impact || !urgency) {
    return { error: "Summary, impact, and urgency are required." };
  }
  const result = await createIncident(token, {
    summary,
    impact,
    urgency,
    ...(description ? { description } : {}),
  });
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  redirect(`/desk/${result.data.id}`);
}

export async function transitionIncidentAction(
  _prev: { error?: string } | null,
  formData: FormData,
): Promise<{ error?: string }> {
  const token = await requireToken();
  const id = String(formData.get("id") ?? "");
  const to = String(formData.get("to") ?? "").trim();
  const reason = String(formData.get("reason") ?? "").trim();
  const version = Number(formData.get("record_version"));
  const current = String(formData.get("current_state") ?? "");
  if (!id || !to || Number.isNaN(version)) {
    return { error: "Transition is missing required fields." };
  }
  if (transitionNeedsReason(current, to) && !reason) {
    return { error: "A reason is required for this transition." };
  }
  const result = await transitionIncident(
    token,
    id,
    { to, ...(reason ? { reason } : {}) },
    version,
  );
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  redirect(`/desk/${id}`);
}

export async function assignIncidentAction(
  _prev: { error?: string } | null,
  formData: FormData,
): Promise<{ error?: string }> {
  const token = await requireToken();
  const id = String(formData.get("id") ?? "");
  const version = Number(formData.get("record_version"));
  const assignee = String(formData.get("assignee") ?? "").trim();
  const assignment_group = String(formData.get("assignment_group") ?? "").trim();
  if (!id || Number.isNaN(version)) {
    return { error: "Assignment is missing required fields." };
  }
  const result = await patchIncident(
    token,
    id,
    {
      ...(assignee ? { assignee } : {}),
      ...(assignment_group ? { assignment_group } : {}),
    },
    version,
  );
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  redirect(`/desk/${id}`);
}

export async function declareMajorAction(
  _prev: { error?: string } | null,
  formData: FormData,
): Promise<{ error?: string }> {
  const token = await requireToken();
  const id = String(formData.get("id") ?? "");
  const communications_cadence = String(formData.get("communications_cadence") ?? "").trim();
  const commander = String(formData.get("commander") ?? "").trim();
  if (!id || !communications_cadence) {
    return { error: "Communications cadence is required." };
  }
  const result = await declareMajorIncident(token, id, {
    communications_cadence,
    ...(commander ? { commander } : {}),
  });
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  redirect(`/desk/${id}`);
}

export async function standDownMajorAction(
  _prev: { error?: string } | null,
  formData: FormData,
): Promise<{ error?: string }> {
  const token = await requireToken();
  const id = String(formData.get("id") ?? "");
  const reason = String(formData.get("reason") ?? "").trim();
  if (!id || !reason) {
    return { error: "Stand-down requires a reason." };
  }
  const result = await standDownMajorIncident(token, id, reason);
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  redirect(`/desk/${id}`);
}
