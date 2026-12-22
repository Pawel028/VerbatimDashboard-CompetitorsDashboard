# Put the dashboard on Render

The code comes from GitHub. The data never goes there: you upload the data file on the dashboard's own
Data page, and Render keeps it on a private disk.

Cost: about **$7.25 a month** (smallest paid instance $7, 1 GB disk $0.25; checked December 2026, see
<https://render.com/pricing>). The dashboard never sleeps. There is also a [free variant](#the-free-variant).

## 1. Make a login

In the project folder:

```powershell
pip install -r requirements.txt
python set_password.py
```

It asks for a user name and a password and writes them to `.env` (the password only as a hash). The first user becomes the
admin, who can upload data. Run it again to add people who can only look, for example your client.

Try it: `python app.py`, open http://127.0.0.1:8060 and sign in.

## 2. Push the code

```powershell
git add .
git status          # check: no .env, no .xlsx, no .pkl in the list
git commit -m "Add login and Render setup"
git push
```

## 3. Create the service

1. On <https://dashboard.render.com> choose **New > Blueprint** and pick the GitHub repository. Render reads `render.yaml`.
2. It asks for two values. Open `.env` (`notepad .env`) and copy what comes after the first `=` on each line:
   * `DASHBOARD_USERS`: the whole long value
   * `DASHBOARD_ADMINS`: for example `pawel`

   Render makes its own `SECRET_KEY`; don't copy that one.
3. Click **Deploy Blueprint** and wait until the service is live.

## 4. Upload the data

Open the service's address (shown at the top of its Render page) and sign in as the admin. The Data page opens.
Choose `Data\competitor_data.pkl` and click **Check and upload**. The dashboard appears within half a minute.

## Later changes

* **New data**: run `python build_pickle.py`, sign in, click **Data** at the bottom of the menu and upload the new `.pkl`. A file
  that fails the checks is refused and changes nothing.
* **New code**: `git push`. Render deploys it and keeps the uploaded data.
* **Logins**: change `DASHBOARD_USERS` under the service's **Environment** tab. On your PC, `set_password.py` writes the new value.

## If something goes wrong

* **The Data page keeps coming back after an upload**: in Render, open the service and choose **Manual Deploy > Restart service**.
  The uploaded file is on the disk and is loaded at the start.
* **"That user name and password don't match"** with the right password: `DASHBOARD_USERS` was probably copied incompletely.
  Copy the whole value again, without quotes or spaces.
* **"Not allowed" on the Data page**: your user name is missing from `DASHBOARD_ADMINS`.
* **"cannot be read with pandas ..."** on upload: run `pip install -U pandas` on your PC, then `python build_pickle.py` again.

## The free variant

$0, but the dashboard sleeps after 15 minutes without visitors and then takes about a minute to wake, and Render advises
against it for production (<https://render.com/docs/free>). In `render.yaml`, use `plan: free` and remove the `disk` block and
`COMPETITOR_DATA_DIR`. There is no disk to upload to, so add the data as a secret file instead: copy it with
`Get-Content Data\competitor_data.txt -Raw | Set-Clipboard`, then in Render open **Environment > Secret Files > Add file**, name it
`competitor_data.txt` and paste.
