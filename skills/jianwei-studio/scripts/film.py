"""Local production tools for Chinese science short films. Requires Python 3.10+. Video commands also require FFmpeg and FFprobe."""

import argparse
import sys
from pathlib import Path

import media
from episode import Issue, changes, compile_plan, plain, revise, scaffold


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    cmds = p.add_subparsers(dest="op", required=True)

    def sub(name, help):
        return cmds.add_parser(name, help=help, description=help)

    def episode(cmd):
        cmd.add_argument("folder", type=Path, help="Project directory containing episode.json")

    def target(cmd, mandatory=True):
        cmd.add_argument(
            "--out", type=Path, required=mandatory, help="Output directory for this run. Use a new version name each time if possible"
        )

    def font(cmd):
        cmd.add_argument(
            "--font", default="Microsoft YaHei", help="Installed Chinese font family (default Microsoft YaHei)"
        )

    sub("doctor", "Check Python, FFmpeg, FFprobe and the required filters and encoders")
    c = sub("new", "Draft an episode (defaults to 40 seconds, 24 fps and nine beats you can split or merge)")
    c.add_argument("folder", type=Path, help="Unused path for the new project")
    c.add_argument("--title", help="One-sentence question or film title")
    c.add_argument("--brief", type=Path, help="JSON brief for a new film")
    c.add_argument("--seconds", help="Total duration in seconds, rounded to the nearest frame")
    c.add_argument("--fps", type=int, help="Integer frame rate that divides 48000 evenly")
    c = sub("plan", "Check the episode and generate shot, fact and sound tables and a timeline, plus a recording script and subtitles for dialogue")
    episode(c)
    target(c, False)
    c.add_argument("--strict", action="store_true", help="Reject incomplete episode plans")
    c = sub("revise", "Copy the episode plan into a new version and record the revision scope. Source media stay in the base directory")
    episode(c)
    target(c)
    c.add_argument("--version", required=True, help="New version number")
    instructions = c.add_mutually_exclusive_group(required=True)
    instructions.add_argument("--change", default="", help="Specific change requested")
    instructions.add_argument("--brief", type=Path, help="JSON revision brief. The folder argument specifies the base project")
    c = sub("diff", "Identify changed shots, dialogue, evidence and adjacent cuts between two versions")
    c.add_argument("base", type=Path)
    c.add_argument("new", type=Path)
    c = sub("extract", "Extract a frame near the middle of each shot from aligned footage and name it by shot ID")
    episode(c)
    target(c)
    c.add_argument("picture", type=Path)
    c = sub("preview", "Make a storyboard preview with shot IDs from one still per shot")
    episode(c)
    target(c)
    font(c)
    c.add_argument("--stills", type=Path, help="Directory of PNG or JPG files named by shot ID (default project subdirectory 样帧)")
    aud = c.add_mutually_exclusive_group(required=True)
    aud.add_argument("--audio", type=Path, help="Aligned 48 kHz mono or stereo PCM WAV")
    aud.add_argument("--silent", action="store_true", help="Mark the preview as silent")
    c = sub("proof", "Cut a proof from the aligned film with audio, including one neighboring shot on each side by default")
    episode(c)
    c.add_argument("video", type=Path)
    target(c)
    c.add_argument("--first", required=True, help="First shot ID")
    c.add_argument("--last", help="Last shot ID, inclusive (defaults to the first)")
    c.add_argument("--handles", type=int, default=1, help="Number of extra shots on each side")
    c = sub("export", "Combine picture and final mix to produce subtitles, an HD film, a phone preview and technical checks")
    episode(c)
    target(c)
    font(c)
    c.add_argument(
        "--picture",
        type=Path,
        required=True,
        help="Picture with scientific annotations and no dialogue subtitles, as a video or sequence directory starting at 000000.png",
    )
    c.add_argument("--mix", type=Path, required=True, help="Final 48 kHz stereo PCM WAV mix starting at zero")
    c.add_argument(
        "--stems",
        type=Path,
        nargs=3,
        metavar=("NARRATION", "MUSIC", "EFFECTS"),
        help="Optionally check and copy three aligned PCM WAV files in the specified order",
    )
    c = sub("qc", "Check frame timestamps, video and audio specifications, possible black or frozen frames, key segment loudness and optional SRT")
    episode(c)
    c.add_argument("video", type=Path)
    target(c, False)
    c.add_argument("--srt", type=Path, help="UTF-8 SRT file to check")
    return p


def main(argv=None):
    a = parser().parse_args(argv)
    try:
        if a.op == "new":
            compile_plan(scaffold(a.folder, a.title, a.seconds, a.fps, a.brief))
        elif a.op == "doctor":
            print(plain(media.doctor()))
        elif a.op == "plan":
            compile_plan(a.folder, a.out, a.strict)
        elif a.op == "revise":
            compile_plan(revise(a.folder, a.out, a.version, a.change, a.brief))
        elif a.op == "diff":
            print(plain(changes(a.base, a.new)))
        elif a.op == "extract":
            media.extract(a.folder, a.picture, a.out)
        elif a.op == "preview":
            media.preview(a.folder, a.out, a.stills, a.audio, a.silent, a.font)
        elif a.op == "proof":
            media.proof(a.folder, a.video, a.out, a.first, a.last, a.handles)
        elif a.op == "export":
            media.export(a.folder, a.picture, a.mix, a.out, a.font, a.stems)
        elif a.op == "qc":
            media.qc(a.folder, a.video, a.out, a.srt)
    except (Issue, OSError, UnicodeError, ValueError) as err:
        print("Could not complete the operation. " + str(err), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
