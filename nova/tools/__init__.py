from __future__ import annotations

from nova.tools.builtins import calculator, current_time
from nova.tools.cost import check_budget_status, detect_cost_anomalies, get_cost_summary
from nova.tools.ops import (
    check_security_posture,
    find_idle_ec2_instances,
    get_infrastructure_snapshot,
)

ALL_TOOLS = [
    get_cost_summary,
    detect_cost_anomalies,
    check_budget_status,
    find_idle_ec2_instances,
    check_security_posture,
    get_infrastructure_snapshot,
    calculator,
    current_time,
]

__all__ = ["ALL_TOOLS"]
