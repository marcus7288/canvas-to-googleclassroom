#!/usr/bin/env python3
"""
canvas-to-googleclassroom
=========================
Import an IMS Common Cartridge (.imscc) Canvas export into Google Classroom.

Quick start
-----------
1. Install dependencies:
       pip install -r requirements.txt

2. Enable the Google Classroom API and download OAuth 2.0 credentials:
   - Go to https://console.cloud.google.com/
   - Create a project → Enable "Google Classroom API"
   - APIs & Services → Credentials → Create OAuth client ID (Desktop app)
   - Download the JSON file and save it as  credentials.json

3. Run the importer:
       python main.py course_export.imscc

   On the first run your browser opens for a one-time Google sign-in.
   Subsequent runs reuse the cached token.json.

Options
-------
  --credentials PATH   OAuth credentials file  [default: credentials.json]
  --token PATH         Cached token file        [default: token.json]
  --course-id ID       Import into an existing course instead of creating one
  --publish            Publish items immediately (default: create as DRAFT)
  --dry-run            Parse the file and show a summary without calling the API
  --verbose            Print each created item
"""

import argparse
import sys

from canvas_importer.importer import CanvasToClassroomImporter


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Import a Canvas .imscc export into Google Classroom.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "imscc_file",
        help="Path to the Canvas .imscc export file",
    )
    parser.add_argument(
        "--credentials",
        default="credentials.json",
        metavar="PATH",
        help="OAuth 2.0 credentials JSON from Google Cloud Console  [default: credentials.json]",
    )
    parser.add_argument(
        "--token",
        default="token.json",
        metavar="PATH",
        help="Cached OAuth token file  [default: token.json]",
    )
    parser.add_argument(
        "--course-id",
        metavar="ID",
        default=None,
        help="Import into an existing Google Classroom course (by course ID)",
    )
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Publish all imported items immediately (default: DRAFT)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse the .imscc file and print a summary without calling the API",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print each created item",
    )

    args = parser.parse_args()

    importer = CanvasToClassroomImporter(
        imscc_path=args.imscc_file,
        credentials_path=args.credentials,
        token_path=args.token,
        course_id=args.course_id,
        publish=args.publish,
        dry_run=args.dry_run,
        verbose=args.verbose,
    )

    try:
        importer.run()
    except FileNotFoundError as exc:
        print(f"\nError: {exc}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
