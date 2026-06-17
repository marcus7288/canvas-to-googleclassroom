#!/usr/bin/env python3
"""
canvas-to-googleclassroom
=========================
Convert a Canvas .imscc export into a browsable HTML reference package.

Quick start
-----------
    pip install -r requirements.txt
    python main.py course_export.imscc

This generates a folder of HTML files organised by module that you can open
in any browser and use as a reference while setting up your Google Classroom
course manually.

Options
-------
  --output-dir DIR     Where to write the HTML package  [default: current directory]
  --dry-run            Parse the file and show a summary without writing anything
"""

import argparse
import sys


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Convert a Canvas .imscc export to a local HTML reference package.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "imscc_file",
        help="Path to the Canvas .imscc export file",
    )
    parser.add_argument(
        "--output-dir",
        default=".",
        metavar="DIR",
        help="Directory to write the HTML package into  [default: current directory]",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse the .imscc file and print a summary without writing any files",
    )

    args = parser.parse_args()

    try:
        from canvas_importer.parser import IMSCCParser
        from canvas_importer.html_exporter import HTMLExporter

        print(f"Parsing {args.imscc_file} …")
        course = IMSCCParser(args.imscc_file).parse()

        print(f"\nCourse : {course.info.title}")
        print(f"  Modules     : {len(course.modules)}")
        print(f"  Assignments : {len(course.assignments)}")
        print(f"  Discussions : {len(course.discussions)}")
        print(f"  Quizzes     : {len(course.quizzes)}")
        print(f"  Pages       : {len(course.pages)}")
        print(f"  Links       : {len(course.external_urls)}")

        if args.dry_run:
            print("\n[DRY RUN] No files written.")
            return

        exporter = HTMLExporter(course, output_dir=args.output_dir, imscc_path=args.imscc_file)
        out_path = exporter.export()
        print(f"\nHTML package written to:\n  {out_path}")
        print("\nOpen index.html in that folder to browse your course.")

    except FileNotFoundError as exc:
        print(f"\nError: {exc}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
