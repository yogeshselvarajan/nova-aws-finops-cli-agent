![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python)
![Strands SDK](https://img.shields.io/badge/Strands_SDK-latest-orange)
![Bedrock Nova Pro](https://img.shields.io/badge/Bedrock-Nova_Pro-purple?logo=amazon-aws)
![AWS UG Madurai](https://img.shields.io/badge/AWS_UG_Madurai-Builders_Sprint-yellow)

# NOVA - Nova-powered Operations Value Advisor

*Your AWS FinOps brain: 8 live tools, parallel execution, Bedrock Nova Pro.*

> It's Monday morning. Before opening the AWS Console, you ask NOVA: *"What happened to our infrastructure this weekend?"*
> NOVA fires five parallel tools - cost anomalies, budget alerts, idle instances, security drift, infrastructure snapshot - and gives you a complete picture in one streaming response.

---

## Demo

| | |
|---|---|
| ![NOVA welcome screen](screenshots/nova-welcome.png) | ![Concurrent tools firing](screenshots/concurrent-tools.png) |
| *NOVA startup - 8 live tools ready* | *4 tools firing in parallel - morning briefing* |
| ![Anomaly detected](screenshots/anomaly-detected.png) | ![Budget status](screenshots/budget-status.png) |
| *ML-powered cost anomaly detection* | *Budget limit vs actual vs forecast* |
| ![Security posture scan](screenshots/security-posture.png) | ![Idle EC2 instances](screenshots/idle-ec2-instances.png) |
| *Security group and S3 public access scan* | *Idle instances flagged with [ALERT] for rightsizing* |

---

## Architecture

```
  You ──► main.py (credential gate)
               │
          NOVAAgent
               │
       BedrockModel (Nova Pro)  ←── boto3 adaptive retry config
               │
     Strands Agent Loop (concurrent tool execution)
               │
      ┌────────┼────────┬─────────────┬───────────┐
   FinOps    FinOps   FinOps      Ops         Ops
   cost     anomaly  budget      idle       security
  summary  detection  status   instances   posture
               │
         ObservabilityPlugin (hooks)
         StreamHandler (callback)
         Terminal (Rich UI)
```

### What Makes This Enterprise-Grade

| Feature | How It's Used |
|---|---|
| **Hooks system** | `ObservabilityPlugin(HookProvider)` captures per-tool latency via `BeforeToolCallEvent` / `AfterToolCallEvent` |
| **Concurrent tool execution** | Strands default - model fires multiple tools per turn without blocking |
| **Adaptive retry** | `botocore.config.Config(retries={"mode": "adaptive"})` handles Cost Explorer rate limits |
| **Tools sub-package** | Domain-grouped: `tools/cost.py`, `tools/ops.py`, `tools/builtins.py` |
| **Session metrics** | `result.metrics.accumulated_usage` - input/output token counts displayed on exit |
| **VALUE framework** | System prompt structures every response: Verify → Analyze → List → Uplift → Express |
| **Pagination** | `describe_budgets` and `list_functions` paginate for large accounts |
| **Batch CloudWatch** | `get_metric_data` batches all EC2 CPU queries in a single API call |

---

## The 8 Tools

### FinOps Intelligence

| Tool | AWS API | What it returns |
|---|---|---|
| `get_cost_summary(days, group_by)` | Cost Explorer `GetCostAndUsage` | AmortizedCost by service/region/account |
| `detect_cost_anomalies(days)` | Cost Explorer `GetAnomalies` | ML-detected spending spikes with root causes |
| `check_budget_status()` | Budgets `DescribeBudgets` | Each budget: limit / actual spend / forecast / % used |

### Operations Intelligence

| Tool | AWS API | What it returns |
|---|---|---|
| `find_idle_ec2_instances(region)` | EC2 + CloudWatch `GetMetricData` | Instances with avg CPU < 5% over 14 days |
| `check_security_posture(region)` | EC2 `DescribeSecurityGroups` + S3 | Open 0.0.0.0/0 rules + buckets without public access block |
| `get_infrastructure_snapshot(region)` | EC2 + RDS + Lambda | Count-by-type inventory of running resources |

### Utilities

| Tool | Source | What it does |
|---|---|---|
| `calculator` | strands_tools | Precise math for cost projections |
| `current_time` | strands_tools | Timestamp for date-relative queries |

---

## Prerequisites

### 1. AWS Account Setup
- Enable **Nova Pro** in Bedrock Model Access (us-east-1)
- Configure credentials: `aws configure`

### 2. IAM Permissions

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Sid": "NOVAFinOpsReadOnly",
    "Effect": "Allow",
    "Action": [
      "ce:GetCostAndUsage",
      "ce:GetAnomalies",
      "budgets:ViewBudget",
      "ec2:DescribeInstances",
      "ec2:DescribeSecurityGroups",
      "cloudwatch:GetMetricData",
      "cloudwatch:ListMetrics",
      "rds:DescribeDBInstances",
      "lambda:ListFunctions",
      "s3:ListAllMyBuckets",
      "s3:GetBucketPublicAccessBlock",
      "sts:GetCallerIdentity",
      "bedrock:InvokeModel",
      "bedrock:InvokeModelWithResponseStream"
    ],
    "Resource": "*"
  }]
}
```

---

## Quick Start

```bash
python -m venv .venv
source .venv/Scripts/activate   # Windows Git Bash
pip install -r requirements.txt
aws configure
python main.py
```

---

## Test Scenarios

### Monday Morning Briefing
```
> What happened to our AWS costs this weekend? Any anomalies?
```
Fires `detect_cost_anomalies` + `get_cost_summary` in parallel.

### Full Infrastructure Review
```
> Show me idle instances in us-east-1, check our security posture, and give me today's snapshot.
```
Fires `find_idle_ec2_instances` + `check_security_posture` + `get_infrastructure_snapshot` in parallel.

### Budget Alert Check
```
> Are any of our AWS budgets close to the limit?
```
Fires `check_budget_status` - shows % utilization with [ALERT] flags for ≥80%.

---

## Project Structure

```
nova-aws-finops-cli-agent/
├── nova/
│   ├── __init__.py          # Package entry - exports NOVAAgent
│   ├── config.py            # AgentConfig + BedrockModel builder
│   ├── hooks.py             # ObservabilityPlugin (HookProvider)
│   ├── prompts.py           # XML SYSTEM_PROMPT + REPORT_PROMPT
│   ├── agent.py             # NOVAAgent REPL with metrics display
│   ├── ui.py                # StreamHandler + Terminal (Rich)
│   └── tools/
│       ├── __init__.py      # ALL_TOOLS export
│       ├── cost.py          # 3 FinOps tools (Cost Explorer, Anomalies, Budgets)
│       ├── ops.py           # 3 Ops tools (Idle EC2, Security, Inventory)
│       └── builtins.py      # calculator + current_time from strands_tools
├── screenshots/             # Demo screenshots for README
├── main.py                  # Entry point: credential gate → NOVAAgent.run()
└── requirements.txt
```

---

## Commands

| Command | Action |
|---|---|
| `/report` | Generate a full FinOps session report (calls 3 tools for fresh data) |
| `/costs [N]` | Quick cost summary for past N days |
| `/history` | Show last 3 conversation turns |
| `/reset` | Clear conversation, start fresh |
| `/help` | Show this command list |
| `/quit` | Exit with token usage + tool call log |

---

## Challenge 1 → Challenge 2

| Dimension | ARIA (Challenge 1) | NOVA (Challenge 2) |
|---|---|---|
| Model | phi3.5 via Ollama (local CPU) | Nova Pro via Bedrock (cloud) |
| Tools | None | 8 tools (3 FinOps + 3 Ops + 2 utilities) |
| Observability | Streaming only | Hooks (BeforeToolCall / AfterToolCall) + token metrics |
| Package structure | Flat `aria/` package | Domain-grouped sub-package (`nova/tools/`) |
| Data | Conversation only | Live AWS APIs: Cost Explorer, CloudWatch, EC2, S3, RDS, Lambda |
| Use case | Incident triage | FinOps + security + operations intelligence |

*Built for: AWS User Group Madurai | Builders Skill Sprint - April 2026*
