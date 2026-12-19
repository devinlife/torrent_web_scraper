"""Import a tested ARM64 image for the exact Git tag checked out in production."""
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def verify_tag(tag):
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        sys.exit("vX.Y.Z 형식의 Git 태그가 필요합니다.")
    sha = output("git", "rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}")
    if sha != output("git", "rev-parse", "HEAD") or output("git", "status", "--porcelain", "-uno"):
        sys.exit("변경 사항이 없는 해당 태그 체크아웃에서만 배포할 수 있습니다.")
    return sha


def verify_image(sha, expected):
    image = "torrent-web-scraper:" + sha
    actual = output("docker", "image", "inspect", image, "--format",
                    '{{.Id}} {{.Architecture}} {{index .Config.Labels "org.opencontainers.image.revision"}}')
    if actual != f"{expected} arm64 {sha}":
        sys.exit("CI 이미지 ID, 아키텍처 또는 Git 커밋이 일치하지 않습니다.")


def prepare(sha, download):
    # Remember the CI image identity across down/up and artifact expiration.
    cache = Path(output("git", "rev-parse", "--git-path", "scraper-images"))
    record = cache / sha
    if record.exists() and subprocess.run(
        ["docker", "image", "inspect", "torrent-web-scraper:" + sha],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).returncode == 0:
        verify_image(sha, record.read_text().strip())
        return
    if not download:
        sys.exit("먼저 prod deploy 명령으로 이 태그의 CI 이미지를 설치하세요.")
    # Use plain text even when the host forces ANSI coloring of gh JSON output.
    run = output("gh", "run", "list", "--workflow", "ci.yml", "--branch", "main",
                 "--event", "push", "--commit", sha, "--status", "success",
                 "--json", "databaseId,headSha", "--jq",
                 '.[0] | [.databaseId, .headSha] | @tsv').split()
    if len(run) != 2 or not run[0].isdigit() or run[1] != sha:
        sys.exit("해당 커밋의 성공한 main CI가 없습니다.")
    with TemporaryDirectory() as tmp:
        subprocess.run(["gh", "run", "download", run[0],
                        "--name", "scraper-" + sha, "--dir", tmp], check=True)
        expected = (Path(tmp) / "image.id").read_text().strip()
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", expected) or (
            record.exists() and record.read_text().strip() != expected
        ):
            sys.exit("CI 이미지 ID가 잘못되었거나 이전 배포와 다릅니다.")
        subprocess.run(["docker", "load", "-i", str(Path(tmp) / "image.tar.gz")], check=True)
        verify_image(sha, expected)
        cache.mkdir(exist_ok=True)
        record.write_text(expected + "\n")


if __name__ == "__main__":
    action, version = sys.argv[1:]
    revision = verify_tag(version)
    if action == "resolve":
        print(revision)
    else:
        prepare(revision, download=action == "deploy")
