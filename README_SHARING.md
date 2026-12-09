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

5. **Feedback emails (optional but recommended).** Visitors can send feedback and change
   requests from the bottom of the page. Every message is saved in
   `data\feedback\feedback.jsonl` on this PC; to also get each one in Gmail:
   - Turn on 2-Step Verification for your Google account (required for app passwords).
   - Create an app password at <https://myaccount.google.com/apppasswords>
     (name it `JobMatch AI`). Google shows a 16-letter password once.
   - Add this to `.streamlit\secrets.toml`, below the `app_password` line:

     ```toml
     [feedback]
     gmail_address = "your-address@gmail.com"
     gmail_app_password = "the 16-letter app password"
     ```

   - Restart the app. The app password only lets the app send mail; you can revoke it on the
     same Google page at any time.

## Every time you want to share it

1. Double-click **Share JobMatch AI** on the Desktop (it runs `Start-PublicDemo.ps1`).
   Right after a restart that's fine: it waits for Tailscale and Ollama to come up, and
   clears anything left over from a session that did not stop cleanly.
2. It starts the app, opens the link, then checks the link from the public internet
   (every Tailscale relay address, plus the live connection the app needs). Wait for
   **READY**; the link, for example `https://jobmatch.tailXXXX.ts.net/`, is then copied to
   the clipboard. Send that link and the password.
3. Press **Ctrl+C** or close the window to take the link offline.

## Opening it to everyone for a while

To let anyone use the shared copy without the password, run in PowerShell
from the project folder:

```powershell
.\Open-PublicDemo.ps1            # open for 24 hours
.\Open-PublicDemo.ps1 -Status    # is it open, and for how long?
.\Open-PublicDemo.ps1 -Close     # ask for the password again now
```

It takes effect at once, with no restart, and the password comes back by
itself when the time is up. `Start-PublicDemo` must still be running.

## Uploaded files are checked

Every uploaded resume is checked before the app opens it, whether or not the
password is on (see `security/upload_guard.py`):

- at most 10 MB, and only PDF, DOCX or TXT whose contents really are that type;
- no active content: PDF JavaScript, launch actions, embedded files or XFA
  forms; Word macros, ActiveX, embedded programs, remote templates, XML entity
  tricks or zip bombs;
- a Microsoft Defender scan of the saved file;
- at most 10 uploads per visitor session every 10 minutes.

Visitors only ever see the usual "couldn't read this resume" message. Each
rejection is written to `data/logs/security.log` with the file's size and
hash, never its name or content.

## After changing the code

Double-click **Update JobMatch AI** on the Desktop (it runs `Update-JobMatch.ps1`). It:

1. shows what changed,
2. runs the regression tests and **stops if any fail** (nothing is committed or restarted),
3. asks for a short description and commits to git (refuses if a password or personal file
   would be included),
4. pushes, if a remote such as GitHub has been added,
5. restarts whichever copies are running (this-PC copy and the shared copy), so the public
   link serves the new code at the same address.

## What visitors should expect

- An analysis takes about 30 seconds; if two people use it at once, the second one waits.
- Each visitor's resume and results stay in their own browser session and are processed on
  this PC. Uploads and generated PDFs are written only to temporary files that the app
  deletes right after use.
- If the PC is off, asleep, or the script is not running, the link shows an error.
