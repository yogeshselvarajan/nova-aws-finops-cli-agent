from __future__ import annotations

from datetime import datetime, timedelta, timezone

import boto3
from botocore.exceptions import ClientError
from strands import tool


@tool
def find_idle_ec2_instances(region: str = "us-east-1") -> str:
    """Finds running EC2 instances with average CPU below 5% over 14 days - potential cost waste.

    Args:
        region: AWS region to scan (e.g., us-east-1, ap-south-1). Defaults to us-east-1.
    """
    try:
        ec2 = boto3.client("ec2", region_name=region)
        cw = boto3.client("cloudwatch", region_name=region)

        resp = ec2.describe_instances(
            Filters=[{"Name": "instance-state-name", "Values": ["running"]}]
        )
        instances = [inst for r in resp["Reservations"] for inst in r["Instances"]]

        if not instances:
            return f"No running EC2 instances found in {region}."

        end_time = datetime.now(timezone.utc)
        start_time = end_time - timedelta(days=14)

        capped = instances[:20]
        queries = [
            {
                "Id": f"m{i}",
                "MetricStat": {
                    "Metric": {
                        "Namespace": "AWS/EC2",
                        "MetricName": "CPUUtilization",
                        "Dimensions": [{"Name": "InstanceId", "Value": inst["InstanceId"]}],
                    },
                    "Period": 86400,
                    "Stat": "Average",
                },
                "ReturnData": True,
            }
            for i, inst in enumerate(capped)
        ]

        cw_resp = cw.get_metric_data(
            MetricDataQueries=queries, StartTime=start_time, EndTime=end_time
        )

        cpu_by_id: dict[str, float] = {}
        for result in cw_resp["MetricDataResults"]:
            idx = int(result["Id"][1:])
            if result["Values"]:
                cpu_by_id[capped[idx]["InstanceId"]] = sum(result["Values"]) / len(result["Values"])

        idle = []
        for inst in capped:
            iid = inst["InstanceId"]
            avg_cpu = cpu_by_id.get(iid)
            if avg_cpu is not None and avg_cpu < 5.0:
                tags = {t["Key"]: t["Value"] for t in inst.get("Tags", [])}
                idle.append(
                    {
                        "id": iid,
                        "type": inst["InstanceType"],
                        "avg_cpu": avg_cpu,
                        "name": tags.get("Name", "unnamed"),
                        "launched": str(inst.get("LaunchTime", ""))[:10],
                    }
                )

        if not idle:
            checked = min(len(instances), 20)
            return f"No idle instances in {region}. All {checked} checked instances have CPU > 5% (14-day avg)."

        lines = [f"[ALERT] {len(idle)} idle EC2 instance(s) in {region} (avg CPU < 5% over 14 days):\n"]
        for inst in sorted(idle, key=lambda x: x["avg_cpu"]):
            lines.append(
                f"  {inst['id']}  {inst['type']:<14}  avg_cpu={inst['avg_cpu']:.2f}%  "
                f"name={inst['name']}  launched={inst['launched']}"
            )
        lines.append("\nRecommendation: stop, rightsize, or schedule these instances to reduce EC2 spend.")

        return "\n".join(lines)
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code in ("AccessDeniedException", "AuthFailure"):
            return "Permission denied. Required: ec2:DescribeInstances, cloudwatch:GetMetricData"
        return f"EC2/CloudWatch error ({code}): {e.response['Error']['Message']}"
    except Exception as e:
        return f"Unexpected error in find_idle_ec2_instances: {e}"


@tool
def check_security_posture(region: str = "us-east-1") -> str:
    """Scans for unrestricted inbound security group rules (0.0.0.0/0) and S3 buckets without public access blocks.

    Args:
        region: AWS region to scan security groups in. S3 scan is global. Defaults to us-east-1.
    """
    findings: list[str] = []

    try:
        ec2 = boto3.client("ec2", region_name=region)
        sg_resp = ec2.describe_security_groups(
            Filters=[{"Name": "ip-permission.cidr", "Values": ["0.0.0.0/0"]}]
        )

        risky: list[str] = []
        for sg in sg_resp["SecurityGroups"]:
            for perm in sg.get("IpPermissions", []):
                for ip_range in perm.get("IpRanges", []):
                    if ip_range.get("CidrIp") == "0.0.0.0/0":
                        from_port = perm.get("FromPort", "ALL")
                        to_port = perm.get("ToPort", "ALL")
                        proto = perm.get("IpProtocol", "-1")
                        port_desc = f"{from_port}-{to_port}" if from_port != to_port else str(from_port)
                        risky.append(
                            f"  [RISK] {sg['GroupId']} ({sg['GroupName']}) - "
                            f"port {port_desc}/{proto} open to 0.0.0.0/0"
                        )

        if risky:
            findings.append(f"Security Groups - unrestricted inbound rules in {region}:")
            findings.extend(risky)
        else:
            findings.append(f"Security Groups: no 0.0.0.0/0 inbound rules in {region}. [OK]")
    except ClientError as e:
        findings.append(f"Security Groups: scan failed ({e.response['Error']['Code']})")

    findings.append("")

    try:
        s3 = boto3.client("s3")
        buckets = s3.list_buckets().get("Buckets", [])
        public: list[str] = []

        for bucket in buckets:
            name = bucket["Name"]
            try:
                pab = s3.get_public_access_block(Bucket=name)["PublicAccessBlockConfiguration"]
                fully_blocked = all([
                    pab.get("BlockPublicAcls"),
                    pab.get("IgnorePublicAcls"),
                    pab.get("BlockPublicPolicy"),
                    pab.get("RestrictPublicBuckets"),
                ])
                if not fully_blocked:
                    public.append(f"  [RISK] s3://{name} - public access block partially or fully disabled")
            except ClientError as e:
                if e.response["Error"]["Code"] == "NoSuchPublicAccessBlockConfiguration":
                    public.append(f"  [RISK] s3://{name} - no public access block configuration exists")
                elif e.response["Error"]["Code"] in ("AccessDenied", "AllAccessDisabled"):
                    continue
                else:
                    public.append(f"  [WARN] s3://{name} - check failed ({e.response['Error']['Code']})")

        if public:
            findings.append(f"S3 Buckets - public access not fully blocked ({len(public)}/{len(buckets)}):")
            findings.extend(public)
        else:
            findings.append(f"S3 Buckets: all {len(buckets)} buckets have public access fully blocked. [OK]")
    except ClientError as e:
        findings.append(f"S3: scan failed ({e.response['Error']['Code']})")

    return "\n".join(findings)


@tool
def get_infrastructure_snapshot(region: str = "us-east-1") -> str:
    """Returns a count-by-type inventory of EC2, RDS, and Lambda resources in a given region.

    Args:
        region: AWS region to inventory. Defaults to us-east-1.
    """
    lines = [f"Infrastructure Snapshot - {region}\n"]

    try:
        ec2 = boto3.client("ec2", region_name=region)
        resp = ec2.describe_instances(
            Filters=[{"Name": "instance-state-name", "Values": ["running", "stopped", "pending"]}]
        )
        instances = [inst for r in resp["Reservations"] for inst in r["Instances"]]
        type_counts: dict[str, int] = {}
        state_counts: dict[str, int] = {}
        for inst in instances:
            itype = inst.get("InstanceType", "unknown")
            state = inst["State"]["Name"]
            type_counts[itype] = type_counts.get(itype, 0) + 1
            state_counts[state] = state_counts.get(state, 0) + 1
        lines.append(f"EC2 ({len(instances)} instances):")
        for state, count in sorted(state_counts.items()):
            lines.append(f"  {state}: {count}")
        for itype, count in sorted(type_counts.items(), key=lambda x: -x[1])[:10]:
            lines.append(f"  type/{itype}: {count}")
    except ClientError as e:
        lines.append(f"EC2: {e.response['Error']['Code']}")

    lines.append("")

    try:
        rds = boto3.client("rds", region_name=region)
        dbs = rds.describe_db_instances().get("DBInstances", [])
        engine_counts: dict[str, int] = {}
        for db in dbs:
            engine = db.get("Engine", "unknown")
            engine_counts[engine] = engine_counts.get(engine, 0) + 1
        lines.append(f"RDS ({len(dbs)} instances):")
        for engine, count in engine_counts.items():
            lines.append(f"  {engine}: {count}")
    except ClientError as e:
        lines.append(f"RDS: {e.response['Error']['Code']}")

    lines.append("")

    try:
        lam = boto3.client("lambda", region_name=region)
        funcs: list = []
        for page in lam.get_paginator("list_functions").paginate():
            funcs.extend(page.get("Functions", []))
        runtime_counts: dict[str, int] = {}
        for f in funcs:
            rt = f.get("Runtime", "unknown")
            runtime_counts[rt] = runtime_counts.get(rt, 0) + 1
        lines.append(f"Lambda ({len(funcs)} functions):")
        for rt, count in sorted(runtime_counts.items(), key=lambda x: -x[1])[:5]:
            lines.append(f"  {rt}: {count}")
    except ClientError as e:
        lines.append(f"Lambda: {e.response['Error']['Code']}")

    return "\n".join(lines)
