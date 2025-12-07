# GitHub Upload Commands

Run these commands in **PowerShell** (not WSL):

## Step 1: Initialize Git Repository
```powershell
git init
```

## Step 2: Add All Files
```powershell
git add .
```

## Step 3: Create Initial Commit
```powershell
git commit -m "Initial commit: STM32 OV7670 camera project"
```

## Step 4: Create GitHub Repository
1. Go to https://github.com/new
2. Create a new repository (name it `master-camera` or whatever you prefer)
3. **DO NOT** initialize with README, .gitignore, or license (we already have files)
4. Copy the repository URL (e.g., `https://github.com/yourusername/master-camera.git`)

## Step 5: Add Remote and Push
Replace `YOUR_USERNAME` and `REPO_NAME` with your actual GitHub username and repository name:

```powershell
git remote add origin https://github.com/YOUR_USERNAME/REPO_NAME.git
git branch -M main
git push -u origin main
```

If you get authentication errors, you may need to:
- Use a Personal Access Token instead of password
- Or set up SSH keys

## Alternative: Using SSH (if you have SSH keys set up)
```powershell
git remote add origin git@github.com:YOUR_USERNAME/REPO_NAME.git
git branch -M main
git push -u origin main
```

