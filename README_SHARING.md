# Sharing the app

JobMatch AI runs on this PC (it needs the local Ollama model). Tailscale Funnel gives it a
permanent public HTTPS link that works **only while `Start-PublicDemo.ps1` is running**.
Visitors must enter a password first.

## One-time setup

1. **Install Tailscale**: download the Windows installer from <https://tailscale.com/download/windows>,
   run it, and sign in (a free personal account is enough).
2. **Rename this PC in Tailscale** so the link reads well. The link uses the device name,
   and this PC is called `DANGER`.
   - Open <https://login.tailscale.com/admin/machines>, click `...` next to the PC,
     choose **Edit machine name**, turn off auto-generate, and enter `jobmatch`.
3. **Set the password visitors will use.** Create the file `.streamlit\secrets.toml` in the
   project folder containing one line:

   ```toml
   app_password = "choose-a-password"
   ```

   This file is git-ignored and stays on this PC.
4. **Enable Funnel.** The first time you run the start script, Tailscale prints a link asking
   you to enable HTTPS and Funnel for your account. Open it, approve, and the script continues.

## Every time you want to share it

1. Make sure Ollama is running.
2. In PowerShell, from the project folder:

   ```powershell
   .\Start-PublicDemo.ps1
   ```

3. It prints the public link, for example `https://jobmatch.tailXXXX.ts.net/`. Send that
   link and the password.
4. Press **Ctrl+C** or close the window to take the link offline.

## What visitors should expect

- An analysis takes about 30 seconds; if two people use it at once, the second one waits.
- Each visitor's resume and results stay in their own browser session and are processed on
  this PC. Uploads and generated PDFs are written only to temporary files that the app
  deletes right after use.
- If the PC is off, asleep, or the script is not running, the link shows an error.
