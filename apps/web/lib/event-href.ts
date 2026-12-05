/** EVT- id opens that event. The row is not a link. */

export function eventIdHref(event: { id: string }): string {
  return `/noc?view=stream&event=${event.id}`;
}
