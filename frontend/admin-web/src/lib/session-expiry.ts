type SessionExpiryListener = () => void;

const listeners = new Set<SessionExpiryListener>();

export function subscribeToSessionExpiry(listener: SessionExpiryListener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function notifySessionExpired(): void {
  listeners.forEach((listener) => listener());
}
