"""Shell in the workflows, actions and scripts that works differently with the tools of macOS.

macOS has bash 3.2 and BSD tools. `shellcheck` does not report any of these forms. Use the form
that works on both systems. Add an entry to ALLOWED or ALLOWED_LINES only for a script that runs on Linux alone or
an array that cannot be empty where it is expanded.
"""
from collections import Counter
from pathlib import Path
import re
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]

FORMS = {
    # BSD seq also writes the separator after the last number: seq 1 3 | paste -sd, -
    "seq -s": re.compile(r"\bseq\s+(?:-\w+\s+)*-\w*s"),
    # Bash 4: tr '[:upper:]' '[:lower:]' <<< "$name"
    "case change": re.compile(r"\$\{\w+(?:,,?|\^\^?)[^}]*\}"),
    "mktemp --suffix": re.compile(r"\bmktemp\b.*--suffix"),
    "mv -T": re.compile(r"\bmv\s+(?:-\w+\s+)*-\w*T"),
    "realpath option": re.compile(r"\brealpath\s+(?:-\w*[ems]|--\w)"),
    # BSD sed reads the next argument as the suffix of a backup.
    "sed -i": re.compile(r"\bsed\s+(?:-[-\w]+\s+)*-(?:[a-zA-Z]*i|-in-place)"),
}

LINUX = "runs on Linux only"
FILLED = "has an element where it is expanded"
ALLOWED = {
    (".github/workflows/docker-build.yml", "empty array refs"): LINUX,
    (".github/workflows/docker-build.yml", "empty array tag_args"): FILLED,
    (".github/workflows/nightly-unsigned.yml", "empty array arch_tar_args"): LINUX,
    (".github/workflows/nightly-unsigned.yml", "empty array tarballs"): LINUX,
    (".github/workflows/sonarcloud.yml", "empty array objects"): FILLED,
    ("actions/configure-apt-mirrors/configure-apt-mirrors.sh", "empty array sources"): FILLED,
    ("actions/draft-release/sign-linux.sh", "empty array rpms"): FILLED,
    ("actions/freebsd-cargo-cache/action.yml", "empty array filters"): FILLED,
    ("actions/install-riscv64-cross/match-versions.sh", "empty array args"): LINUX,
    ("actions/install-riscv64-cross/select-mirrors.sh", "empty array order"): FILLED,
    ("actions/sign-rpms/action.yml", "empty array rpms"): FILLED,
    ("scripts/scaffold-flatpak-oci.sh", "empty array TARGETS"): FILLED,
}
# The number of lines with a form that a file may have, and the reason.
ALLOWED_LINES = {
    ("actions/arch-package/arch-package.sh", "realpath option"): (1, LINUX),
    ("actions/rust-cache/action.yml", "realpath option"): (1, LINUX),
    ("actions/verified-tool-download/download.sh", "realpath option"): (1, "has another way when realpath refuses it"),
}


def findings(script, shell="bash"):
    """The forms in `script` that macOS runs differently, each with its number of lines or arrays."""
    lines = [line for line in script.splitlines() if not line.lstrip().startswith("#")]
    found = Counter(name for name, form in FORMS.items() for line in lines if form.search(line))
    # With set -u, bash before 4.4 ends at a plain "${name[@]}" when the array is empty.
    if re.search(r"^\s*set\s+-(?:\w*u|\w*o\s+nounset)|^bash\b.*\s-\w*u", "\n".join([shell, *lines]), re.M):
        text = "\n".join(lines)
        # An array starts empty as name=(), and with nullglob also as name=(*.txt) without a match.
        start = r"\)|[^()\n]*\*[^()\n]*\)" if "nullglob" in text else r"\)"
        names = re.findall(rf"(?:^|[\s;(])(\w+)=\(\s*(?:{start})", text)
        # read -a leaves an empty array after a blank line.
        names += re.findall(r"\bread\s+(?:-\w+\s+)*-\w*a\s+(\w+)", text)
        for name in set(names):
            array = rf"\$\{{{name}\[[@*]\]"
            rest = re.sub(rf'{array}(?:\+"?{array}[^}}]*\}}"?|-)\}}', "", text)
            if re.search(rf"(?<!\\){array}", rest):
                found[f"empty array {name}"] = 1
    return found


def scripts():
    """(path, shell, text) of each bash script in the workflows, the actions and the scripts folder."""
    for path in sorted([*ROOT.glob(".github/workflows/*.yml"), *ROOT.glob("actions/**/action.yml")]):
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        jobs = [data["runs"]] if "runs" in data else data["jobs"].values()
        for step in (step for job in jobs for step in job.get("steps", []) if "run" in step):
            shell = step.get("shell", "bash")
            if shell.startswith("bash"):
                yield path.relative_to(ROOT).as_posix(), shell, step["run"]
    for path in sorted([*ROOT.glob("actions/**/*.sh"), *ROOT.glob("scripts/**/*.sh")]):
        yield path.relative_to(ROOT).as_posix(), "bash", path.read_text(encoding="utf-8")


class ShellPortabilityTests(unittest.TestCase):
    def test_each_form_is_found_and_its_replacement_is_not(self):
        strict = "set -euo pipefail\n"
        for script, expected in (
            ('seq -s, 1 "$n"', {"seq -s"}),
            ("seq -w -s ' ' 1 3", {"seq -s"}),
            ("seq 1 3 | paste -sd, -", set()),
            ("# seq -s, 1 3", set()),
            ('x="${NAME,,}"', {"case change"}),
            ('x="${NAME^}"', {"case change"}),
            ('x="${NAME%,}" y="${NAME/,/^}"', set()),
            ("mktemp --suffix=.list", {"mktemp --suffix"}),
            ("mktemp -d", set()),
            ('mv -f -T -- "$a" "$b"', {"mv -T"}),
            ('mv -f -- "$a" "$b"', set()),
            ('realpath -ms --relative-to=/ x', {"realpath option"}),
            ('realpath -- "$1"', set()),
            ("sed -E -i 's/a/b/' file", {"sed -i"}),
            ("sed -Ei 's/a/b/' file", {"sed -i"}),
            ("sed --in-place 's/a/b/' file", {"sed -i"}),
            ("sed -E 's/a/b/' file", set()),
            (strict + 'read -r -a a <<< "$list"\nrun "${a[@]}"', {"empty array a"}),
            (strict + 'IFS=, read -ra a <<< "$list"\nrun ${a[@]+"${a[@]}"}', set()),
            (strict + 'a=()\nrun "${a[@]}"', {"empty array a"}),
            (strict + 'local b=1 a=()\necho "${a[*]}"', {"empty array a"}),
            (strict + 'a=()\nrun ${a[@]+"${a[@]}"}', set()),
            (strict + 'a=()\nrun ${a[@]+"${a[@]}"}\nrun "${a[@]}"', {"empty array a"}),
            (strict + 'a=()\necho "${#a[@]}"', set()),
            (strict + 'a=(x)\nrun "${a[@]}"', set()),
            (strict + 'a=()\ncat <<EOF\n"\\${a[@]}"\nEOF', set()),
            (strict + 'a=()\necho "found: ${a[*]-}"', set()),
            (strict + 'shopt -s nullglob\na=(dist/*.tar)\necho "${a[*]}"', {"empty array a"}),
            (strict + 'a=(dist/*.tar)\necho "${a[*]}"', set()),
            ('a=()\nrun "${a[@]}"', set()),
        ):
            with self.subTest(script=script):
                self.assertEqual(set(findings(script)), expected)
        self.assertEqual(set(findings('a=()\nrun "${a[@]}"', "bash -euo pipefail {0}")), {"empty array a"})
        self.assertEqual(findings("realpath -m a\nrealpath b\nrealpath -e c"), {"realpath option": 2})

    def test_the_scripts_use_the_forms_that_work_on_macos(self):
        found = Counter()
        for path, shell, text in scripts():
            for name, count in findings(text, shell).items():
                found[path, name] += count
        allowed = {key: count for key, (count, _) in ALLOWED_LINES.items()}
        # An entry for an array covers each place that expands it, in every step of the file.
        allowed.update((key, found[key] or 1) for key in ALLOWED)
        self.assertEqual({key: n for key, n in found.items() if n > allowed.get(key, 0)}, {},
                         "see the comments in FORMS for the form to use")
        self.assertEqual({key: n for key, n in allowed.items() if n > found[key]}, {},
                         "these entries of ALLOWED or ALLOWED_LINES are no longer needed")


if __name__ == "__main__":
    unittest.main()
