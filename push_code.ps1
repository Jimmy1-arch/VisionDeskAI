$git = "C:\Program Files\Git\cmd\git.exe"
Write-Host "Configuring Git..."
& $git config --global user.name "Jimmy George"
& $git config --global user.email "jimmygeorge10031976@gmail.com"

Write-Host "Fetching from GitHub..."
& $git remote add origin https://github.com/Jimmy1-arch/VisionDeskAI.git 2>$null
& $git fetch origin

Write-Host "Syncing your amazing new README..."
& $git reset --hard origin/main

Write-Host "Adding your code..."
& $git add .

Write-Host "Committing your code..."
& $git commit -m "Initial code commit"

Write-Host "Pushing to GitHub (Please check for a Login popup!)..."
& $git branch -M main
& $git push -u origin main

Write-Host "Done! Press any key to exit..."
$Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
