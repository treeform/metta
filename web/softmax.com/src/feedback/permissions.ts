export function canManageFeedbackSession(
  _session: { createdById: string },
  viewerId: string | null | undefined,
): boolean {
  return viewerId != null;
}

export function canDeleteFeedbackSession(
  session: { createdById: string },
  viewerId: string | null | undefined,
): boolean {
  return session.createdById === viewerId;
}

export function canMutateFeedbackMark(
  mark: { authorId: string },
  viewerId: string | null | undefined,
): boolean {
  return mark.authorId === viewerId;
}

export function canDeleteFeedbackMark(
  mark: { authorId: string; session: { createdById: string } },
  viewerId: string | null | undefined,
): boolean {
  return mark.authorId === viewerId || mark.session.createdById === viewerId;
}
