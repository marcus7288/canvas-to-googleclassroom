# Canvas to Google Classroom — Step-by-Step Guide

This tool reads a Canvas course export file (`.imscc`) and produces a folder of
HTML files organised by module. Open the folder in your browser to see all your
course content — assignments, discussions, quizzes, pages, and links — neatly
laid out so you can recreate the course in Google Classroom.

**No Google account setup. No API keys. No internet connection needed to run it.**

---

## What you need before you start

| Requirement | How to check |
|---|---|
| Python 3.8 or newer | Open a terminal and run `python --version` |
| The project files | Download or clone this repository |
| Your Canvas `.imscc` export file | See Step 1 below |

---

## Step 1 — Export your course from Canvas

1. Log in to Canvas and open the course you want to move.
2. Click **Settings** in the left sidebar.
3. Scroll down to the bottom and click **Export Course Content**.
4. Under "Export Type" select **Common Cartridge 1.1**.
5. Click **Create Export**.
6. Wait for the export to finish (you may get an email when it's ready).
7. Click **Download** and save the `.imscc` file somewhere you can find it
   (for example, your Desktop).

---

## Step 2 — Download the project files

**Option A — Download as a ZIP (no Git required)**

1. Go to the repository page on GitHub.
2. Click the green **Code** button → **Download ZIP**.
3. Unzip the downloaded file.
4. You will have a folder called `canvas-to-googleclassroom` (or similar).

**Option B — Clone with Git**

```bash
git clone https://github.com/marcus7288/canvas-to-googleclassroom.git
```

---

## Step 3 — Open a terminal in the project folder

**Mac**
1. Open **Finder** and navigate to the `canvas-to-googleclassroom` folder.
2. Right-click the folder → **New Terminal at Folder**.

**Windows**
1. Open **File Explorer** and navigate to the `canvas-to-googleclassroom` folder.
2. Click the address bar at the top, type `cmd`, and press **Enter**.

**Linux**
```bash
cd canvas-to-googleclassroom
```

All commands below are typed into this terminal window.

---

## Step 4 — Install Python dependencies

Run this command once to install the required libraries:

```bash
pip install -r requirements.txt
```

If `pip` is not found, try:

```bash
pip3 install -r requirements.txt
```

You should see a list of packages being installed. This only needs to be done
once.

---

## Step 5 — Preview your course (optional but recommended)

Run the tool with `--dry-run` to see what it found in your export file before
writing anything:

```bash
python main.py "course_export.imscc" --dry-run
```

Replace `course_export.imscc` with the actual path to your file. If your file
is on the Desktop, that looks like:

**Mac / Linux:**
```bash
python main.py ~/Desktop/course_export.imscc --dry-run
```

**Windows:**
```cmd
python main.py %USERPROFILE%\Desktop\course_export.imscc --dry-run
```

You will see a summary like this:

```
Parsing course_export.imscc …

Course : Introduction to Biology
  Modules     : 4
  Assignments : 12
  Discussions : 6
  Quizzes     : 3
  Pages       : 18
  Links       : 5

[DRY RUN] No files written.
```

If everything looks right, move on to Step 6.

---

## Step 6 — Generate the HTML package

Run the same command without `--dry-run`:

**Mac / Linux:**
```bash
python main.py ~/Desktop/course_export.imscc
```

**Windows:**
```cmd
python main.py %USERPROFILE%\Desktop\course_export.imscc
```

The tool will print where it saved the files:

```
Parsing course_export.imscc …

Course : Introduction to Biology
  Modules     : 4
  Assignments : 12
  Discussions : 6
  Quizzes     : 3
  Pages       : 18
  Links       : 5

HTML package written to:
  /Users/yourname/canvas-to-googleclassroom/Introduction_to_Biology

Open index.html in that folder to browse your course.
```

By default the output folder is created inside the project directory. To save
it somewhere else, add `--output-dir`:

```bash
# Save to your Desktop
python main.py ~/Desktop/course_export.imscc --output-dir ~/Desktop
```

---

## Step 7 — Open the HTML package in your browser

1. Open **Finder** (Mac) or **File Explorer** (Windows).
2. Navigate to the output folder (e.g. `Introduction_to_Biology`).
3. Double-click **index.html**.

Your course opens in your default web browser. You will see:

- A **course overview page** listing all modules as clickable cards.
- **Module pages** showing every item in that module with colour-coded labels
  (green = Assignment, blue = Discussion, orange = Quiz, purple = Page, teal = Link).
- **Individual item pages** showing the full content — description, due date,
  point value — with Previous / Next navigation between items.

---

## Step 8 — Use it to set up Google Classroom

With the HTML package open in your browser, set up your Google Classroom course
alongside it:

1. Go to [classroom.google.com](https://classroom.google.com) and create a new
   course with the same name.
2. Create **Topics** in Classroom that match each module shown on the index page.
3. For each assignment, open the item page in your browser, then create a
   matching assignment in Classroom — copy the title, description, due date, and
   point value.
4. For quizzes, create an assignment in Classroom and attach a new
   **Google Form** for the questions.
5. For pages, create a **Material** in Classroom and paste the content.
6. For external links, create a **Material** in Classroom and add the URL.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `python: command not found` | Try `python3` instead of `python` |
| `pip: command not found` | Try `pip3` or `python -m pip` |
| `ModuleNotFoundError` | Make sure you ran `pip install -r requirements.txt` in Step 4 |
| `FileNotFoundError: course_export.imscc` | Check the path to your file — use the full path if needed |
| Output folder already exists | Delete or rename the old folder and run again |
| Pages show no content | The page may have used Canvas-specific embedded files that are stored separately in Canvas and were not included in the export |

---

## Output folder structure

```
Introduction_to_Biology/
├── index.html                     ← Start here — course overview
├── assets/
│   └── style.css
├── 01_Week_1_Cells/
│   ├── index.html                 ← Module item list
│   ├── 01_Cell_Diagram_Essay.html
│   ├── 02_What_is_Life.html
│   └── 03_Cell_Structure_Overview.html
├── 02_Week_2_Genetics/
│   ├── index.html
│   ├── 01_Genetics_Quiz.html
│   └── 02_Khan_Academy_Link.html
└── 99_Uncategorized/              ← Items not assigned to a module (if any)
    └── index.html
```
