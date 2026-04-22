export function canManageFeedbackSession(
  session: { createdById: string },
  viewerId: string | null | undefined,
): boolean {
  return session.createdById === viewerId;
}
