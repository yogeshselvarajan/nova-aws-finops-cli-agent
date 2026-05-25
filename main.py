from __future__ import annotations

import os
import sys

os.environ["BYPASS_TOOL_CONSENT"] = "true"

import boto3
from botocore.exceptions import ClientError, NoCredentialsError


def check_aws_credentials() -> tuple[bool, str]:
    try:
        identity = boto3.client("sts", region_name="us-east-1").get_caller_identity()
        return True, f"Account: {identity['Account']} | Identity: {identity['Arn']}"
    except NoCredentialsError:
        return False, (
            "No AWS credentials found.\n\n"
            "Configure with:\n"
            "  aws configure\n\n"
            "Or export:\n"
            "  AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY / AWS_DEFAULT_REGION"
        )
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code in ("InvalidClientTokenId", "AuthFailure", "AccessDenied"):
            return False, (
                f"Credentials invalid or insufficient ({code}).\n\n"
                "NOVA requires these minimum IAM permissions:\n\n"
                "  FinOps:     ce:GetCostAndUsage, ce:GetAnomalies, budgets:ViewBudget\n"
                "  Operations: ec2:DescribeInstances, ec2:DescribeSecurityGroups,\n"
                "              cloudwatch:GetMetricData, rds:DescribeDBInstances,\n"
                "              lambda:ListFunctions\n"
                "  Security:   s3:ListAllMyBuckets, s3:GetBucketPublicAccessBlock\n"
                "  Platform:   sts:GetCallerIdentity,\n"
                "              bedrock:InvokeModelWithResponseStream\n\n"
                "See README.md for the full IAM policy JSON."
            )
        return False, f"AWS error ({code}): {e.response['Error']['Message']}"
    except Exception as e:
        return False, f"Unexpected error: {e}"


def main() -> None:
    print("NOVA - Nova-powered Operations Value Advisor")
    print("Verifying AWS credentials...\n")

    ok, msg = check_aws_credentials()
    if not ok:
        print(f"[ERROR] {msg}")
        sys.exit(1)

    print(f"[OK] {msg}\n")

    from nova import NOVAAgent

    NOVAAgent().run()


if __name__ == "__main__":
    main()
