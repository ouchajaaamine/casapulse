"use client";

import { useEffect, useState } from "react";
import type { Vehicle } from "./network";

export type ConnectionStatus = "connecting" | "live" | "offline";

type Message =
  | { type: "snapshot"; vehicles: Vehicle[] }
  | { type: "update"; vehicles: Vehicle[]; removed: string[] };

function defaultUrl(): string {
  const scheme = window.location.protocol === "https:" ? "wss" : "ws";
  return `${scheme}://${window.location.host}/ws/vehicles`;
}

export function useLiveVehicles() {
  const [vehicles, setVehicles] = useState<Map<string, Vehicle>>(new Map());
  const [status, setStatus] = useState<ConnectionStatus>("connecting");

  useEffect(() => {
    const url = process.env.NEXT_PUBLIC_WS_URL || defaultUrl();
    let ws: WebSocket | null = null;
    let retry = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let stopped = false;

    const connect = () => {
      ws = new WebSocket(url);
      ws.onopen = () => {
        retry = 0;
        setStatus("live");
      };
      ws.onmessage = (event) => {
        const msg: Message = JSON.parse(event.data);
        setVehicles((prev) => {
          const next = msg.type === "snapshot" ? new Map<string, Vehicle>() : new Map(prev);
          for (const v of msg.vehicles) next.set(v.id, v);
          if (msg.type === "update") for (const id of msg.removed) next.delete(id);
          return next;
        });
      };
      ws.onclose = () => {
        if (stopped) return;
        setStatus("offline");
        timer = setTimeout(connect, Math.min(15000, 1000 * 2 ** retry++));
      };
      ws.onerror = () => ws?.close();
    };

    connect();
    return () => {
      stopped = true;
      clearTimeout(timer);
      ws?.close();
    };
  }, []);

  return { vehicles, status };
}
