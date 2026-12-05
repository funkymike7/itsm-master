/** Visible EVT- id link. Not the whole row. Not a second incident UI. */

export function eventIdHref(
  event: { id: string; correlation_group_id?: string | null },
  group?: { incident_id?: string | null } | null,
): string {
  const incident = (group?.incident_id ?? "").trim();
  if (incident) {
    return `/desk/${incident}`;
  }
  const groupId = (event.correlation_group_id ?? "").trim();
  if (groupId) {
    return `/noc?view=groups&group=${groupId}`;
  }
  return `/noc?view=stream&event=${event.id}`;
}
