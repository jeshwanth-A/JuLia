type SessionTime = {
  id: string;
  time?: { updated?: number; created?: number };
  updatedAt?: string;
  createdAt?: string;
};

export function sessionUpdatedTime(session: SessionTime): number {
  for (const raw of [session.time?.updated, session.updatedAt, session.time?.created, session.createdAt]) {
    const value = typeof raw === "number" ? raw : typeof raw === "string" ? Date.parse(raw) : NaN;
    if (Number.isFinite(value)) return value;
  }
  return 0;
}

export function compareSessionsByUpdated(left: SessionTime, right: SessionTime): number {
  return sessionUpdatedTime(right) - sessionUpdatedTime(left) || left.id.localeCompare(right.id);
}
