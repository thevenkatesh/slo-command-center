from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Iterable

from slo_command_center.models import Deployment, Incident, MetricSample, Service


class ControlPlaneStore:
    def __init__(self, db_path: str | Path = "slo-command-center.db") -> None:
        self.db_path = str(db_path)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS services (
                    service_id TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    team TEXT NOT NULL,
                    tier TEXT NOT NULL,
                    availability_target REAL NOT NULL,
                    latency_target REAL NOT NULL,
                    latency_threshold_ms INTEGER NOT NULL,
                    description TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS deployments (
                    deployment_id TEXT PRIMARY KEY,
                    service_id TEXT NOT NULL,
                    version TEXT NOT NULL,
                    change_ref TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    started_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS metrics (
                    sample_id TEXT PRIMARY KEY,
                    service_id TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    window_minutes INTEGER NOT NULL,
                    requests INTEGER NOT NULL,
                    errors INTEGER NOT NULL,
                    latency_p95_ms REAL NOT NULL,
                    saturation REAL NOT NULL,
                    traffic_rps REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS incidents (
                    incident_id TEXT PRIMARY KEY,
                    service_id TEXT NOT NULL,
                    service_name TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    status TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    suspected_cause TEXT NOT NULL,
                    opened_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    objectives_json TEXT NOT NULL,
                    recommended_actions_json TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_metrics_service_time
                ON metrics(service_id, recorded_at);

                CREATE INDEX IF NOT EXISTS idx_incidents_service_status
                ON incidents(service_id, status);
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def reset(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                DELETE FROM incidents;
                DELETE FROM metrics;
                DELETE FROM deployments;
                DELETE FROM services;
                """
            )
            self._conn.commit()

    def upsert_service(self, service: Service) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO services (
                    service_id,
                    display_name,
                    team,
                    tier,
                    availability_target,
                    latency_target,
                    latency_threshold_ms,
                    description,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(service_id) DO UPDATE SET
                    display_name = excluded.display_name,
                    team = excluded.team,
                    tier = excluded.tier,
                    availability_target = excluded.availability_target,
                    latency_target = excluded.latency_target,
                    latency_threshold_ms = excluded.latency_threshold_ms,
                    description = excluded.description
                """,
                (
                    service.service_id,
                    service.display_name,
                    service.team,
                    service.tier,
                    service.availability_target,
                    service.latency_target,
                    service.latency_threshold_ms,
                    service.description,
                    service.created_at,
                ),
            )
            self._conn.commit()

    def list_services(self) -> list[Service]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT *
                FROM services
                ORDER BY tier ASC, display_name ASC
                """
            ).fetchall()
        return [self._service_from_row(row) for row in rows]

    def get_service(self, service_id: str) -> Service | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM services WHERE service_id = ?",
                (service_id,),
            ).fetchone()
        return self._service_from_row(row) if row else None

    def add_deployment(self, deployment: Deployment) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO deployments (
                    deployment_id,
                    service_id,
                    version,
                    change_ref,
                    actor,
                    started_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    deployment.deployment_id,
                    deployment.service_id,
                    deployment.version,
                    deployment.change_ref,
                    deployment.actor,
                    deployment.started_at,
                ),
            )
            self._conn.commit()

    def list_deployments(self, service_id: str, limit: int = 10) -> list[Deployment]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT *
                FROM deployments
                WHERE service_id = ?
                ORDER BY started_at DESC
                LIMIT ?
                """,
                (service_id, limit),
            ).fetchall()
        return [self._deployment_from_row(row) for row in rows]

    def add_metrics(self, samples: Iterable[MetricSample]) -> int:
        payload = [
            (
                sample.sample_id,
                sample.service_id,
                sample.recorded_at,
                sample.window_minutes,
                sample.requests,
                sample.errors,
                sample.latency_p95_ms,
                sample.saturation,
                sample.traffic_rps,
            )
            for sample in samples
        ]
        if not payload:
            return 0
        with self._lock:
            self._conn.executemany(
                """
                INSERT INTO metrics (
                    sample_id,
                    service_id,
                    recorded_at,
                    window_minutes,
                    requests,
                    errors,
                    latency_p95_ms,
                    saturation,
                    traffic_rps
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                payload,
            )
            self._conn.commit()
        return len(payload)

    def list_metrics(self, service_id: str, limit: int | None = None) -> list[MetricSample]:
        query = """
            SELECT *
            FROM metrics
            WHERE service_id = ?
            ORDER BY recorded_at ASC
        """
        params: tuple[object, ...] = (service_id,)
        if limit is not None:
            query += " LIMIT ?"
            params = (service_id, limit)
        with self._lock:
            rows = self._conn.execute(query, params).fetchall()
        return [self._metric_from_row(row) for row in rows]

    def save_incident(self, incident: Incident) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO incidents (
                    incident_id,
                    service_id,
                    service_name,
                    severity,
                    status,
                    summary,
                    suspected_cause,
                    opened_at,
                    updated_at,
                    objectives_json,
                    recommended_actions_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(incident_id) DO UPDATE SET
                    severity = excluded.severity,
                    status = excluded.status,
                    summary = excluded.summary,
                    suspected_cause = excluded.suspected_cause,
                    updated_at = excluded.updated_at,
                    objectives_json = excluded.objectives_json,
                    recommended_actions_json = excluded.recommended_actions_json
                """,
                (
                    incident.incident_id,
                    incident.service_id,
                    incident.service_name,
                    incident.severity,
                    incident.status,
                    incident.summary,
                    incident.suspected_cause,
                    incident.opened_at,
                    incident.updated_at,
                    json.dumps(incident.objectives),
                    json.dumps(incident.recommended_actions),
                ),
            )
            self._conn.commit()

    def get_open_incident(self, service_id: str) -> Incident | None:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT *
                FROM incidents
                WHERE service_id = ? AND status = 'open'
                ORDER BY opened_at DESC
                LIMIT 1
                """,
                (service_id,),
            ).fetchone()
        return self._incident_from_row(row) if row else None

    def resolve_open_incident(self, service_id: str, resolved_at: str) -> None:
        with self._lock:
            self._conn.execute(
                """
                UPDATE incidents
                SET status = 'resolved', updated_at = ?
                WHERE service_id = ? AND status = 'open'
                """,
                (resolved_at, service_id),
            )
            self._conn.commit()

    def list_open_incidents(self) -> list[Incident]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT *
                FROM incidents
                WHERE status = 'open'
                ORDER BY
                    CASE severity
                        WHEN 'critical' THEN 1
                        WHEN 'high' THEN 2
                        WHEN 'medium' THEN 3
                        ELSE 4
                    END,
                    opened_at DESC
                """
            ).fetchall()
        return [self._incident_from_row(row) for row in rows]

    @staticmethod
    def _service_from_row(row: sqlite3.Row) -> Service:
        return Service(
            service_id=row["service_id"],
            display_name=row["display_name"],
            team=row["team"],
            tier=row["tier"],
            availability_target=row["availability_target"],
            latency_target=row["latency_target"],
            latency_threshold_ms=row["latency_threshold_ms"],
            description=row["description"],
            created_at=row["created_at"],
        )

    @staticmethod
    def _deployment_from_row(row: sqlite3.Row) -> Deployment:
        return Deployment(
            deployment_id=row["deployment_id"],
            service_id=row["service_id"],
            version=row["version"],
            change_ref=row["change_ref"],
            actor=row["actor"],
            started_at=row["started_at"],
        )

    @staticmethod
    def _metric_from_row(row: sqlite3.Row) -> MetricSample:
        return MetricSample(
            sample_id=row["sample_id"],
            service_id=row["service_id"],
            recorded_at=row["recorded_at"],
            window_minutes=row["window_minutes"],
            requests=row["requests"],
            errors=row["errors"],
            latency_p95_ms=row["latency_p95_ms"],
            saturation=row["saturation"],
            traffic_rps=row["traffic_rps"],
        )

    @staticmethod
    def _incident_from_row(row: sqlite3.Row) -> Incident:
        return Incident(
            incident_id=row["incident_id"],
            service_id=row["service_id"],
            service_name=row["service_name"],
            severity=row["severity"],
            status=row["status"],
            summary=row["summary"],
            suspected_cause=row["suspected_cause"],
            opened_at=row["opened_at"],
            updated_at=row["updated_at"],
            objectives=json.loads(row["objectives_json"]),
            recommended_actions=json.loads(row["recommended_actions_json"]),
        )

