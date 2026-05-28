# Canvas to Google Classroom Importer

Import a Canvas course export (`.imscc`) into Google Classroom in minutes.

---

## What gets imported

| Canvas | Google Classroom |
|---|---|
| Course title & description | New course (or appended to an existing one) |
| Modules | Topics |
| Assignments (title, description, due date, points) | Assignments (CourseWork) |
| Discussions | Short-answer questions (CourseWork) |
| Quizzes | Assignments with a note to re-create questions in Google Forms |
| Pages / Wiki content | Materials |
| External URLs | Materials with link |

All items are created as **Draft** by default so you can review before students see them.

---

## Step 1 — Export your course from Canvas

1. Log in to Canvas and open the course you want to export.
2. Click **Settings** in the left sidebar.
3. Scroll down and click **Export Course Content**.
4. Select **Common Cartridge 1.1** (the `.imscc` format).
5. Click **Create Export**.
6. When the export finishes, click **Download** to save the `.imscc` file to your computer.

---

## Step 2 — Enable the Google Classroom API

1. Go to the [Google Cloud Console](https://console.cloud.google.com/).
2. Click **Select a project** → **New Project**, give it a name (e.g. `canvas-importer`), click **Create**.
3. In the left menu go to **APIs & Services → Library**.
4. Search for **Google Classroom API** and click it.
5. Click **Enable**.

---

## Step 3 — Create OAuth 2.0 credentials

1. In the left menu go to **APIs & Services → Credentials**.
2. Click **+ Create Credentials → OAuth client ID**.
3. If prompted to configure the consent screen:
   - Click **Configure Consent Screen**.
   - Choose **External**, click **Create**.
   - Fill in **App name** (e.g. `Canvas Importer`) and your email, click **Save and Continue** through all steps.
   - On the **Test users** step, add your own Google account email, then click **Save and Continue**.
4. Back on the **Create OAuth client ID** screen:
   - Application type → **Desktop app**
   - Name → anything (e.g. `canvas-importer-desktop`)
   - Click **Create**.
5. Click **Download JSON** on the confirmation dialog.
6. Rename the downloaded file to `credentials.json` and place it in the same folder as `main.py`.

---

## Step 4 — Install Python and dependencies

You need **Python 3.8 or newer**.  
Check your version: `python --version`

Install the required libraries:

```bash
pip install -r requirements.txt
```

> **Tip:** Use a virtual environment to keep things tidy:
> ```bash
> python -m venv .venv
> source .venv/bin/activate   # Mac / Linux
> .venv\Scripts\activate      # Windows
> pip install -r requirements.txt
> ```

---

## Step 5 — Preview the import (dry run)

Before touching Google Classroom, run a preview to see what will be imported:

```bash
python main.py my_course_export.imscc --dry-run
```

Example output:
```
Parsing .imscc file …

Course : Introduction to Biology
  Modules     : 4
  Assignments : 12
  Discussions : 6
  Quizzes     : 4
  Pages       : 18
  Links       : 3

[DRY RUN] No changes made to Google Classroom.
```

---

## Step 6 — Run the import

```bash
python main.py my_course_export.imscc
```

**On first run** your browser will open and ask you to sign in with your Google account and grant the app permission to manage your Classroom courses.  
After you approve, a `token.json` file is saved locally — you won't need to sign in again for future imports.

The tool will print progress as it creates the course, topics, and content items.

---

## Step 7 — Review and publish in Google Classroom

1. Open [Google Classroom](https://classroom.google.com/).
2. Find the newly created course.
3. Click **Classwork** — all imported items appear there as **Drafts**.
4. Review each item. Edit descriptions, attach files, or adjust due dates as needed.
5. When ready, select items and click **Post** (or click the three-dot menu → **Post**).

---

## Common options

### Import into an existing course

If you already have a course in Google Classroom and want to add content to it, find the course ID from its URL (`https://classroom.google.com/c/COURSE_ID_HERE`) and pass it:

```bash
python main.py my_course_export.imscc --course-id 1234567890
```

### Publish items immediately (skip Draft)

```bash
python main.py my_course_export.imscc --publish
```

### Show every item as it's created

```bash
python main.py my_course_export.imscc --verbose
```

### All options at once

```bash
python main.py my_course_export.imscc \
  --credentials credentials.json \
  --token token.json \
  --course-id 1234567890 \
  --publish \
  --verbose
```

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `credentials.json not found` | Make sure the file is in the same folder as `main.py` and is named exactly `credentials.json`. |
| Browser sign-in page says "App not verified" | Click **Advanced → Go to canvas-importer (unsafe)**. This is normal for personal/test apps that haven't been submitted for Google review. |
| `403 Forbidden` from the API | Make sure you enabled the **Google Classroom API** in Step 2 and that your Google account has Teacher or Owner access to the course. |
| Items import but don't appear in Classroom | They were created as **Drafts**. Go to Classwork, look for the draft indicator, and post them. |
| Quiz questions are missing | The Classroom API does not support quiz questions. The tool creates a placeholder assignment. Re-create the questions in **Google Forms** and attach the form to the assignment. |
| `token.json` is rejected after a long time | Delete `token.json` and run the tool again to re-authenticate. |

---

## Security notes

- `credentials.json` and `token.json` contain sensitive OAuth data. **Never commit them to git** — they are already listed in `.gitignore`.
- The tool only requests the minimum Classroom scopes it needs (create courses, topics, coursework, and materials).
- No student data is read or written.
