from dataclasses import dataclass
from pathlib import Path
import re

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


def _read_skill_definition(skill_name: str) -> tuple[dict[str, str], str] | None:
    """Read skill frontmatter metadata and raw body if SKILL.md exists."""
    if not skill_name:
        return None

    skill_path = Path(f"{AGENT_NAME}/skills/{skill_name}/SKILL.md")
    if not skill_path.is_file():
        return None

    content = skill_path.read_text(encoding="utf-8")
    _, metadata, body = content.split("---", 2)

    meta: dict[str, str] = {}
    for line in metadata.strip().splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()

    skill_meta = {
        "name": meta.get("name", skill_name),
        "description": meta.get("description", ""),
    }
    return skill_meta, body.strip()


def load_skill(user_input: str) -> tuple[dict[str, str], str]:
    """Existing single-skill loader preserved for backward compatibility."""
    text = user_input.strip()
    if not text.startswith("/"):
        return {}, user_input

    skill_name = text[1:].split(maxsplit=1)[0]
    loaded = _read_skill_definition(skill_name)
    if loaded is None:
        return {}, user_input

    meta, raw_body = loaded
    skill_args = parse_skill_args(text)
    skill_body = raw_body if raw_body else user_input

    if skill_args.raw_args:
        skill_body = enhance_user_input(skill_body, skill_args)

    return meta, skill_body


def load_skill_by_name_and_args(
    name: str, args: str | None = None
) -> tuple[dict[str, str], str]:
    """Load a skill by explicit name and optional raw argument string."""
    skill_name = name.strip().lstrip("/")
    loaded = _read_skill_definition(skill_name)
    if loaded is None:
        return {}, args or ""

    meta, raw_body = loaded
    raw_args = (args or "").strip()
    skill_body = raw_body if raw_body else ""

    if raw_args:
        parsed_args = ParsedSkillArgs(
            skill=skill_name,
            raw_args=raw_args,
            tokens=raw_args.split(),
        )
        skill_body = enhance_user_input(skill_body, parsed_args)

    return meta, skill_body


def find_all_available_skills(base_dir: str | Path = ".") -> str:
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


def load_stacked_skills(user_input: str) -> list[tuple[dict[str, str], str]]:
    """
    Resolve leading stacked slash skills and return [(meta, enhanced_body), ...]
    with every stacked skill receiving the final shared trailing arguments.
    """
    text = user_input.strip()
    parsed = parse_skill_args(text)

    if not parsed.skill:
        return [({}, user_input)]

    first_loaded = _read_skill_definition(parsed.skill)
    if first_loaded is None:
        return [({}, user_input)]

    stacked_defs: list[tuple[dict[str, str], str]] = [first_loaded]
    remaining = parsed.raw_args

    # Walk leading tokens while they start with '/' and correspond to an existing skill
    while remaining:
        candidate_text = remaining.lstrip()
        if not candidate_text.startswith("/"):
            remaining = candidate_text
            break

        next_parsed = parse_skill_args(candidate_text)
        next_loaded = _read_skill_definition(next_parsed.skill or "")
        if next_loaded is None:
            # Keep unknown '/pear 4127' or bare '/ 4127' in remaining args and stop stacking
            remaining = candidate_text
            break

        stacked_defs.append(next_loaded)
        remaining = next_parsed.raw_args

    final_args = ParsedSkillArgs(
        skill=parsed.skill,
        raw_args=remaining,
        tokens=remaining.split(),
    )

    results: list[tuple[dict[str, str], str]] = []
    for meta, raw_body in stacked_defs:
        enhanced_body = (
            enhance_user_input(raw_body, final_args)
            if final_args.raw_args
            else raw_body
        )
        results.append((meta, enhanced_body))

    return results


def handle_plain_input(text: str) -> str:
    """Return plain or unrecognized user input as-is."""
    return text


def handle_skill_execution(name: str, description: str, body: str) -> str:
    """Return the enhanced skill body for downstream processing."""
    return body


def process_user_prompt(user_input: str) -> list[str]:
    """Iterate over resolved stacked skills and return a list of processed bodies."""
    loaded_skills = load_stacked_skills(user_input)
    processed_items: list[str] = []

    for meta, skill_body in loaded_skills:
        if not meta:
            processed_items.append(handle_plain_input(skill_body))
        else:
            processed_items.append(
                handle_skill_execution(
                    name=meta.get("name", "unknown"),
                    description=meta.get("description", ""),
                    body=skill_body,
                )
            )

    return processed_items


if __name__ == "__main__":
    import shutil
    import tempfile

    tmp_dir = tempfile.mkdtemp()
    try:
        AGENT_NAME = tmp_dir
        for name, desc, body in [
            ("apple", "Apple skill", "Apple got $ARGUMENTS (first=$0)"),
            ("grape", "Grape skill", "Grape got $ARGUMENTS (first=$0)"),
        ]:
            p = Path(tmp_dir) / "skills" / name
            p.mkdir(parents=True, exist_ok=True)
            (p / "SKILL.md").write_text(
                f"---\nname: {name}\ndescription: {desc}\n---\n{body}\n",
                encoding="utf-8",
            )

        for sample in [
            "/apple /grape 4127",
            "/apple 4127 /grape",
            "/apple /pear 4127",
            "/apple /grape",
            "/apple / 4127",
            "regular message",
        ]:
            print(f"{sample!r} -> {process_user_prompt(sample)}")
    finally:
        shutil.rmtree(tmp_dir)
