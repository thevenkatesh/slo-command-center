from __future__ import annotations

from datetime import timedelta

from slo_command_center.models import (
    Deployment,
    Incident,
    MetricSample,
    ObjectiveReport,
    ObjectiveWindowResult,
    Service,
    ServiceReport,
    generate_id,
    parse_timestamp,
    to_timestamp,
    utc_now,
)


class ReliabilityEngine:
    def __init__(self, windows: tuple[int, ...] = (5, 30, 60)) -> None:
        self.windows = windows

    def evaluate_service(
        self,
        service: Service,
        metrics: list[MetricSample],
        deployments: list[Deployment],
    ) -> ServiceReport:
        evaluated_at = to_timestamp()
        if not metrics:
            return ServiceReport(
                service=service,
                evaluated_at=evaluated_at,
                status="unknown",
                severity="info",
                objectives=[],
                latest_sample_at=None,
                traffic_rps=0.0,
                saturation=0.0,
                recent_deployment_version=None,
                recent_deployment_started_at=None,
                suspected_cause="No telemetry received yet.",
                symptoms=["No metric samples are available for this service."],
                recommended_actions=[
                    "Verify the service is exporting request, error, latency, and saturation metrics."
                ],
            )

        latest_sample = metrics[-1]
        latest_time = parse_timestamp(latest_sample.recorded_at)
        availability = self._availability_report(service, metrics, latest_time)
        latency = self._latency_report(service, metrics, latest_time)
        objectives = [availability, latency]

        max_burn = max(
            (window.burn_rate for objective in objectives for window in objective.windows),
            default=0.0,
        )
        severity = self._severity_from_burn(max_burn, latest_sample.saturation)
        status = "healthy" if severity == "normal" else "degraded"
        recent_deployment = self._recent_deployment(deployments, latest_time)
        symptoms = self._build_symptoms(service, availability, latency, latest_sample)
        suspected_cause = self._suspected_cause(
            severity=severity,
            availability=availability,
            latency=latency,
            latest_sample=latest_sample,
            recent_deployment=recent_deployment,
        )
        recommended_actions = self._recommended_actions(
            severity=severity,
            latest_sample=latest_sample,
            recent_deployment=recent_deployment,
            availability=availability,
            latency=latency,
        )

        return ServiceReport(
            service=service,
            evaluated_at=evaluated_at,
            status=status,
            severity=severity,
            objectives=objectives,
            latest_sample_at=latest_sample.recorded_at,
            traffic_rps=latest_sample.traffic_rps,
            saturation=latest_sample.saturation,
            recent_deployment_version=recent_deployment.version if recent_deployment else None,
            recent_deployment_started_at=recent_deployment.started_at if recent_deployment else None,
            suspected_cause=suspected_cause,
            symptoms=symptoms,
            recommended_actions=recommended_actions,
        )

    def build_incident(
        self,
        report: ServiceReport,
        existing: Incident | None,
    ) -> Incident | None:
        if report.status != "degraded":
            return None

        objectives = [
            objective.objective
            for objective in report.objectives
            if any(window.burn_rate >= 1.0 for window in objective.windows)
        ]
        if not objectives and report.saturation >= 0.85:
            objectives = ["capacity"]

        opened_at = existing.opened_at if existing else to_timestamp()
        return Incident(
            incident_id=existing.incident_id if existing else generate_id("inc"),
            service_id=report.service.service_id,
            service_name=report.service.display_name,
            severity=report.severity,
            status="open",
            summary=self._incident_summary(report, objectives),
            suspected_cause=report.suspected_cause,
            opened_at=opened_at,
            updated_at=to_timestamp(),
            objectives=objectives,
            recommended_actions=report.recommended_actions,
        )

    def _availability_report(
        self,
        service: Service,
        metrics: list[MetricSample],
        latest_time,
    ) -> ObjectiveReport:
        windows = [
            self._availability_window(service, metrics, latest_time, window)
            for window in self.windows
        ]
        current_sli = windows[-1].sli if windows else 1.0
        current_burn = windows[-1].burn_rate if windows else 0.0
        return ObjectiveReport(
            objective="availability",
            target=service.availability_target,
            current_sli=current_sli,
            error_budget_remaining=max(0.0, 1.0 - current_burn),
            windows=windows,
        )

    def _latency_report(
        self,
        service: Service,
        metrics: list[MetricSample],
        latest_time,
    ) -> ObjectiveReport:
        windows = [
            self._latency_window(service, metrics, latest_time, window)
            for window in self.windows
        ]
        current_sli = windows[-1].sli if windows else 1.0
        current_burn = windows[-1].burn_rate if windows else 0.0
        return ObjectiveReport(
            objective="latency",
            target=service.latency_target,
            current_sli=current_sli,
            error_budget_remaining=max(0.0, 1.0 - current_burn),
            windows=windows,
        )

    def _availability_window(
        self,
        service: Service,
        metrics: list[MetricSample],
        latest_time,
        window_minutes: int,
    ) -> ObjectiveWindowResult:
        selected = self._select_metrics(metrics, latest_time, window_minutes)
        requests = sum(sample.requests for sample in selected)
        errors = sum(sample.errors for sample in selected)
        sli = 1.0 if requests == 0 else max(0.0, 1.0 - (errors / requests))
        allowed_bad = max(1e-6, 1.0 - service.availability_target)
        burn_rate = max(0.0, (1.0 - sli) / allowed_bad)
        return ObjectiveWindowResult(
            window_minutes=window_minutes,
            sli=round(sli, 6),
            burn_rate=round(burn_rate, 2),
            status=self._status_from_burn(burn_rate),
            sample_count=len(selected),
        )

    def _latency_window(
        self,
        service: Service,
        metrics: list[MetricSample],
        latest_time,
        window_minutes: int,
    ) -> ObjectiveWindowResult:
        selected = self._select_metrics(metrics, latest_time, window_minutes)
        if not selected:
            sli = 1.0
        else:
            compliant = sum(
                1 for sample in selected if sample.latency_p95_ms <= service.latency_threshold_ms
            )
            sli = compliant / len(selected)
        allowed_bad = max(1e-6, 1.0 - service.latency_target)
        burn_rate = max(0.0, (1.0 - sli) / allowed_bad)
        return ObjectiveWindowResult(
            window_minutes=window_minutes,
            sli=round(sli, 6),
            burn_rate=round(burn_rate, 2),
            status=self._status_from_burn(burn_rate),
            sample_count=len(selected),
        )

    @staticmethod
    def _select_metrics(
        metrics: list[MetricSample],
        latest_time,
        window_minutes: int,
    ) -> list[MetricSample]:
        threshold = latest_time - timedelta(minutes=window_minutes)
        return [sample for sample in metrics if parse_timestamp(sample.recorded_at) >= threshold]

    @staticmethod
    def _recent_deployment(
        deployments: list[Deployment],
        latest_time,
    ) -> Deployment | None:
        for deployment in deployments:
            if latest_time - parse_timestamp(deployment.started_at) <= timedelta(minutes=45):
                return deployment
        return None

    def _build_symptoms(
        self,
        service: Service,
        availability: ObjectiveReport,
        latency: ObjectiveReport,
        latest_sample: MetricSample,
    ) -> list[str]:
        symptoms: list[str] = []
        availability_30m = self._window_for(availability, 30)
        latency_30m = self._window_for(latency, 30)
        if availability_30m and availability_30m.burn_rate >= 1.0:
            symptoms.append(
                f"{service.display_name} is burning availability error budget at {availability_30m.burn_rate}x over 30 minutes."
            )
        if latency_30m and latency_30m.burn_rate >= 1.0:
            symptoms.append(
                f"Latency SLO is degrading with p95 now at {latest_sample.latency_p95_ms:.0f} ms."
            )
        if latest_sample.saturation >= 0.85:
            symptoms.append(f"Saturation is elevated at {latest_sample.saturation:.0%}.")
        if not symptoms:
            symptoms.append("All tracked objectives are inside their current budgets.")
        return symptoms

    def _suspected_cause(
        self,
        severity: str,
        availability: ObjectiveReport,
        latency: ObjectiveReport,
        latest_sample: MetricSample,
        recent_deployment: Deployment | None,
    ) -> str:
        if severity == "normal":
            return "No active regression detected."
        if recent_deployment is not None:
            return (
                f"Regression aligns with recent deployment {recent_deployment.version} "
                f"from change {recent_deployment.change_ref}."
            )
        if latest_sample.saturation >= 0.85:
            return "Capacity pressure is likely amplifying latency and error budget burn."
        if self._window_for(availability, 30) and self._window_for(availability, 30).burn_rate >= (
            self._window_for(latency, 30).burn_rate if self._window_for(latency, 30) else 0.0
        ):
            return "Availability burn dominates, suggesting an application or dependency error spike."
        return "Latency burn dominates, suggesting a hot path, downstream, or database bottleneck."

    def _recommended_actions(
        self,
        severity: str,
        latest_sample: MetricSample,
        recent_deployment: Deployment | None,
        availability: ObjectiveReport,
        latency: ObjectiveReport,
    ) -> list[str]:
        actions: list[str] = []
        if severity in {"critical", "high"}:
            actions.append("Page the owning team and freeze additional changes.")
        if recent_deployment is not None:
            actions.append(
                f"Compare deployment {recent_deployment.version} against the last known-good release and prepare rollback."
            )
        if latest_sample.saturation >= 0.85:
            actions.append("Scale the service or enable load shedding before latency cascades further.")
        if self._window_for(availability, 5) and self._window_for(availability, 5).burn_rate >= 1.0:
            actions.append("Inspect recent error logs, upstream dependencies, and circuit breaker behavior.")
        if self._window_for(latency, 5) and self._window_for(latency, 5).burn_rate >= 1.0:
            actions.append("Trace the slow path and inspect database or cache hotspots.")
        if not actions:
            actions.append("Continue monitoring current burn rates and verify telemetry quality.")

        deduped: list[str] = []
        for action in actions:
            if action not in deduped:
                deduped.append(action)
        return deduped

    def _incident_summary(self, report: ServiceReport, objectives: list[str]) -> str:
        if objectives:
            joined = ", ".join(objectives)
            return f"{report.service.display_name} is degraded across {joined}."
        return f"{report.service.display_name} is degraded."

    @staticmethod
    def _window_for(report: ObjectiveReport, minutes: int) -> ObjectiveWindowResult | None:
        for window in report.windows:
            if window.window_minutes == minutes:
                return window
        return None

    @staticmethod
    def _status_from_burn(burn_rate: float) -> str:
        if burn_rate >= 14.0:
            return "critical"
        if burn_rate >= 6.0:
            return "high"
        if burn_rate >= 3.0:
            return "medium"
        if burn_rate >= 1.0:
            return "warning"
        return "healthy"

    def _severity_from_burn(self, burn_rate: float, saturation: float) -> str:
        if burn_rate >= 14.0:
            return "critical"
        if burn_rate >= 6.0:
            return "high"
        if burn_rate >= 3.0 or saturation >= 0.9:
            return "medium"
        if burn_rate >= 1.0 or saturation >= 0.8:
            return "warning"
        return "normal"

