"""Linux mock adapter. No SSH, Ansible, or host subprocess."""

from linux.adapter import LINUX_FAILURE_ID, LinuxAdapter

__all__ = ["LINUX_FAILURE_ID", "LinuxAdapter"]
