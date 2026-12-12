"""接收管线：MLLP 解帧 → HL7 扫描 → 路由 → 落册。

无在途原单的孤立 ACK 走独立支路（见 ``ledger.orphan_ack``）：整帧不进
正式落地册、不进在途，只冻结原始字节进留证廊并累加拒纳数。该判定与
落地册、入站提示区共用同一份关联结果，避免任一面假绿。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from mllpbench.framing.mllp_codec import MllpFrameError, unwrap_lenient, wrap_hl7_body
from mllpbench.framing.stream_scanner import scan_stream
from mllpbench.hl7.scanner import Hl7ScanError, scan_message
from mllpbench.hl7.validators import (
    validate_ack_code,
    validate_obr_chain,
    validate_pid_registered,
    validate_structure,
    validate_version,
)
from mllpbench.ledger.book import LandingBook
from mllpbench.ledger.orphan_ack import OrphanAckCorridor, analyze_ack
from mllpbench.ledger.status_codes import (
    ACKED,
    IN_TRANSIT,
    LANDED,
    NACKED,
    QUARANTINED,
    REJECTED,
)
from mllpbench.router.engine import RouterEngine
from mllpbench.settings import QUEUE_HARD_LIMIT, QUEUE_SOFT_LIMIT
from mllpbench.store.repos import PatientRepo, QueueStatsRepo, RejectRepo, dumps_issues

ORPHAN_ACK_ISSUE = "orphan_ack_without_in_flight"


@dataclass
class IngestReport:
    frames: int = 0
    message_id: int | None = None
    control_id: str = ""
    status: str = ""
    issues: list[str] = field(default_factory=list)
    route_profile: str = ""
    next_hop: str = ""
    ack_referenced_control_id: str = ""
    orphan_version: int | None = None
    orphan_version_id: int | None = None
    green_ok: bool = False


class IngestPipeline:
    def __init__(self, store) -> None:
        self.store = store
        self.book = LandingBook(store)
        self.patients = PatientRepo(store)
        self.rejects = RejectRepo(store)
        self.queue = QueueStatsRepo(store)
        self.router = RouterEngine()
        self.orphans = OrphanAckCorridor(store)

    def ingest_bytes(self, blob: bytes, *, source_facility: str = "LAB") -> list[IngestReport]:
        scan = scan_stream(blob)
        reports: list[IngestReport] = []
        for frame in scan.frames:
            reports.append(
                self._ingest_frame(
                    frame.text(), raw=frame.raw, source_facility=source_facility
                )
            )
        if scan.issues and not reports:
            rep = IngestReport(issues=scan.issues)
            reports.append(rep)
        return reports

    def ingest_text(self, text: str, *, source_facility: str = "LAB") -> IngestReport:
        return self._ingest_frame(text, raw=text.encode("utf-8"), source_facility=source_facility)

    # ---- 主分派 ---------------------------------------------------------
    def _ingest_frame(
        self, text: str, *, raw: bytes, source_facility: str
    ) -> IngestReport:
        report = IngestReport()
        try:
            msg = scan_message(text)
        except Hl7ScanError as err:
            report.issues.append(str(err))
            self.rejects.add("", "hl7_scan", str(err))
            report.status = REJECTED
            return report

        analysis = analyze_ack(msg)
        if analysis.is_ack:
            return self._ingest_ack(msg, analysis, text=text, raw=raw, report=report)
        return self._ingest_message(msg, text=text, source_facility=source_facility, report=report)

    # ---- 孤立 ACK 支路 --------------------------------------------------
    def _ingest_ack(self, msg, analysis, *, text: str, raw: bytes, report: IngestReport) -> IngestReport:
        report.control_id = msg.control_id()
        report.ack_referenced_control_id = analysis.referenced_control_id
        report.route_profile = "ACK_LOOP"
        report.next_hop = "TEST"
        report.issues.extend(analysis.issues)
        if analysis.ack_code:
            report.issues.extend(validate_ack_code(analysis.ack_code))

        parent = self.book.messages.by_control_in_transit(analysis.referenced_control_id)
        if parent is None:
            # 无在途原单：整帧留证拒纳，正式落地册零增、不进在途。
            issues = list(dict.fromkeys(report.issues + [ORPHAN_ACK_ISSUE]))
            version = self.orphans.quarantine(
                raw=raw,
                payload_text=text,
                control_id=analysis.referenced_control_id,
                ack_code=analysis.ack_code,
                issues=issues,
            )
            report.status = QUARANTINED
            report.issues = issues
            report.orphan_version = int(version["version"])
            report.orphan_version_id = int(version["id"])
            report.green_ok = False
            return report

        # 有在途原单：按应答码推进原单状态，ACK 作为关联回执入册。
        final_status = ACKED if analysis.ack_code in ("AA", "CA", "") else NACKED
        self.book.messages.update_status(int(parent["id"]), final_status)
        report.message_id = self.book.record_inbound(
            control_id=analysis.referenced_control_id,
            message_type="ACK",
            payload_text=text,
            route_profile="ACK_LOOP",
            status=final_status,
            issues_json=dumps_issues(report.issues),
        )
        report.status = final_status
        report.green_ok = final_status == ACKED
        return report

    # ---- 普通消息支路（既有行为） --------------------------------------
    def _ingest_message(
        self, msg, *, text: str, source_facility: str, report: IngestReport
    ) -> IngestReport:
        control_id = msg.control_id()
        report.control_id = control_id
        report.issues.extend(msg.issues)
        report.issues.extend(validate_structure(msg))
        report.issues.extend(validate_version(msg))
        report.issues.extend(validate_pid_registered(msg, self.patients.all_ids()))
        report.issues.extend(validate_obr_chain(msg))
        decision = self.router.decide(msg, source_facility=source_facility)
        report.route_profile = decision.profile_code
        report.next_hop = decision.next_hop
        report.issues.extend(decision.issues)
        depth = self.book.messages.count_in_transit()
        self.queue.bump_depth(depth + 1)
        if depth >= QUEUE_SOFT_LIMIT:
            report.issues.append("quota_soft")
        if depth >= QUEUE_HARD_LIMIT:
            report.issues.append("quota_hard")
        status = IN_TRANSIT if decision.accepted else REJECTED
        if decision.accepted and not report.issues:
            status = LANDED
        message_id = self.book.record_inbound(
            control_id=control_id or f"anon-{len(text)}",
            message_type=msg.message_type(),
            payload_text=text,
            route_profile=decision.profile_code,
            status=status,
            issues_json=dumps_issues(report.issues),
        )
        report.message_id = message_id
        report.status = status
        report.green_ok = status == LANDED
        if status == REJECTED:
            self.rejects.add(control_id, "route_or_validate", json.dumps(report.issues, ensure_ascii=False))
        return report

    def ingest_ack_only(self, text: str) -> IngestReport:
        """仅诊断 ACK，不写任何册；孤立判定与主支路同源。"""
        report = IngestReport()
        try:
            msg = scan_message(text)
        except Hl7ScanError as err:
            report.issues.append(str(err))
            return report
        analysis = analyze_ack(msg)
        report.control_id = msg.control_id()
        report.ack_referenced_control_id = analysis.referenced_control_id
        report.issues.extend(analysis.issues)
        if analysis.ack_code:
            report.issues.extend(validate_ack_code(analysis.ack_code))
        parent = self.book.messages.by_control_in_transit(analysis.referenced_control_id)
        if parent is None:
            report.issues.append(ORPHAN_ACK_ISSUE)
            report.status = QUARANTINED
        return report

    def wrap_preview(self, text: str) -> dict:
        try:
            raw = wrap_hl7_body(text)
        except MllpFrameError as err:
            return {"ok": False, "error": str(err)}
        frame, rest, warnings = unwrap_lenient(raw)
        return {
            "ok": True,
            "byte_length": len(raw),
            "warnings": warnings,
            "rest_length": len(rest),
            "frame_bytes": len(frame.payload) if frame else 0,
        }
