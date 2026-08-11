# Run AFTER closing all terminals / Claude sessions that use E:\Open-tgtylab
# Turns the temporary junction into a real directory rename.
$ErrorActionPreference = 'Stop'
$old = 'E:\Open-tgtylab'
$link = 'E:\baiqi-redteam-lab'

if (-not (Test-Path $old)) {
    if (Test-Path $link) {
        Write-Host "Already aligned: $link exists and $old is gone."
        exit 0
    }
    throw "Missing $old"
}

if (Test-Path $link) {
    $item = Get-Item $link -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        cmd /c "rmdir `"$link`""
    } else {
        $resolvedLink = (Resolve-Path $link).Path
        $resolvedOld = (Resolve-Path $old).Path
        if ($resolvedLink -ne $resolvedOld) {
            throw "$link already exists as a real directory separate from $old"
        }
    }
}

Rename-Item -Path $old -NewName 'baiqi-redteam-lab'
Write-Host "OK: E:\baiqi-redteam-lab is now the real folder."
Write-Host "Reopen Claude Code / terminals from E:\baiqi-redteam-lab"
