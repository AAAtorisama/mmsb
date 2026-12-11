#!/usr/bin/env python
"""从 Windows 凭据管理器读取 GitHub 凭据并输出 token。

Token 只打印到 stdout，由调用方（gh-sync.py）读入内存；本脚本不写磁盘、不记日志。
凭据目标名默认 ``git:https://github.com``。
"""
from __future__ import annotations

import subprocess
import sys

PS = r"""
$ErrorActionPreference = "Stop"
$sig = @"
using System;
using System.Runtime.InteropServices;
public class CredReadNative {
  [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)]
  public struct CREDENTIAL {
    public uint Flags; public uint Type; public string TargetName; public string Comment;
    public System.Runtime.InteropServices.ComTypes.FILETIME LastWritten;
    public uint CredentialBlobSize; public IntPtr CredentialBlob;
    public uint Persist; public uint AttributeCount; public IntPtr Attributes;
    public string TargetAlias; public string UserName;
  }
  [DllImport("advapi32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
  public static extern bool CredReadW(string target, uint type, uint flags, out IntPtr cred);
  [DllImport("advapi32.dll")] public static extern void CredFree(IntPtr cred);
}
"@
Add-Type $sig
$ptr = [IntPtr]::Zero
if (-not [CredReadNative]::CredReadW($env:GH_CRED_TARGET, 1, 0, [ref]$ptr)) {
  [Console]::Error.WriteLine("credential not found")
  exit 3
}
try {
  $cred = [System.Runtime.InteropServices.Marshal]::PtrToStructure($ptr, [type][CredReadNative+CREDENTIAL])
  $bytes = New-Object byte[] $cred.CredentialBlobSize
  [System.Runtime.InteropServices.Marshal]::Copy($cred.CredentialBlob, $bytes, 0, $cred.CredentialBlobSize)
  [Console]::Out.Write([System.Text.Encoding]::UTF8.GetString($bytes).Trim())
} finally {
  [CredReadNative]::CredFree($ptr)
}
"""


def main() -> int:
    target = sys.argv[1] if len(sys.argv) > 1 else "git:https://github.com"
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            PS,
        ],
        capture_output=True,
        text=False,
        env={**__import__("os").environ, "GH_CRED_TARGET": target},
    )
    if result.returncode != 0:
        sys.stderr.write("无法读取 GitHub 凭据（凭据管理器中没有对应条目或被拒绝）\n")
        return 3
    raw = result.stdout
    if b"\x00" in raw:
        token = raw.decode("utf-16-le", "ignore").strip("\ufeff\x00 \r\n\t")
    else:
        token = raw.decode("utf-8", "ignore").strip()
    if not token:
        sys.stderr.write("凭据内容为空\n")
        return 3
    sys.stdout.write(token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())