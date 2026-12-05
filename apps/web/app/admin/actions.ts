"use server";

import { redirect } from "next/navigation";

import {
  diagnoseConnector,
  diagnoseTarget,
  evaluatePolicy,
  fetchMe,
  formatApiError,
  publishOfferingForm,
  putTenantSetting,
  testConnectorConnection,
  testOfferingForm,
} from "@/lib/api";
import { publishedFormLooksExecutable } from "@/lib/catalog-form";
import { readSession } from "@/lib/cookies";
import { parseJsonObject } from "@/lib/json-object";
import { canSeeAdmin } from "@/lib/roles";

export type AdminActionState = { error?: string; result?: unknown } | null;

async function requireAdminToken(fallback: string): Promise<string> {
  const session = await readSession();
  if (!session?.access_token) {
    redirect(fallback);
  }
  let me;
  try {
    me = await fetchMe(session.access_token);
  } catch {
    me = null;
  }
  if (!me) {
    redirect(fallback);
  }
  if (!canSeeAdmin(me.roles)) {
    redirect("/admin");
  }
  return session.access_token;
}

export async function putTenantSettingAction(
  _prev: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const tenantId = String(formData.get("id") ?? "").trim();
  const fallback = tenantId ? `/admin/tenants/${tenantId}` : "/admin/tenants";
  const token = await requireAdminToken(fallback);
  const key = String(formData.get("key") ?? "").trim();
  if (!key) {
    return { error: "A setting key is required." };
  }
  const parsed = parseJsonObject(String(formData.get("value") ?? ""));
  if (!parsed.ok) {
    return { error: parsed.error };
  }
  const result = await putTenantSetting(token, key, parsed.value);
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  return { result: result.data };
}

export async function testConnectorAction(
  _prev: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const id = String(formData.get("id") ?? "").trim();
  const fallback = id ? `/admin/connectors/${id}` : "/admin/connectors";
  const token = await requireAdminToken(fallback);
  if (!id) {
    return { error: "Connector id is required." };
  }
  const result = await testConnectorConnection(token, id);
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  return { result: result.data };
}

export async function diagnoseConnectorAction(
  _prev: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const id = String(formData.get("id") ?? "").trim();
  const fallback = id ? `/admin/connectors/${id}` : "/admin/connectors";
  const token = await requireAdminToken(fallback);
  const targetId = String(formData.get("target_id") ?? "").trim();
  if (!id || !targetId) {
    return { error: "Connector and inventory target_id are required." };
  }
  const result = await diagnoseConnector(token, id, targetId);
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  return { result: result.data };
}

export async function diagnoseTargetAction(
  _prev: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const id = String(formData.get("id") ?? "").trim();
  const fallback = id ? `/admin/targets/${id}` : "/admin/targets";
  const token = await requireAdminToken(fallback);
  if (!id) {
    return { error: "Target id is required." };
  }
  const result = await diagnoseTarget(token, id);
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  return { result: result.data };
}

export async function evaluatePolicyAction(
  _prev: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const policyId = String(formData.get("policy_id") ?? "").trim();
  const fallback = policyId ? `/admin/policies/${policyId}` : "/admin/policies";
  const token = await requireAdminToken(fallback);
  const parsed = parseJsonObject(String(formData.get("input") ?? ""));
  if (!parsed.ok) {
    return { error: parsed.error };
  }
  const body = { ...parsed.value };
  if (policyId) {
    body.policy_id = policyId;
  }
  const versionRaw = String(formData.get("policy_version") ?? "").trim();
  if (versionRaw) {
    const version = Number.parseInt(versionRaw, 10);
    if (!Number.isNaN(version)) {
      body.policy_version = version;
    }
  }
  delete body.tenant_id;
  const result = await evaluatePolicy(token, body);
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  return { result: result.data };
}

export async function publishFormAction(
  _prev: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const offeringId = String(formData.get("offering_id") ?? "").trim();
  const revision = Number.parseInt(String(formData.get("revision") ?? ""), 10);
  const fallback =
    offeringId && !Number.isNaN(revision)
      ? `/admin/forms/${offeringId}/${revision}`
      : "/admin/forms";
  const token = await requireAdminToken(fallback);
  if (!offeringId || Number.isNaN(revision)) {
    return { error: "Offering and revision are required." };
  }
  const result = await publishOfferingForm(token, offeringId, revision);
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  redirect(`/admin/forms/${offeringId}/${revision}`);
}

export async function testFormAction(
  _prev: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const offeringId = String(formData.get("offering_id") ?? "").trim();
  const revision = Number.parseInt(String(formData.get("revision") ?? ""), 10);
  const fallback =
    offeringId && !Number.isNaN(revision)
      ? `/admin/forms/${offeringId}/${revision}`
      : "/admin/forms";
  const token = await requireAdminToken(fallback);
  if (!offeringId || Number.isNaN(revision)) {
    return { error: "Offering and revision are required." };
  }
  const parsed = parseJsonObject(String(formData.get("form_values") ?? "{}"));
  if (!parsed.ok) {
    return { error: parsed.error };
  }
  const executable = publishedFormLooksExecutable(parsed.value);
  if (executable) {
    return { error: executable };
  }
  const result = await testOfferingForm(token, offeringId, revision, parsed.value);
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  return { result: result.data };
}
