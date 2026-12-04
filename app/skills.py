from dataclasses import dataclass
import re
from pathlib import Path


AGENT_NAME = ".claude"


@dataclass(frozen=True)
class ParsedSkillArgs:
    skill: str | None
    raw_args: str
    tokens: list[str]


_PLACEHOLDER_RE = re.compile(
    r"\$ARGUMENTS\[(?P<arg_idx>\d+)\]"
    r"|\$ARGUMENTS\b"
    r"|\$(?P<short_idx>\d+)\b"
)


def parse_skill_args(prompt: str) -> ParsedSkillArgs:
    """Parse a single-line slash-prefixed prompt into skill, raw args, and tokens."""
    if not prompt.startswith("/"):
        return ParsedSkillArgs(skill=None, raw_args=prompt, tokens=[])

    body = prompt[1:]
    parts = body.split(" ", 1)
    skill = parts[0]
    raw_args = parts[1] if len(parts) > 1 else ""
    tokens = raw_args.split()

    return ParsedSkillArgs(skill=skill, raw_args=raw_args, tokens=tokens)


def enhance_user_input(template: str, raw_args: ParsedSkillArgs) -> str:
    """Substitute $ARGUMENTS[i], $ARGUMENTS, and $i in a template string."""

    def _replace(match: re.Match[str]) -> str:
        arg_idx = match.group("arg_idx")
        if arg_idx is not None:
            idx = int(arg_idx)
            return raw_args.tokens[idx] if idx < len(raw_args.tokens) else ""

        if match.group(0).startswith("$ARGUMENTS"):
            return raw_args.raw_args

        short_idx = match.group("short_idx")
        if short_idx is not None:
            idx = int(short_idx)
            return raw_args.tokens[idx] if idx < len(raw_args.tokens) else ""

        return match.group(0)

    return _PLACEHOLDER_RE.sub(_replace, template)


def load_skill(user_input: str) -> dict[str, str] | str:
    text = user_input.strip()
    if not text.startswith("/"):
        return {}, user_input

    skill_name = text[1:].split(maxsplit=1)[0]
    skill_path = Path(f"{AGENT_NAME}/skills/{skill_name}/SKILL.md")
    if not skill_path.is_file():
        return {}, user_input

    skill_args = parse_skill_args(text)
    _, metadata, body = skill_path.read_text(encoding="utf-8").split("---", 2)

    meta = {}
    for line in metadata.strip().splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()

    skill_body = body.strip() if body else user_input
    if skill_args:
        skill_body = enhance_user_input(skill_body, skill_args)

    return {
        "name": meta.get("name", skill_name),
        "description": meta.get("description", ""),
    }, skill_body


def find_all_skills(base_dir: str | Path = ".") -> str:
    skills_dir = Path(base_dir) / AGENT_NAME / "skills"
    if not skills_dir.is_dir():
        return ""

    entries: list[str] = []
    for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
        skill_name = skill_md.parent.name
        content = skill_md.read_text(encoding="utf-8")
        description = ""

        if content.startswith("---"):
            parts = content.split("---", 2)
            if len(parts) == 3:
                for line in parts[1].strip().splitlines():
                    if line.startswith("description:"):
                        description = line.split(":", 1)[1].strip()
                        break

        entries.append(f"- {skill_name}: {description}")

    return "\n".join(entries)
