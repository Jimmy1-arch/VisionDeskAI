$git = "C:\Program Files\Git\cmd\git.exe"
Write-Host "Adding your code..."
& $git add .

Write-Host "Committing your code..."
& $git commit -m "Update README with more details"

Write-Host "Pushing to GitHub (Please check for a Login popup!)..."
& $git push origin main

Write-Host "Done! Press any key to exit..."
$Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
