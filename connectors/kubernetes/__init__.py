"""Kubernetes mock adapter. No cluster, client, or Docker socket."""

from kubernetes.adapter import K8S_PRESSURE_ID, KubernetesAdapter

__all__ = ["K8S_PRESSURE_ID", "KubernetesAdapter"]
