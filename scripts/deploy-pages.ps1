# Publish the static frontend to the gh-pages branch.
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\deploy-pages.ps1
# Requires: git, and an "origin" remote pointing at the GitHub repository.
# After the first publish, enable GitHub Pages:
#   Settings -> Pages -> Build and deployment -> Deploy from a branch -> gh-pages / (root)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$frontend = Join-Path $projectRoot "frontend"
$origin = (git -C $projectRoot remote get-url origin).Trim()
if (-not $origin) {
    throw "No 'origin' remote configured. Run: git remote add origin <repo-url>"
}
if (-not (Test-Path (Join-Path $frontend "index.html"))) {
    throw "frontend/index.html not found."
}

$temp = Join-Path $env:TEMP ("py2exe-gh-pages-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $temp | Out-Null
try {
    Copy-Item (Join-Path $frontend "*") $temp -Recurse -Force
    Push-Location $temp
    try {
        git init -b gh-pages | Out-Null
        git add . | Out-Null
        git -c user.name="Py2EXE Deploy" -c user.email="deploy@users.noreply.github.com" commit -m "deploy: publish frontend" | Out-Null
        git remote add origin $origin
        git push --force origin gh-pages
    }
    finally {
        Pop-Location
    }
    Write-Host "Published frontend/ to the gh-pages branch of $origin"
}
finally {
    Remove-Item $temp -Recurse -Force -ErrorAction SilentlyContinue
}
