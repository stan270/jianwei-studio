"""中文科普短片的本地制片助手。Python 3.10+，视频命令另需 FFmpeg 和 FFprobe。"""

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
        cmd.add_argument("folder", type=Path, help="包含 episode.json 的项目目录")

    def target(cmd, mandatory=True):
        cmd.add_argument(
            "--out", type=Path, required=mandatory, help="本次输出目录，建议每次使用新版本名"
        )

    def font(cmd):
        cmd.add_argument(
            "--font", default="Microsoft YaHei", help="本机可用的中文字体族名，默认 Microsoft YaHei"
        )

    sub("doctor", "检查 Python、FFmpeg、FFprobe 和所用滤镜编码器")
    c = sub("new", "新建一期草稿，默认 40 秒、24 fps、九个可拆并的节拍")
    c.add_argument("folder", type=Path, help="新项目的空闲路径")
    c.add_argument("--title", help="一句话问题或片名")
    c.add_argument("--brief", type=Path, help="新片开题单 JSON")
    c.add_argument("--seconds", help="总时长，以秒计，按最近整帧对齐")
    c.add_argument("--fps", type=int, help="整数帧率，须能整除 48000")
    c = sub("plan", "检查制作单，生成分镜、事实、声音表与时间线，有对白时生成录音稿和字幕")
    episode(c)
    target(c, False)
    c.add_argument("--strict", action="store_true", help="拒绝材料尚未填写的制作单")
    c = sub("revise", "将制作单复制到新版本，登记修改范围，原始素材留在基准目录")
    episode(c)
    target(c)
    c.add_argument("--version", required=True, help="新版本号")
    instructions = c.add_mutually_exclusive_group(required=True)
    instructions.add_argument("--change", default="", help="本次具体改动")
    instructions.add_argument("--brief", type=Path, help="返修开题单 JSON，基准项目由 folder 指定")
    c = sub("diff", "定位两个版本间改动的镜头、对白、依据及两侧接缝")
    c.add_argument("base", type=Path)
    c.add_argument("new", type=Path)
    c = sub("extract", "从已对齐底片抽取每镜中间一帧，以镜号命名")
    episode(c)
    target(c)
    c.add_argument("picture", type=Path)
    c = sub("preview", "从每镜一张样帧制作带镜号的分镜预演")
    episode(c)
    target(c)
    font(c)
    c.add_argument("--stills", type=Path, help="同镜号 PNG 或 JPG 的目录，默认项目下的样帧")
    aud = c.add_mutually_exclusive_group(required=True)
    aud.add_argument("--audio", type=Path, help="已对齐的 48 kHz 单声道或双声道 PCM WAV")
    aud.add_argument("--silent", action="store_true", help="标记为静音预演")
    c = sub("proof", "从对齐的带声整片截取试片，默认前后各带一镜")
    episode(c)
    c.add_argument("video", type=Path)
    target(c)
    c.add_argument("--first", required=True, help="起始镜号")
    c.add_argument("--last", help="结束镜号，包含该镜头，默认与起始镜号相同")
    c.add_argument("--handles", type=int, default=1, help="前后各加几镜")
    c = sub("export", "合成画面及总混，输出字幕、高清、手机预览和技术检查")
    episode(c)
    target(c)
    font(c)
    c.add_argument(
        "--picture",
        type=Path,
        required=True,
        help="带科学标注的无对白字幕底片，视频文件或 000000.png 起的序列目录",
    )
    c.add_argument("--mix", type=Path, required=True, help="从零点起的 48 kHz 双声道 PCM WAV 总混")
    c.add_argument(
        "--stems",
        type=Path,
        nargs=3,
        metavar=("旁白", "配乐", "音效"),
        help="可选，按顺序检查并复制三个对齐的 PCM WAV",
    )
    c = sub("qc", "校对成片逐帧时码、音画规格、可疑黑场停帧、关键段响度和可选 SRT")
    episode(c)
    c.add_argument("video", type=Path)
    target(c, False)
    c.add_argument("--srt", type=Path, help="要核对的 UTF-8 SRT")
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
        print("未完成。" + str(err), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
