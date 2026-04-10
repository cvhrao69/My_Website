


## SSH: git@github.com:cvhrao69/AI_Applications.git
## HTTPS: https://github.com/cvhrao69/AI_Applications.git
cd /home/raoc/My_Website
rm -rf .git
rm -rf My_Website
git init
git branch -M main
git remote add origin git@github.com:cvhrao69/My_Website.git
git add .
git commit -m "Initial commit - My_Website"
git push -u origin main --force


## To Sync:
## cd /Personal/AI/AI_Applications && git remote -v
## cd /Personal/AI/AI_Applications
## # 1. Check current status
## git status
## # 2. Stage all changes
## git add .
## # 3. Commit with a message
## git commit -m "File copy add, file save add, Randon display added 2026_04_01_11_27am"
## # 4. Push to GitHub
## git push origin main

