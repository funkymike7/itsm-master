"""AWS mock adapter. No SDK and no live cloud API."""

from aws.adapter import AWS_OUTAGE_ID, AWS_WORKLOAD_ID, AwsAdapter

__all__ = ["AWS_OUTAGE_ID", "AWS_WORKLOAD_ID", "AwsAdapter"]
