"use server";

import { redirect } from "next/navigation";

import {
  cancelAgentRun,
  createEventWindow,
  formatApiError,
  reviewIntelligenceProposal,
  runAgentSchedule,
  startIntelligenceReplay,
} from "@/lib/api";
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

export async function runScheduleAction(formData: FormData): Promise<void> {
  const session = await readSession();
  if (!session?.access_token) {
    redirect("/noc?view=agents");
  }
  const scheduleId = String(formData.get("schedule_id") ?? "").trim();
  if (scheduleId) {
    await runAgentSchedule(session.access_token, scheduleId);
  }
  redirect("/noc?view=agents");
}

export async function cancelRunAction(formData: FormData): Promise<void> {
  const session = await readSession();
  if (!session?.access_token) {
    redirect("/noc?view=agents");
  }
  const runId = String(formData.get("run_id") ?? "").trim();
  if (runId) {
    await cancelAgentRun(session.access_token, runId);
  }
  redirect("/noc?view=agents");
}

export async function reviewProposalAction(formData: FormData): Promise<void> {
  const session = await readSession();
  if (!session?.access_token) {
    redirect("/noc?view=proposals");
  }
  const proposalId = String(formData.get("proposal_id") ?? "").trim();
  const action = String(formData.get("action") ?? "").trim();
  if (
    proposalId &&
    (action === "approve" || action === "reject" || action === "publish")
  ) {
    await reviewIntelligenceProposal(session.access_token, proposalId, action);
  }
  redirect("/noc?view=proposals");
}

export async function startReplayAction(): Promise<void> {
  const session = await readSession();
  if (!session?.access_token) {
    redirect("/noc?view=replay");
  }
  await startIntelligenceReplay(session.access_token);
  redirect("/noc?view=replay");
}
