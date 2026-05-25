from __future__ import annotations

from datetime import datetime, timedelta, timezone

import boto3
from botocore.exceptions import ClientError
from strands import tool


@tool
def get_cost_summary(days: int = 30, group_by: str = "SERVICE") -> str:
    """Returns AWS spending breakdown for the past N days, grouped by a cost dimension.

    Args:
        days: Number of past days to analyze (1-365). Defaults to 30.
        group_by: Grouping dimension - SERVICE, LINKED_ACCOUNT, REGION, or INSTANCE_TYPE.
    """
    try:
        ce = boto3.client("ce", region_name="us-east-1")
        end = datetime.now(timezone.utc).date()
        start = end - timedelta(days=days)

        response = ce.get_cost_and_usage(
            TimePeriod={"Start": str(start), "End": str(end)},
            Granularity="MONTHLY" if days > 31 else "DAILY",
            Metrics=["AmortizedCost"],
            GroupBy=[{"Type": "DIMENSION", "Key": group_by}],
        )

        totals: dict[str, float] = {}
        for period in response["ResultsByTime"]:
            for group in period.get("Groups", []):
                key = group["Keys"][0]
                amount = float(group["Metrics"]["AmortizedCost"]["Amount"])
                totals[key] = totals.get(key, 0.0) + amount

        sorted_totals = sorted(totals.items(), key=lambda x: x[1], reverse=True)
        grand_total = sum(v for _, v in sorted_totals)

        lines = [
            f"AWS Cost Summary ({days} days) - Total: ${grand_total:.2f}",
            f"Period: {start} to {end} | Grouped by: {group_by}",
            "",
        ]
        for service, cost in sorted_totals[:15]:
            pct = (cost / grand_total * 100) if grand_total else 0
            lines.append(f"  {service:<45} ${cost:>10.2f}  ({pct:.1f}%)")
        if len(sorted_totals) > 15:
            other = sum(v for _, v in sorted_totals[15:])
            lines.append(f"  {'[Other services]':<45} ${other:>10.2f}")

        return "\n".join(lines)
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code in ("AccessDeniedException", "AuthFailure"):
            return "Permission denied. Required IAM action: ce:GetCostAndUsage"
        return f"Cost Explorer error ({code}): {e.response['Error']['Message']}"
    except Exception as e:
        return f"Unexpected error in get_cost_summary: {e}"


@tool
def detect_cost_anomalies(days: int = 30) -> str:
    """Detects unusual AWS spending spikes using AWS Cost Anomaly Detection ML models.

    Args:
        days: Number of past days to scan for anomalies. Defaults to 30.
    """
    try:
        ce = boto3.client("ce", region_name="us-east-1")
        end = datetime.now(timezone.utc).date()
        start = end - timedelta(days=days)

        response = ce.get_anomalies(
            DateInterval={"StartDate": str(start), "EndDate": str(end)},
            TotalImpact={"NumericOperator": "GREATER_THAN", "StartValue": 10.0},
            MaxResults=20,
        )

        anomalies = response.get("Anomalies", [])
        if not anomalies:
            return f"No cost anomalies detected in the past {days} days. Spend pattern looks normal."

        lines = [f"[ALERT] {len(anomalies)} cost anomaly/anomalies detected in the past {days} days:\n"]
        for a in anomalies:
            impact = a["Impact"].get("TotalImpact", 0)
            expected = a["Impact"].get("TotalExpectedSpend", 0)
            period_start = a.get("AnomalyStartDate", "unknown")
            period_end = a.get("AnomalyEndDate", "ongoing")
            score = a.get("AnomalyScore", {}).get("CurrentScore", 0)
            causes = a.get("RootCauses", [{}])
            cause = f"{causes[0].get('Service', '?')} / {causes[0].get('Region', '?')}" if causes else "unknown"
            lines += [
                f"  Period:  {period_start} → {period_end}",
                f"  Impact:  ${impact:.2f} above expected ${expected:.2f}  (anomaly score: {score:.2f})",
                f"  Cause:   {cause}",
                "",
            ]

        return "\n".join(lines)
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code in ("AccessDeniedException", "AuthFailure"):
            return "Permission denied. Required IAM action: ce:GetAnomalies"
        return f"Anomaly detection error ({code}): {e.response['Error']['Message']}"
    except Exception as e:
        return f"Unexpected error in detect_cost_anomalies: {e}"


@tool
def check_budget_status() -> str:
    """Checks all configured AWS Budgets and their current spend vs limit, flagging budgets at 80%+ utilization."""
    try:
        account_id = boto3.client("sts").get_caller_identity()["Account"]
        budgets_client = boto3.client("budgets", region_name="us-east-1")

        all_budgets: list = []
        token = None
        while True:
            kwargs: dict = {"AccountId": account_id, "MaxResults": 100}
            if token:
                kwargs["NextToken"] = token
            response = budgets_client.describe_budgets(**kwargs)
            all_budgets.extend(response.get("Budgets", []))
            token = response.get("NextToken")
            if not token:
                break

        if not all_budgets:
            return "No AWS Budgets configured. Create budgets at: AWS Console → Billing → Budgets"

        lines = [f"AWS Budgets ({len(all_budgets)} configured):\n"]
        alerts = 0
        for b in all_budgets:
            name = b["BudgetName"]
            limit = b.get("BudgetLimit", {})
            spend = b.get("CalculatedSpend", {})
            actual = float(spend.get("ActualSpend", {}).get("Amount", 0))
            forecast = float(spend.get("ForecastedSpend", {}).get("Amount") or 0)
            limit_amt = float(limit.get("Amount", 0))
            currency = limit.get("Unit", "USD")
            pct = (actual / limit_amt * 100) if limit_amt else 0
            flag = "[ALERT]" if pct >= 80 else "[ OK  ]"
            if pct >= 80:
                alerts += 1
            lines.append(f"  {flag} {name}")
            lines.append(
                f"         Limit: {currency} {limit_amt:.2f} | Actual: {currency} {actual:.2f} ({pct:.1f}%) | Forecast: {currency} {forecast:.2f}"
            )

        if alerts:
            lines.insert(1, f"[!] {alerts} budget(s) at ≥80% utilization - review recommended\n")

        return "\n".join(lines)
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code in ("AccessDeniedException", "AuthFailure"):
            return "Permission denied. Required IAM action: budgets:ViewBudget"
        return f"Budgets error ({code}): {e.response['Error']['Message']}"
    except Exception as e:
        return f"Unexpected error in check_budget_status: {e}"
