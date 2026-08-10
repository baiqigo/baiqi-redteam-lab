# Run a command inside kali-tools with the default host proxy injected.
# Usage (quote the whole remote command if it has PowerShell-looking flags like -I):
#   .\scripts\misc\kali_exec.ps1 -- curl -sS -m 10 -I https://www.baidu.com
#   .\scripts\misc\kali_exec.ps1 -- nmap -sn 127.0.0.1
#   .\scripts\misc\kali_exec.ps1 curl -sS -m 10 https://www.baidu.com
# Override:
#   $env:KALI_DOCKER_HTTP_PROXY = "http://host.docker.internal:7890"
#   $env:KALI_DOCKER_HTTP_PROXY = ""   # clear proxy

$ErrorActionPreference = "Stop"

# Drop a leading "--" so callers can force stop-parsing: kali_exec.ps1 -- curl -I ...
$cmd = @($args)
if ($cmd.Count -gt 0 -and $cmd[0] -eq "--") {
    $cmd = $cmd[1..($cmd.Count - 1)]
}
if ($cmd.Count -eq 0) {
    Write-Error "usage: kali_exec.ps1 [--] <command> [args...]"
    exit 2
}

$container = if ($env:KALI_DOCKER_CONTAINER) { $env:KALI_DOCKER_CONTAINER } else { "kali-tools" }
if ($null -ne $env:KALI_DOCKER_HTTP_PROXY) {
    $proxy = $env:KALI_DOCKER_HTTP_PROXY
} else {
    $proxy = "http://host.docker.internal:17890"
}
$noProxy = if ($env:KALI_DOCKER_NO_PROXY) {
    $env:KALI_DOCKER_NO_PROXY
} else {
    "localhost,127.0.0.1,::1,host.docker.internal"
}

$dockerArgs = @(
    "exec",
    "-e", "http_proxy=$proxy",
    "-e", "https_proxy=$proxy",
    "-e", "HTTP_PROXY=$proxy",
    "-e", "HTTPS_PROXY=$proxy",
    "-e", "ALL_PROXY=$proxy",
    "-e", "all_proxy=$proxy",
    "-e", "NO_PROXY=$noProxy",
    "-e", "no_proxy=$noProxy",
    $container
) + $cmd

& docker @dockerArgs
exit $LASTEXITCODE
