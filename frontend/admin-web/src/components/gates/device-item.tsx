import type { DeviceRow } from "@/lib/gate-view";

const TIMESTAMP_FORMAT = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

function formatTimestamp(timestamp: string): string {
  return TIMESTAMP_FORMAT.format(new Date(timestamp));
}

export function DeviceItem({ row }: { row: DeviceRow }) {
  const { device, health } = row;
  if (health.kind === "revoked") {
    return (
      <li className="device-item is-revoked">
        <span className="device-name">{device.name}</span>
        <span className="device-flag">Revoked {formatTimestamp(health.revokedAt)}</span>
      </li>
    );
  }
  return (
    <li className="device-item is-stale">
      <span className="device-name">{device.name}</span>
      <span className="device-flag">Stale: no heartbeat on record</span>
      <dl className="device-facts">
        <div>
          <dt>Last seen</dt>
          <dd>Not recorded</dd>
        </div>
        <div>
          <dt>Last list sync</dt>
          <dd>Not recorded</dd>
        </div>
        <div>
          <dt>Registered</dt>
          <dd>{formatTimestamp(device.createdAt)}</dd>
        </div>
      </dl>
    </li>
  );
}
