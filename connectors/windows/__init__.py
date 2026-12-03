"""Windows mock adapter. No WinRM or JEA session."""

from windows.adapter import WINDOWS_FAILURE_ID, WindowsAdapter

__all__ = ["WINDOWS_FAILURE_ID", "WindowsAdapter"]
